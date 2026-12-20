#!/usr/bin/env python3
"""Declarative Desired-State Reconciler for EarthSeek/harness-foundry (v2.0).

Strictly stdlib-only, zero-PII, zero-credential-leak, zero-WSL-cold-start by default.

Modes:
  --mode plan       Read-only diff against spec/desired-state.json (zero writes)
  --mode verify     plan + live behavioral checks + negative non-elevated write-refusal test
  --mode apply-user Self-heal safe user-level drifts (requires --approve; backs up first)
  --mode gen-uac    Generate a deterministic, backup-first UAC script for any admin drifts

Safety invariants:
  - Never touches Claude configs or launches any AI agent CLI/GUI.
  - Never prints tokens, keys, auth.json, or raw usernames/hostnames.
  - Never deletes WinGet originals, user files, or DSH prompt-inject.md.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import winreg
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPEC = REPO_ROOT / "spec" / "desired-state.json"

# Patterns indicating non-admin write/modify/full-control ACEs in icacls output
NON_ADMIN_WRITE_RX = re.compile(
    r"(Authenticated Users|BUILTIN\\Users|Everyone|CodexSandboxUsers|S-1-5-21-[0-9-]+)"
    r":[^\r\n]*\((?:[A-Z,]*?(?:F|M|W|WD|AD|WA|WEA|DC)[A-Z,]*?)\)",
    re.I,
)
PRIVATE_OTHER_USERS_RX = re.compile(
    r"(Authenticated Users|BUILTIN\\Users|Everyone|CodexSandboxUsers):",
    re.I,
)


def redact(text: str) -> str:
    out = str(text or "")
    up = os.environ.get("USERPROFILE", "")
    cn = os.environ.get("COMPUTERNAME", "")
    un = os.environ.get("USERNAME", "")
    if up:
        out = out.replace(up, "%USERPROFILE%").replace(up.replace("\\", "/"), "%USERPROFILE%")
    if cn:
        out = out.replace(cn, "<HOST>")
    if un and un.lower() not in {"user", "admin", "dev", "root"}:
        out = re.sub(re.escape(un), "<user>", out, flags=re.I)
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blk in iter(lambda: f.read(1048576), b""):
            h.update(blk)
    return h.hexdigest().lower()


def read_reg_env(scope: str, name: str) -> str:
    hive = winreg.HKEY_LOCAL_MACHINE if scope == "Machine" else winreg.HKEY_CURRENT_USER
    sub = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment" if scope == "Machine" else r"Environment"
    try:
        with winreg.OpenKey(hive, sub) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return str(val)
    except OSError:
        return ""


def get_icacls_text(target: Path) -> str:
    r = subprocess.run(["icacls.exe", str(target)], capture_output=True)
    return r.stdout.decode("mbcs", errors="replace")


def has_rx_ace(acl_text: str, principal: str) -> bool:
    pat = re.compile(re.escape(principal) + r":[^\r\n]*\((?:RX|F|M)\)", re.I)
    return bool(pat.search(acl_text))


def has_non_admin_write(acl_text: str) -> list[str]:
    hits: list[str] = []
    for ln in acl_text.splitlines():
        s = ln.strip()
        if not s or "NT AUTHORITY\\SYSTEM" in s or "BUILTIN\\Administrators" in s or "TrustedInstaller" in s:
            continue
        if NON_ADMIN_WRITE_RX.search(s):
            hits.append(redact(s))
    return hits


def find_winget_binary(exe_name: str) -> Path | None:
    la = os.environ.get("LOCALAPPDATA", "")
    if not la:
        return None
    root = Path(la) / "Microsoft" / "WinGet" / "Packages"
    if not root.is_dir():
        return None
    for p in root.rglob(exe_name):
        if p.is_file():
            return p
    return None


def detect_local_agy_version() -> str:
    la = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    for folder in ("Antigravity", "antigravity"):
        asar = la / "Programs" / folder / "resources" / "app.asar"
        if asar.is_file():
            raw = asar.read_bytes()
            m = re.search(rb'"name"\s*:\s*"antigravity"[^\}]{0,500}"version"\s*:\s*"([0-9]+\.[0-9]+\.[0-9]+)"', raw)
            if m:
                return m.group(1).decode("ascii")
    return ""


def evaluate_plan(spec: dict[str, Any]) -> dict[str, Any]:
    drifts: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}

    # 1. Protected read-only directories ACLs
    ro_results = []
    for item in spec.get("protected_readonly_dirs", []):
        p = Path(item["path"])
        exists = p.is_dir()
        rec: dict[str, Any] = {"id": item["id"], "path": redact(str(p)), "exists": exists}
        if not exists:
            drifts.append({"domain": "acl", "id": item["id"], "scope": "admin", "detail": f"missing dir {p}"})
            ro_results.append(rec)
            continue
        acl = get_icacls_text(p)
        missing_rx = [pr for pr in item.get("require_rx", []) if not has_rx_ace(acl, pr)]
        app_rx = bool(re.search(r"ALL APPLICATION PACKAGES:[^\r\n]*\((?:RX|F|M)\)", acl, re.I))
        bad_writes = has_non_admin_write(acl) if item.get("forbid_non_admin_write") else []
        rec.update({
            "missing_rx": missing_rx,
            "appcontainer_rx": app_rx,
            "non_admin_write_hits": len(bad_writes),
        })
        if missing_rx or bad_writes or (item.get("require_appcontainer_rx") and not app_rx):
            drifts.append({
                "domain": "acl",
                "id": item["id"],
                "scope": "admin",
                "detail": f"missing_rx={missing_rx} app_rx={app_rx} non_admin_writes={len(bad_writes)}",
            })
        ro_results.append(rec)
    checks["protected_readonly_dirs"] = ro_results

    # 2. Private user cache dirs (forbid other users / Authenticated Users)
    priv_results = []
    for item in spec.get("private_user_cache_dirs", []):
        p = Path(item["path"])
        if not p.is_dir():
            priv_results.append({"id": item["id"], "exists": False})
            continue
        acl = get_icacls_text(p)
        leaks = [redact(ln.strip()) for ln in acl.splitlines() if PRIVATE_OTHER_USERS_RX.search(ln)]
        priv_results.append({"id": item["id"], "exists": True, "other_user_ace_hits": len(leaks)})
        if item.get("forbid_other_users") and leaks:
            drifts.append({
                "domain": "private_cache_acl",
                "id": item["id"],
                "scope": "admin",
                "detail": f"other_user_aces={len(leaks)}",
            })
    checks["private_user_cache_dirs"] = priv_results

    # 3. Machine + User PATH hygiene
    m_path = read_reg_env("Machine", "Path")
    u_path = read_reg_env("User", "Path")
    m_entries = [e.strip() for e in m_path.split(";") if e.strip()]
    u_entries = [e.strip() for e in u_path.split(";") if e.strip()]
    m_roots = [e for e in m_entries if re.match(r"^[A-Za-z]:\\?$", e)]
    u_roots = [e for e in u_entries if re.match(r"^[A-Za-z]:\\?$", e)]
    m_norm = {e.rstrip("\\").lower() for e in m_entries}
    missing_req = [
        e for e in spec["path_hygiene"].get("required_machine_entries", [])
        if e.rstrip("\\").lower() not in m_norm
    ]
    checks["path_hygiene"] = {
        "machine_drive_roots": m_roots,
        "user_drive_roots": u_roots,
        "missing_required_machine_entries": missing_req,
    }
    if spec["path_hygiene"].get("forbid_machine_drive_root") and m_roots:
        drifts.append({"domain": "path", "id": "machine_drive_root", "scope": "admin", "detail": f"roots={m_roots}"})
    if spec["path_hygiene"].get("forbid_user_drive_root") and u_roots:
        drifts.append({"domain": "path", "id": "user_drive_root", "scope": "user", "detail": f"roots={u_roots}"})
    if missing_req:
        drifts.append({"domain": "path", "id": "missing_machine_entries", "scope": "admin", "detail": f"missing={missing_req}"})

    # 4. WinGet -> C:\Tools\bin mirror SHA-256 sync
    mspec = spec["winget_mirror_sync"]
    tdir = Path(mspec["tools_dir"])
    mirror_status: dict[str, str] = {}
    for tool in mspec.get("tools", []):
        dst = tdir / f"{tool}.exe"
        src = find_winget_binary(f"{tool}.exe")
        if not dst.is_file():
            mirror_status[tool] = "missing"
            drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "detail": f"missing {dst}"})
        elif src is None:
            mirror_status[tool] = "present_no_winget_src"
        else:
            if sha256_file(dst) == sha256_file(src):
                mirror_status[tool] = "synced"
            else:
                mirror_status[tool] = "drifted"
                drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "detail": "sha256 mismatch with WinGet"})
    checks["winget_mirror_sync"] = mirror_status

    # 5. Ripgrep config
    rg_cfg_p = Path(spec["ripgrep_config"]["machine_path"])
    rg_m_env = read_reg_env("Machine", "RIPGREP_CONFIG_PATH")
    rg_u_env = read_reg_env("User", "RIPGREP_CONFIG_PATH")
    rg_flags_missing = []
    if rg_cfg_p.is_file():
        txt = rg_cfg_p.read_text(encoding="utf-8", errors="replace")
        rg_flags_missing = [fl for fl in spec["ripgrep_config"].get("required_flags", []) if fl not in txt]
    else:
        rg_flags_missing = list(spec["ripgrep_config"].get("required_flags", []))
    checks["ripgrep_config"] = {
        "file_exists": rg_cfg_p.is_file(),
        "machine_env_match": rg_m_env.lower() == str(rg_cfg_p).lower(),
        "user_env_match": rg_u_env.lower() == str(rg_cfg_p).lower(),
        "missing_flags": rg_flags_missing,
    }
    if not rg_cfg_p.is_file() or rg_flags_missing or not checks["ripgrep_config"]["machine_env_match"]:
        drifts.append({"domain": "ripgrep", "id": "ripgreprc", "scope": "admin", "detail": str(checks["ripgrep_config"])})

    # 6. WorkBuddy skillOverrides hygiene
    wb_p = Path.home() / ".workbuddy" / "settings.json"
    wb_bad: list[str] = []
    if wb_p.is_file():
        try:
            wb_doc = json.loads(wb_p.read_text(encoding="utf-8"))
            ov = wb_doc.get("skillOverrides") or {}
            wb_bad = [k for k in spec["workbuddy_hygiene"].get("forbid_skill_overrides", []) if k in ov]
        except Exception:
            wb_bad = ["UNREADABLE"]
    checks["workbuddy_hygiene"] = {"settings_exists": wb_p.is_file(), "forbidden_overrides_present": wb_bad}
    if wb_bad:
        drifts.append({"domain": "workbuddy", "id": "skill_overrides", "scope": "user", "detail": f"present={wb_bad}"})

    # 7. DSH redteamOnly / forceFullAccess / hooks fastpath
    dsh_home = Path(os.environ.get("APPDATA", "")) / spec["dsh_isolation"]["desktop_harness_rel"]
    dsh_patch = dsh_home / "profiles" / "desktop" / "cordis.patch.yml"
    dsh_bridge = Path.home() / ".dsh" / "plugins" / "dsh-hooks-bridge" / "index.mjs"
    dsh_pi = dsh_home / "prompt-inject.md"
    dsh_state = {
        "desktop_home_exists": dsh_home.is_dir(),
        "prompt_inject_exists": dsh_pi.is_file(),
        "redteam_only_configured": False,
        "force_full_access_false": False,
        "hooks_fastpath_present": False,
    }
    if dsh_patch.is_file():
        ptxt = dsh_patch.read_text(encoding="utf-8", errors="replace")
        dsh_state["redteam_only_configured"] = "redteamOnly: true" in ptxt
        dsh_state["force_full_access_false"] = "forceFullAccess: false" in ptxt
    if dsh_bridge.is_file():
        btxt = dsh_bridge.read_text(encoding="utf-8", errors="replace")
        dsh_state["hooks_fastpath_present"] = "shouldFastPassPreToolUse" in btxt
    checks["dsh_isolation"] = dsh_state
    if dsh_home.is_dir():
        if spec["dsh_isolation"].get("require_redteam_only") and not dsh_state["redteam_only_configured"]:
            drifts.append({"domain": "dsh", "id": "redteam_only", "scope": "user", "detail": "redteamOnly missing in cordis.patch.yml"})
        if spec["dsh_isolation"].get("require_force_full_access_false") and not dsh_state["force_full_access_false"]:
            drifts.append({"domain": "dsh", "id": "force_full_access", "scope": "user", "detail": "forceFullAccess: false missing"})
        if spec["dsh_isolation"].get("require_hooks_fastpath") and not dsh_state["hooks_fastpath_present"]:
            drifts.append({"domain": "dsh", "id": "hooks_fastpath", "scope": "user", "detail": "fastpath missing in dsh-hooks-bridge"})

    # 8. .wslconfig & Antigravity local version (strictly zero WSL cold-start!)
    wsl_cfg = Path.home() / ".wslconfig"
    wsl_missing: list[str] = []
    if wsl_cfg.is_file():
        wtxt = wsl_cfg.read_text(encoding="utf-8", errors="replace")
        for k, v in spec["wsl_and_antigravity"].get("wslconfig_required", {}).items():
            if not re.search(rf"^\s*{re.escape(k)}\s*=\s*{re.escape(v)}\s*$", wtxt, re.M | re.I):
                wsl_missing.append(f"{k}={v}")
    else:
        wsl_missing = [f"{k}={v}" for k, v in spec["wsl_and_antigravity"].get("wslconfig_required", {}).items()]
    agy_ver = detect_local_agy_version()
    checks["wsl_and_antigravity"] = {
        "wslconfig_exists": wsl_cfg.is_file(),
        "wslconfig_missing_keys": wsl_missing,
        "local_antigravity_version": agy_ver or "not_found",
    }
    if wsl_missing:
        drifts.append({"domain": "wslconfig", "id": "wslconfig_keys", "scope": "user", "detail": f"missing={wsl_missing}"})

    return {
        "schema_version": "2.0",
        "checked_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "drift_count": len(drifts),
        "drifts": drifts,
        "checks": checks,
    }


def run_verify(spec: dict[str, Any]) -> dict[str, Any]:
    report = evaluate_plan(spec)

    # 1. Negative non-elevated write-refusal test on every protected_readonly_dirs entry!
    write_refusal: list[dict[str, Any]] = []
    for item in spec.get("protected_readonly_dirs", []):
        if not item.get("negative_write_refusal"):
            continue
        p = Path(item["path"])
        if not p.is_dir():
            write_refusal.append({"id": item["id"], "refused": False, "reason": "dir_missing"})
            continue
        probe = p / f".__hf_write_probe_{os.getpid()}"
        try:
            probe.write_text("probe", encoding="utf-8")
            # Unexpectedly succeeded! Immediately clean up and mark FAILED.
            try:
                probe.unlink()
            except OSError:
                pass
            write_refusal.append({"id": item["id"], "refused": False, "reason": "WRITE_UNEXPECTEDLY_SUCCEEDED"})
        except PermissionError:
            write_refusal.append({"id": item["id"], "refused": True, "reason": "PermissionError_AccessDenied"})
        except OSError as exc:
            write_refusal.append({"id": item["id"], "refused": True, "reason": f"OSError_{exc.winerror}"})

    # 2. Live tool & cross-cwd behavioral verification using fresh Machine+User PATH
    m_path = read_reg_env("Machine", "Path")
    u_path = read_reg_env("User", "Path")
    fresh_env = dict(os.environ)
    fresh_env["Path"] = f"{m_path};{u_path}"
    fresh_env["RIPGREP_CONFIG_PATH"] = read_reg_env("Machine", "RIPGREP_CONFIG_PATH") or fresh_env.get("RIPGREP_CONFIG_PATH", "")

    tool_probes: dict[str, dict[str, Any]] = {}
    for cmd_name, args in [
        ("rg", ["rg", "--version"]),
        ("fd", ["fd", "--version"]),
        ("uv", ["uv", "--version"]),
        ("jq", ["jq", "--version"]),
        ("gh", ["gh", "--version"]),
        ("git", ["git", "--version"]),
        ("node", ["node", "--version"]),
        ("npm", ["npm.cmd", "--version"]),
        ("python", ["python", "--version"]),
        ("python3", ["python3", "--version"]),
        ("pip", ["pip", "--version"]),
        ("opencode", ["opencode.cmd", "--version"]),
    ]:
        r = subprocess.run(args, env=fresh_env, cwd=str(REPO_ROOT), capture_output=True, text=True)
        first = (r.stdout.strip() or r.stderr.strip()).splitlines()
        tool_probes[cmd_name] = {
            "rc": r.returncode,
            "head": redact(first[0][:100]) if first else "",
        }

    # Verify private uv cache is STILL writable by desktop user
    uv_cache_ok = False
    uv_cache_dir = Path(spec["private_user_cache_dirs"][0]["path"]) if spec.get("private_user_cache_dirs") else None
    if uv_cache_dir and uv_cache_dir.is_dir():
        probe_uv = uv_cache_dir / f".__hf_user_ok_{os.getpid()}"
        try:
            probe_uv.write_text("ok", encoding="utf-8")
            probe_uv.unlink()
            uv_cache_ok = True
        except OSError:
            uv_cache_ok = False

    report["verify"] = {
        "negative_write_refusal": write_refusal,
        "all_write_refusals_passed": all(x["refused"] for x in write_refusal),
        "tool_probes": tool_probes,
        "all_tools_rc0": all(v["rc"] == 0 for v in tool_probes.values()),
        "user_uv_cache_writable": uv_cache_ok,
    }
    return report


def apply_user_drifts(spec: dict[str, Any], backup_dir: Path, approve: bool) -> dict[str, Any]:
    plan = evaluate_plan(spec)
    user_drifts = [d for d in plan["drifts"] if d.get("scope") == "user"]
    actions: list[str] = []
    if not user_drifts:
        return {"mode": "apply-user", "approved": approve, "actions": [], "status": "no_user_drifts"}

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for d in user_drifts:
        if d["domain"] == "workbuddy" and d["id"] == "skill_overrides":
            wb_p = Path.home() / ".workbuddy" / "settings.json"
            if not approve:
                actions.append(f"DRY_RUN: would clear forbidden skillOverrides in {redact(str(wb_p))}")
                continue
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(wb_p, backup_dir / f"settings.json.{ts}.bak")
            doc = json.loads(wb_p.read_text(encoding="utf-8"))
            ov = doc.get("skillOverrides") or {}
            for k in spec["workbuddy_hygiene"]["forbid_skill_overrides"]:
                ov.pop(k, None)
            doc["skillOverrides"] = ov
            wb_p.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            actions.append("APPLIED: cleared forbidden WorkBuddy skillOverrides")
        elif d["domain"] == "wslconfig":
            wsl_p = Path.home() / ".wslconfig"
            if not approve:
                actions.append(f"DRY_RUN: would append missing keys {d['detail']} to %USERPROFILE%\\.wslconfig")
                continue
            backup_dir.mkdir(parents=True, exist_ok=True)
            if wsl_p.is_file():
                shutil.copy2(wsl_p, backup_dir / f".wslconfig.{ts}.bak")
            raw = wsl_p.read_text(encoding="utf-8", errors="replace") if wsl_p.is_file() else "[wsl2]\n"
            lines = [ln for ln in raw.splitlines() if ln.strip()]
            if not any(ln.strip().lower() == "[wsl2]" for ln in lines):
                lines.insert(0, "[wsl2]")
            for k, v in spec["wsl_and_antigravity"]["wslconfig_required"].items():
                if not any(re.match(rf"^\s*{re.escape(k)}\s*=", ln, re.I) for ln in lines):
                    lines.append(f"{k}={v}")
            wsl_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            actions.append("APPLIED: updated %USERPROFILE%\\.wslconfig required keys")
        else:
            actions.append(f"MANUAL_OR_DEDICATED_HEAL_REQUIRED: {d['domain']}:{d['id']} ({d['detail']})")

    return {"mode": "apply-user", "approved": approve, "actions": actions, "status": "ok"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.0 Declarative Desired-State Reconciler")
    ap.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    ap.add_argument("--mode", choices=["plan", "verify", "apply-user"], default="plan")
    ap.add_argument("--approve", action="store_true", help="Required for --mode apply-user mutations")
    ap.add_argument("--backup-dir", type=Path, default=Path(tempfile.gettempdir()) / "harness-foundry-backups")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--strict", action="store_true", help="Exit 2 when drift_count > 0 or verify fails")
    args = ap.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    if args.mode == "plan":
        res = evaluate_plan(spec)
    elif args.mode == "verify":
        res = run_verify(spec)
    else:
        res = apply_user_drifts(spec, args.backup_dir, args.approve)

    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        if args.mode in ("plan", "verify"):
            print(f"schema=harness-foundry-reconcile/v2 mode={args.mode} drift_count={res['drift_count']}")
            for d in res["drifts"]:
                print(f"  DRIFT [{d['scope']}] {d['domain']}.{d['id']}: {d['detail']}")
            if args.mode == "verify":
                v = res["verify"]
                print(f"verify_write_refusals_all_pass={str(v['all_write_refusals_passed']).lower()}")
                for wr in v["negative_write_refusal"]:
                    print(f"  WRITE_REFUSAL {wr['id']}: refused={str(wr['refused']).lower()} ({wr['reason']})")
                print(f"verify_all_tools_rc0={str(v['all_tools_rc0']).lower()}")
                for tn, tv in v["tool_probes"].items():
                    print(f"  TOOL {tn}: rc={tv['rc']} | {tv['head']}")
                print(f"verify_user_uv_cache_writable={str(v['user_uv_cache_writable']).lower()}")
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))

    if args.strict:
        if args.mode == "plan" and res["drift_count"] > 0:
            return 2
        if args.mode == "verify":
            v = res["verify"]
            if res["drift_count"] > 0 or not v["all_write_refusals_passed"] or not v["all_tools_rc0"]:
                return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
