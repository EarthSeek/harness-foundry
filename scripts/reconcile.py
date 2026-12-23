#!/usr/bin/env python3
"""Portable Declarative Desired-State Reconciler for EarthSeek/harness-foundry (v2.2).

Strictly stdlib-only, cross-platform importable, zero-PII, zero-credential-leak,
zero-bytecode-write, zero-temp-probe-write in --mode plan, and zero-WSL-cold-start by default.

Modes:
  --mode plan       Strictly read-only diff against spec/desired-state.json (zero disk writes)
  --mode verify     plan + live behavioral checks (absolute-path invocation) + exclusive negative
                    non-elevated write-refusal & WRITE_DAC check + owner-aware uv_cache check
  --mode apply-user Self-heal safe user-level drifts (requires --approve; backs up & re-verifies)

Safety invariants:
  - Never auto-launches interactive AI agent CLIs unless --probe-agent-clis is explicitly passed.
  - Never prints tokens, keys, auth.json, or raw usernames/hostnames.
  - Never deletes WinGet originals or user config/prompt files.
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing any stdlib or sibling modules so --mode plan writes ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import datetime
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import hf_common  # noqa: E402
from hf_common import (  # noqa: E402
    ADMIN_OWNER_SIDS,
    DENY_ACE_RX,
    NON_ADMIN_WRITE_RX,
    PRINCIPAL_SID_MAP,
    PRIVATE_OTHER_USERS_RX,
    check_windows_write_dac,
    get_current_process_user_sid,
    get_windows_path_owner_sid,
    has_non_admin_write,
    has_rx_ace,
    is_windows_appcontainer_token,
    is_windows_process_elevated,
    loads_jsonc,
    redact,
    sanitize_dsh_permission_mode,
    strip_jsonc_comments,
)

try:
    import winreg
except ImportError:  # Non-Windows CI / unit-test import safety
    winreg = None  # type: ignore[assignment]

DEFAULT_SPEC = REPO_ROOT / "spec" / "desired-state.json"


def parse_ini_sections(text: str) -> dict[str, dict[str, str]]:
    """Parse INI file into lowercased {section: {key: value}} ignoring comments."""
    sections: dict[str, dict[str, str]] = {}
    cur = ""
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#") or ln.startswith(";"):
            continue
        m_sec = re.match(r"^\[([^\]]+)\]$", ln)
        if m_sec:
            cur = m_sec.group(1).strip().lower()
            sections.setdefault(cur, {})
            continue
        if "=" in ln and cur:
            k, v = ln.split("=", 1)
            v_clean = re.split(r"\s+[#;]", v.strip(), maxsplit=1)[0].strip()
            sections.setdefault(cur, {})[k.strip().lower()] = v_clean
    return sections


def upsert_ini_sections(text: str, required_sections: dict[str, dict[str, str]]) -> str:
    """Update conflicting values in-place within their target [section] and insert missing keys cleanly."""
    lines = text.splitlines()
    targets: dict[str, dict[str, tuple[str, str]]] = {}
    for sec, kv in required_sections.items():
        targets[sec.lower()] = {k.lower(): (k, str(v)) for k, v in kv.items()}

    out: list[str] = []
    cur_sec = ""
    seen_in_sec: dict[str, set[str]] = {}
    seen_sections: set[str] = set()

    def flush_missing(sec_lower: str) -> None:
        if sec_lower not in targets:
            return
        done = seen_in_sec.setdefault(sec_lower, set())
        for k_low, (k_orig, v_want) in targets[sec_lower].items():
            if k_low not in done:
                out.append(f"{k_orig}={v_want}")
                done.add(k_low)

    for raw_ln in lines:
        stripped = raw_ln.strip()
        m_sec = re.match(r"^\[([^\]]+)\]$", stripped)
        if m_sec:
            if cur_sec:
                flush_missing(cur_sec)
            cur_sec = m_sec.group(1).strip().lower()
            seen_sections.add(cur_sec)
            out.append(raw_ln)
            continue
        if cur_sec in targets and stripped and not stripped.startswith(("#", ";")) and "=" in stripped:
            k_part = stripped.split("=", 1)[0].strip()
            k_low = k_part.lower()
            if k_low in targets[cur_sec]:
                done = seen_in_sec.setdefault(cur_sec, set())
                if k_low in done:
                    continue
                k_orig, v_want = targets[cur_sec][k_low]
                out.append(f"{k_orig}={v_want}")
                done.add(k_low)
                continue
        out.append(raw_ln)

    if cur_sec:
        flush_missing(cur_sec)

    for sec_orig, kv in required_sections.items():
        sec_low = sec_orig.lower()
        if sec_low not in seen_sections:
            if out and out[-1].strip():
                out.append("")
            out.append(f"[{sec_orig}]")
            for k_orig, v_want in kv.items():
                out.append(f"{k_orig}={v_want}")

    return "\n".join(out).rstrip("\n") + "\n"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blk in iter(lambda: f.read(1048576), b""):
            h.update(blk)
    return h.hexdigest().lower()


def read_reg_env(scope: str, name: str) -> str:
    if winreg is None:
        return ""
    hive = winreg.HKEY_LOCAL_MACHINE if scope == "Machine" else winreg.HKEY_CURRENT_USER
    sub = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment" if scope == "Machine" else r"Environment"
    try:
        with winreg.OpenKey(hive, sub) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return str(val)
    except OSError:
        return ""


def get_fresh_path_string() -> str:
    m = read_reg_env("Machine", "Path")
    u = read_reg_env("User", "Path")
    combined = ";".join(x for x in (m, u) if x)
    return combined or os.environ.get("Path", os.environ.get("PATH", ""))


def which_in_reg_path(cmd: str) -> Path | None:
    hit = shutil.which(cmd, path=get_fresh_path_string())
    return Path(hit) if hit else None


def resolve_auto_path(spec_path: str) -> Path | None:
    """Resolve portable `auto:*` discovery tokens to concrete paths on the host machine."""
    if not spec_path.startswith("auto:"):
        return Path(spec_path)
    token = spec_path[5:]
    if token == "python_root":
        py = which_in_reg_path("python")
        if not py:
            return None
        parent = py.parent
        if parent.name.lower() == "current" and parent.parent != parent:
            return parent.parent
        if "windowsapps" in str(parent).lower():
            return None
        return parent
    if token == "git_root":
        g = which_in_reg_path("git")
        if not g:
            return None
        if g.parent.name.lower() in {"cmd", "bin", "mingw64"}:
            return g.parent.parent
        return g.parent
    if token == "node_root":
        n = which_in_reg_path("node")
        if not n:
            return None
        return n.parent
    if token == "uv_cache":
        env_dir = read_reg_env("User", "UV_CACHE_DIR") or os.environ.get("UV_CACHE_DIR", "")
        if env_dir:
            return Path(env_dir)
        uv = which_in_reg_path("uv")
        if uv:
            try:
                r = subprocess.run([str(uv), "cache", "dir"], capture_output=True, text=True, timeout=10)
                if r.returncode == 0 and r.stdout.strip():
                    return Path(r.stdout.strip().splitlines()[-1])
            except Exception:
                return None
        return None
    return None


def local_group_exists(group_name: str) -> bool | None:
    """Return True if group exists, False if confirmed absent (NET 2220), None if query failed."""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["net.exe", "localgroup", group_name], capture_output=True, timeout=10)
    except Exception:
        return None
    if r.returncode == 0:
        return True
    err = r.stderr.decode("mbcs", errors="replace")
    if "2220" in err or "could not be found" in err.lower():
        return False
    return None


def get_icacls_text(target: Path) -> tuple[bool, str]:
    """Run icacls.exe safely with timeout and exit-code check."""
    try:
        r = subprocess.run(["icacls.exe", str(target)], capture_output=True, timeout=15)
    except Exception:
        return False, ""
    if r.returncode != 0:
        return False, ""
    return True, r.stdout.decode("mbcs", errors="replace")


def find_winget_binaries(exe_name: str) -> list[Path]:
    la = os.environ.get("LOCALAPPDATA", "")
    if not la:
        return []
    root = Path(la) / "Microsoft" / "WinGet" / "Packages"
    if not root.is_dir():
        return []
    try:
        return sorted(p for p in root.rglob(exe_name) if p.is_file())
    except OSError:
        return []


def detect_local_agy_version() -> str:
    la = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    for folder in ("Antigravity", "antigravity"):
        asar = la / "Programs" / folder / "resources" / "app.asar"
        if asar.is_file():
            try:
                raw = asar.read_bytes()
            except OSError:
                continue
            m = re.search(rb'"name"\s*:\s*"antigravity"[^\}]{0,500}"version"\s*:\s*"([0-9]+\.[0-9]+\.[0-9]+)"', raw)
            if m:
                return m.group(1).decode("ascii")
    return ""


def is_per_user_profile_dir(path: Path) -> bool:
    up = os.environ.get("USERPROFILE", "")
    if not up:
        return False
    try:
        path.resolve().relative_to(Path(up).resolve())
        return True
    except ValueError:
        return False


def evaluate_plan(spec: dict[str, Any]) -> dict[str, Any]:
    drifts: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}
    unverified_mirrors: list[str] = []
    unknown_groups: list[str] = []

    has_codex_group = local_group_exists("CodexSandboxUsers")
    if has_codex_group is None:
        unknown_groups.append("CodexSandboxUsers")

    # 1. Protected read-only directories ACLs + Owner-SID check (catches implicit WRITE_DAC)
    ro_results = []
    for item in spec.get("protected_readonly_dirs", []):
        resolved = resolve_auto_path(item["path"])
        if resolved is None or not resolved.is_dir():
            rec: dict[str, Any] = {
                "id": item["id"],
                "path": redact(str(resolved)) if resolved else item["path"],
                "exists": False,
                "skipped_optional": bool(item.get("optional_if_missing")),
            }
            if not item.get("optional_if_missing"):
                cat = "layout_not_adopted" if not str(item["path"]).startswith("auto:") else "host_defect"
                drifts.append({
                    "domain": "acl",
                    "id": item["id"],
                    "scope": "admin",
                    "category": cat,
                    "detail": f"missing dir {rec['path']}",
                })
            ro_results.append(rec)
            continue

        if re.match(r"^[A-Za-z]:\\?$", str(resolved)):
            ro_results.append({"id": item["id"], "path": str(resolved), "exists": True, "skipped_drive_root": True})
            continue

        if is_per_user_profile_dir(resolved):
            ro_results.append({"id": item["id"], "path": redact(str(resolved)), "exists": True, "scope": "per_user_profile_skipped"})
            continue

        acl_ok, acl = get_icacls_text(resolved)
        if not acl_ok:
            rec = {"id": item["id"], "path": redact(str(resolved)), "exists": True, "acl_status": "unknown_icacls_failed"}
            drifts.append({
                "domain": "acl",
                "id": item["id"],
                "scope": "admin",
                "category": "host_defect",
                "detail": f"path={rec['path']} icacls_failed",
            })
            ro_results.append(rec)
            continue

        req_rx = [pr for pr in item.get("require_rx", []) if pr != "CodexSandboxUsers" or has_codex_group is True]
        missing_rx = [pr for pr in req_rx if not has_rx_ace(acl, pr)]
        app_rx = has_rx_ace(acl, "ALL APPLICATION PACKAGES")
        bad_writes = has_non_admin_write(acl) if item.get("forbid_non_admin_write") else []
        owner_sid = get_windows_path_owner_sid(resolved)
        owner_is_admin: bool | None = (owner_sid in ADMIN_OWNER_SIDS) if owner_sid else None
        owner_risk = bool(item.get("forbid_non_admin_write") and owner_is_admin is False)

        rec = {
            "id": item["id"],
            "path": redact(str(resolved)),
            "exists": True,
            "acl_status": "checked",
            "codex_group_state": "present" if has_codex_group is True else ("absent" if has_codex_group is False else "unknown"),
            "missing_rx": missing_rx,
            "appcontainer_rx": app_rx,
            "non_admin_write_hits": len(bad_writes),
            "owner_is_admin": owner_is_admin,
        }
        if missing_rx or bad_writes or owner_risk or (item.get("require_appcontainer_rx") and not app_rx):
            drifts.append({
                "domain": "acl",
                "id": item["id"],
                "scope": "admin",
                "category": "host_defect",
                "detail": (
                    f"path={rec['path']} missing_rx={missing_rx} app_rx={app_rx} "
                    f"non_admin_writes={len(bad_writes)} owner_is_admin={owner_is_admin}"
                ),
            })
        ro_results.append(rec)
    checks["protected_readonly_dirs"] = ro_results

    # 2. Private user cache dirs (forbid other users / Authenticated Users ALLOW ACEs)
    priv_results = []
    for item in spec.get("private_user_cache_dirs", []):
        resolved = resolve_auto_path(item["path"])
        if resolved is None or not resolved.is_dir():
            priv_results.append({"id": item["id"], "exists": False})
            continue
        acl_ok, acl = get_icacls_text(resolved)
        if not acl_ok:
            priv_results.append({"id": item["id"], "path": redact(str(resolved)), "exists": True, "acl_status": "unknown_icacls_failed"})
            drifts.append({
                "domain": "private_cache_acl",
                "id": item["id"],
                "scope": "admin",
                "category": "host_defect",
                "detail": f"path={redact(str(resolved))} icacls_failed",
            })
            continue
        leaks = [
            redact(ln.strip())
            for ln in acl.splitlines()
            if ln.strip() and not DENY_ACE_RX.search(ln) and PRIVATE_OTHER_USERS_RX.search(ln)
        ]
        priv_results.append({"id": item["id"], "path": redact(str(resolved)), "exists": True, "other_user_ace_hits": len(leaks)})
        if item.get("forbid_other_users") and leaks:
            drifts.append({
                "domain": "private_cache_acl",
                "id": item["id"],
                "scope": "admin",
                "category": "host_defect",
                "detail": f"path={redact(str(resolved))} other_user_aces={len(leaks)}",
            })
    checks["private_user_cache_dirs"] = priv_results

    # 3. Machine + User PATH hygiene
    m_path = read_reg_env("Machine", "Path")
    u_path = read_reg_env("User", "Path")
    m_entries = [e.strip().strip('"') for e in m_path.split(";") if e.strip()]
    u_entries = [e.strip().strip('"') for e in u_path.split(";") if e.strip()]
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
        drifts.append({"domain": "path", "id": "machine_drive_root", "scope": "admin", "category": "host_defect", "detail": f"roots={m_roots}"})
    if spec["path_hygiene"].get("forbid_user_drive_root") and u_roots:
        drifts.append({"domain": "path", "id": "user_drive_root", "scope": "user", "category": "host_defect", "detail": f"roots={u_roots}"})
    if missing_req:
        drifts.append({"domain": "path", "id": "missing_machine_entries", "scope": "admin", "category": "layout_not_adopted", "detail": f"missing={missing_req}"})

    # 4. WinGet -> machine tools_dir mirror SHA-256 sync
    mspec = spec["winget_mirror_sync"]
    tdir = Path(mspec["tools_dir"])
    req_sha = bool(mspec.get("require_sha256_match", True))
    mirror_status: dict[str, str] = {}
    for tool in mspec.get("tools", []):
        dst = tdir / f"{tool}.exe"
        srcs = find_winget_binaries(f"{tool}.exe")
        if len(srcs) > 1:
            mirror_status[tool] = "ambiguous_winget_src"
            drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "category": "host_defect", "detail": f"multiple WinGet sources ({len(srcs)})"})
            continue
        src = srcs[0] if srcs else None
        if not dst.is_file():
            mirror_status[tool] = "missing"
            if src is not None:
                drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "category": "layout_not_adopted", "detail": f"winget binary exists but mirror missing at {dst}"})
        elif src is None:
            mirror_status[tool] = "present_no_winget_src"
            unverified_mirrors.append(tool)
        elif not req_sha:
            mirror_status[tool] = "present_sha_check_disabled"
        else:
            try:
                h_dst = sha256_file(dst)
                h_src = sha256_file(src)
            except OSError:
                mirror_status[tool] = "unreadable"
                drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "category": "host_defect", "detail": "failed to read SHA-256"})
                continue
            if h_dst == h_src:
                mirror_status[tool] = "synced"
            else:
                mirror_status[tool] = "drifted"
                drifts.append({"domain": "mirror", "id": tool, "scope": "admin", "category": "host_defect", "detail": "sha256 mismatch with WinGet"})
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
        cat = "layout_not_adopted" if not rg_cfg_p.is_file() else "host_defect"
        drifts.append({"domain": "ripgrep", "id": "ripgreprc", "scope": "admin", "category": cat, "detail": str(checks["ripgrep_config"])})

    # 6. WorkBuddy skillOverrides hygiene
    wb_spec = spec.get("workbuddy_hygiene", {})
    wb_p = Path.home() / ".workbuddy" / "settings.json"
    wb_opt = bool(wb_spec.get("optional_if_not_installed", True))
    wb_bad: list[str] = []
    if wb_p.is_file():
        try:
            wb_doc = json.loads(wb_p.read_text(encoding="utf-8"))
            ov = wb_doc.get("skillOverrides") or {}
            wb_bad = [k for k in wb_spec.get("forbid_skill_overrides", []) if k in ov]
        except Exception:
            wb_bad = ["UNREADABLE"]
    checks["workbuddy_hygiene"] = {"settings_exists": wb_p.is_file(), "forbidden_overrides_present": wb_bad}
    if wb_p.is_file() and wb_bad:
        drifts.append({"domain": "workbuddy", "id": "skill_overrides", "scope": "user", "category": "host_defect", "detail": f"present={wb_bad}"})
    elif not wb_p.is_file() and not wb_opt:
        drifts.append({"domain": "workbuddy", "id": "not_installed", "scope": "user", "category": "host_defect", "detail": "WorkBuddy settings missing"})

    # 7. DSH generic permission hygiene (sanitized enum state, no raw env echo)
    dsh_spec = spec.get("dsh_hygiene", {})
    dsh_opt = bool(dsh_spec.get("optional_if_not_installed", True))
    dsh_home = Path(os.environ.get("APPDATA", "")) / "dsh-desktop" / "harness"
    dsh_user_dir = Path.home() / ".dsh"
    dsh_installed = dsh_home.is_dir() or dsh_user_dir.is_dir() or bool(which_in_reg_path("dsh") or shutil.which("dsh"))
    dsh_perm_raw = (
        hf_common.read_effective_env("DSH_PERMISSION_MODE")
        if os.environ.get("HF_PROCESS_ENV_ONLY") == "1"
        else (
            read_reg_env("User", "DSH_PERMISSION_MODE")
            or read_reg_env("Machine", "DSH_PERMISSION_MODE")
            or os.environ.get("DSH_PERMISSION_MODE", "")
        )
    )
    dsh_perm_state = sanitize_dsh_permission_mode(dsh_perm_raw)
    checks["dsh_hygiene"] = {
        "installed": dsh_installed,
        "permission_mode_state": dsh_perm_state,
    }
    if dsh_installed:
        if dsh_spec.get("require_permission_mode_env") and dsh_perm_state == "unset":
            drifts.append({"domain": "dsh", "id": "permission_mode_env", "scope": "user", "category": "host_defect", "detail": "DSH_PERMISSION_MODE unset"})
        elif dsh_spec.get("forbid_danger_full_access_default") and dsh_perm_state == "danger-full-access":
            drifts.append({"domain": "dsh", "id": "permission_mode_env", "scope": "user", "category": "host_defect", "detail": "DSH_PERMISSION_MODE set to danger-full-access"})
    elif not dsh_opt:
        drifts.append({"domain": "dsh", "id": "not_installed", "scope": "user", "category": "host_defect", "detail": "DSH not installed"})

    # 7b. OpenCode hygiene (checks persisted registry PATH + string-aware JSONC stripping)
    oc_spec = spec.get("opencode_hygiene", {})
    oc_opt = bool(oc_spec.get("optional_if_not_installed", True))
    oc_cfg = Path.home() / ".config" / "opencode" / "opencode.jsonc"
    oc_app = Path(os.environ.get("APPDATA", "")) / "ai.opencode.desktop"
    oc_reg_cli = which_in_reg_path("opencode")
    oc_proc_cli = shutil.which("opencode")
    oc_installed = oc_cfg.is_file() or oc_app.is_dir() or bool(oc_reg_cli or oc_proc_cli)
    oc_shell_ok = False
    if oc_cfg.is_file():
        raw_oc = oc_cfg.read_text(encoding="utf-8", errors="replace")
        rec_sh = oc_spec.get("recommended_shell", "pwsh")
        try:
            oc_doc = loads_jsonc(raw_oc)
            sh_val = str(oc_doc.get("shell", "")).strip().lower() if isinstance(oc_doc, dict) else ""
            oc_shell_ok = sh_val == rec_sh.lower() or sh_val.endswith("\\pwsh.exe")
        except Exception:
            oc_shell_ok = False
    checks["opencode_hygiene"] = {
        "installed": oc_installed,
        "registry_cli_on_path": bool(oc_reg_cli),
        "process_cli_on_path": bool(oc_proc_cli),
        "config_exists": oc_cfg.is_file(),
        "shell_pwsh_configured": oc_shell_ok,
    }
    if oc_installed:
        if oc_spec.get("require_cli_on_path") and not oc_reg_cli:
            drifts.append({"domain": "opencode", "id": "cli_on_path", "scope": "machine", "category": "layout_not_adopted", "detail": "opencode CLI not found in persisted Machine+User PATH"})
        if oc_cfg.is_file() and oc_spec.get("recommended_shell") and not oc_shell_ok:
            drifts.append({"domain": "opencode", "id": "shell_pwsh", "scope": "user", "category": "host_defect", "detail": "opencode.jsonc missing recommended shell=pwsh"})
    elif not oc_opt:
        drifts.append({"domain": "opencode", "id": "not_installed", "scope": "user", "category": "host_defect", "detail": "OpenCode not installed"})

    # 8. Section-aware .wslconfig & Antigravity local version (strictly zero WSL cold-start)
    wa_spec = spec.get("wsl_and_antigravity", {})
    wsl_opt = bool(wa_spec.get("optional_if_no_wsl", True))
    wsl_cfg = Path.home() / ".wslconfig"
    wsl_reg_state = "unknown"
    has_wsl_reg = False
    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Lxss") as k:
                has_wsl_reg = winreg.QueryInfoKey(k)[0] > 0
                wsl_reg_state = "registered" if has_wsl_reg else "none"
        except FileNotFoundError:
            has_wsl_reg = False
            wsl_reg_state = "none"
        except OSError:
            has_wsl_reg = False
            wsl_reg_state = "unknown"
    req_sections = wa_spec.get("wslconfig_required", {})
    wsl_missing: list[str] = []
    if has_wsl_reg or wsl_cfg.is_file() or not wsl_opt:
        parsed_ini = parse_ini_sections(wsl_cfg.read_text(encoding="utf-8", errors="replace")) if wsl_cfg.is_file() else {}
        for sec, kv in req_sections.items():
            sec_map = parsed_ini.get(sec.lower(), {})
            for k, v in kv.items():
                got = sec_map.get(k.lower())
                if got is None or got.lower() != str(v).lower():
                    wsl_missing.append(f"[{sec}]{k}={v}")
    agy_ver = detect_local_agy_version()
    checks["wsl_and_antigravity"] = {
        "wsl_registry_state": wsl_reg_state,
        "wsl_distros_registered": has_wsl_reg,
        "wslconfig_exists": wsl_cfg.is_file(),
        "wslconfig_missing_or_mismatched": wsl_missing,
        "local_antigravity_version": agy_ver or "not_detected",
    }
    if (has_wsl_reg or wsl_cfg.is_file() or not wsl_opt) and wsl_missing:
        drifts.append({"domain": "wslconfig", "id": "wslconfig_keys", "scope": "user", "category": "host_defect", "detail": f"missing_or_wrong={wsl_missing}"})

    checks["verification_gaps"] = {
        "unverified_mirrors": unverified_mirrors,
        "unknown_groups": unknown_groups,
        "unknown_write_dac": [],
    }

    return {
        "schema_version": "2.2",
        "checked_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "drift_count": len(drifts),
        "host_defect_count": sum(1 for d in drifts if d.get("category") != "layout_not_adopted"),
        "layout_not_adopted_count": sum(1 for d in drifts if d.get("category") == "layout_not_adopted"),
        "drifts": drifts,
        "checks": checks,
    }


def _exclusive_write_probe(directory: Path) -> tuple[bool, str]:
    """Attempt exclusive file creation with a random filename; returns (refused_by_acl, reason).

    Strictly separates creation (`os.open`) from write/close/unlink AND checks `exc.winerror`
    BEFORE checking `isinstance(exc, PermissionError)`:
      - On Windows, WinError 19 (ERROR_WRITE_PROTECT) and WinError 32 (ERROR_SHARING_VIOLATION)
        map to Python `PermissionError`; checking `winerror` first guarantees ONLY WinError 5 / 1314
        count as ACL refusal.
      - On POSIX (`winerror is None`), `EACCES` / `EPERM` / `PermissionError` count as ACL refusal.
      - Once `os.open` succeeds, the directory IS writable (`refused_by_acl=False`), and `fd` is
        ALWAYS closed and `probe` ALWAYS unlinked in `finally` regardless of write errors.
    """
    probe = directory / f".__hf_probe_{os.getpid()}_{secrets.token_hex(6)}"
    try:
        fd = os.open(str(probe), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except OSError as exc:
        winerr = getattr(exc, "winerror", None)
        if winerr is not None:
            if winerr in (5, 1314):
                return True, f"AccessDenied_WinError_{winerr}"
            return False, f"Unexpected_OSError_{winerr}"
        if exc.errno in (errno.EACCES, errno.EPERM) or isinstance(exc, PermissionError):
            return True, "PermissionError_AccessDenied"
        return False, f"Unexpected_OSError_{exc.errno}"

    # Creation succeeded -> directory is NOT write-protected by ACL; always close & unlink cleanly.
    write_err = ""
    cleanup_err = ""
    try:
        try:
            os.write(fd, b"probe")
        except OSError as exc:
            write_err = f"_write_err_{getattr(exc, 'winerror', exc.errno)}"
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            probe.unlink()
        except OSError as exc:
            cleanup_err = f"_cleanup_failed_{getattr(exc, 'winerror', exc.errno)}"
    return False, f"WRITE_UNEXPECTEDLY_SUCCEEDED{write_err}{cleanup_err}"


def run_verify(spec: dict[str, Any], *, probe_agent_clis: bool = False) -> dict[str, Any]:
    report = evaluate_plan(spec)
    is_elevated = is_windows_process_elevated()

    # 1. Negative non-elevated write-refusal + WRITE_DAC refusal on shared protected_readonly_dirs
    write_refusal: list[dict[str, Any]] = []
    unknown_write_dac: list[str] = []
    require_wdac_false = (os.name == "nt" and is_elevated is not True)
    for item in spec.get("protected_readonly_dirs", []):
        if not item.get("negative_write_refusal"):
            continue
        p = resolve_auto_path(item["path"])
        if p is None or not p.is_dir():
            if not item.get("optional_if_missing"):
                write_refusal.append({"id": item["id"], "refused": False, "write_dac_refused": False, "reason": "dir_missing"})
            continue
        if is_per_user_profile_dir(p) or re.match(r"^[A-Za-z]:\\?$", str(p)):
            continue
        refused, reason = _exclusive_write_probe(p)
        wdac_granted = None if not require_wdac_false else check_windows_write_dac(p)
        wdac_refused: bool | None = (not wdac_granted) if wdac_granted is not None else None
        if require_wdac_false:
            # Fail closed on non-elevated Windows if WRITE_DAC is granted OR cannot be verified (None)
            effective_pass = bool(refused and wdac_granted is False)
            if refused and wdac_granted is True:
                reason = f"{reason}+WRITE_DAC_GRANTED_NON_ADMIN"
            elif refused and wdac_granted is None:
                reason = f"{reason}+WRITE_DAC_UNKNOWN"
                unknown_write_dac.append(item["id"])
        else:
            effective_pass = bool(refused)
        write_refusal.append({
            "id": item["id"],
            "path": redact(str(p)),
            "refused": effective_pass,
            "data_write_refused": refused,
            "write_dac_refused": wdac_refused,
            "reason": reason,
        })
    report.setdefault("checks", {}).setdefault("verification_gaps", {})["unknown_write_dac"] = unknown_write_dac

    all_refusals_pass: bool | None = all(x["refused"] for x in write_refusal) if write_refusal else None

    # 2. Live tool verification using ABSOLUTE paths from fresh Machine+User PATH (never bare cmd name!)
    fresh_env = dict(os.environ)
    fresh_path = get_fresh_path_string()
    fresh_env["Path"] = fresh_path
    rg_m = read_reg_env("Machine", "RIPGREP_CONFIG_PATH")
    if rg_m:
        fresh_env["RIPGREP_CONFIG_PATH"] = rg_m

    tool_probes: dict[str, dict[str, Any]] = {}
    core_cmds: list[tuple[str, list[str], bool]] = [
        ("rg", ["rg", "--version"], True),
        ("fd", ["fd", "--version"], True),
        ("uv", ["uv", "--version"], True),
        ("jq", ["jq", "--version"], False),
        ("gh", ["gh", "--version"], False),
        ("git", ["git", "--version"], True),
        ("node", ["node", "--version"], False),
        ("npm", ["npm.cmd", "--version"], False),
        ("python", ["python", "--version"], True),
        ("python3", ["python3", "--version"], False),
        ("pip", ["pip", "--version"], False),
    ]
    if probe_agent_clis:
        core_cmds.append(("opencode", ["opencode.cmd", "--version"], False))

    for cmd_name, args, required in core_cmds:
        resolved_bin = shutil.which(args[0], path=fresh_path)
        if not resolved_bin:
            if required:
                tool_probes[cmd_name] = {"rc": 127, "status": "missing"}
            continue
        try:
            r = subprocess.run(
                [resolved_bin, *args[1:]],
                env=fresh_env,
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=15,
            )
            tool_probes[cmd_name] = {"rc": r.returncode, "status": "ok" if r.returncode == 0 else "nonzero"}
        except subprocess.TimeoutExpired:
            tool_probes[cmd_name] = {"rc": 124, "status": "timeout"}
        except OSError as exc:
            tool_probes[cmd_name] = {"rc": -1, "status": f"exec_error_{getattr(exc, 'winerror', exc.errno)}"}

    # 3. Owner- and AppContainer-aware private uv cache verification:
    #    - Desktop owner (non-AppContainer): must be `writable` (else `unwritable`)
    #    - Inside an AppContainer sandbox with same User SID: Access Denied -> `isolated_inside_appcontainer` (PASS)
    #    - Non-owner restricted identity (e.g. CodexSandboxOffline): Access Denied -> `isolated_from_non_owner` (PASS),
    #      writable by non-owner -> `non_owner_write_leak` (FAIL!)
    uv_cache_status = "skipped_missing"
    in_appcontainer = is_windows_appcontainer_token()
    if spec.get("private_user_cache_dirs"):
        uv_cache_dir = resolve_auto_path(spec["private_user_cache_dirs"][0]["path"])
        if uv_cache_dir and uv_cache_dir.is_dir():
            cur_sid = get_current_process_user_sid()
            owner_sid = get_windows_path_owner_sid(uv_cache_dir)
            if cur_sid and owner_sid and cur_sid != owner_sid and is_elevated is not True:
                refused_uv, _ = _exclusive_write_probe(uv_cache_dir)
                uv_cache_status = "isolated_from_non_owner" if refused_uv else "non_owner_write_leak"
            elif in_appcontainer is True:
                refused_uv, _ = _exclusive_write_probe(uv_cache_dir)
                uv_cache_status = "isolated_inside_appcontainer" if refused_uv else "writable"
            else:
                probe_uv = uv_cache_dir / f".__hf_user_ok_{os.getpid()}_{secrets.token_hex(6)}"
                fd_uv: int | None = None
                try:
                    fd_uv = os.open(str(probe_uv), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    os.write(fd_uv, b"ok")
                    uv_cache_status = "writable"
                except OSError:
                    uv_cache_status = "unwritable"
                finally:
                    if fd_uv is not None:
                        try:
                            os.close(fd_uv)
                        except OSError:
                            pass
                        try:
                            probe_uv.unlink()
                        except OSError:
                            pass

    report["verify"] = {
        "process_elevated": is_elevated,
        "process_appcontainer": in_appcontainer,
        "negative_write_refusal": write_refusal,
        "all_write_refusals_passed": all_refusals_pass,
        "tool_probes": tool_probes,
        "all_tools_rc0": bool(tool_probes) and all(v["rc"] == 0 for v in tool_probes.values()),
        "user_uv_cache_status": uv_cache_status,
    }
    return report


def apply_user_drifts(spec: dict[str, Any], backup_dir: Path | None, approve: bool) -> dict[str, Any]:
    plan = evaluate_plan(spec)
    user_drifts = [d for d in plan["drifts"] if d.get("scope") == "user"]
    actions: list[str] = []
    if not user_drifts:
        return {"mode": "apply-user", "approved": approve, "actions": [], "status": "no_user_drifts"}

    # Lazily resolve backup_dir ONLY when approve=True (zero tempfile.gettempdir() probe in dry-run/plan!)
    eff_backup_dir = backup_dir
    if approve and eff_backup_dir is None:
        eff_backup_dir = Path(tempfile.gettempdir()) / "harness-foundry-backups"

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    verify_failed = False
    for d in user_drifts:
        if d["domain"] == "workbuddy" and d["id"] == "skill_overrides":
            wb_p = Path.home() / ".workbuddy" / "settings.json"
            if not approve:
                actions.append(f"DRY_RUN: would clear forbidden skillOverrides in {redact(str(wb_p))}")
                continue
            assert eff_backup_dir is not None
            eff_backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(wb_p, eff_backup_dir / f"settings.json.{ts}.bak")
            doc = json.loads(wb_p.read_text(encoding="utf-8"))
            ov = doc.get("skillOverrides") or {}
            for k in spec["workbuddy_hygiene"]["forbid_skill_overrides"]:
                ov.pop(k, None)
            doc["skillOverrides"] = ov
            wb_p.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            check_doc = json.loads(wb_p.read_text(encoding="utf-8"))
            left = [k for k in spec["workbuddy_hygiene"]["forbid_skill_overrides"] if k in (check_doc.get("skillOverrides") or {})]
            if left:
                verify_failed = True
                actions.append(f"VERIFY_FAILED: skillOverrides still contains {left}")
            else:
                actions.append("APPLIED: cleared forbidden WorkBuddy skillOverrides")
        elif d["domain"] == "wslconfig":
            wsl_p = Path.home() / ".wslconfig"
            req_secs = spec["wsl_and_antigravity"]["wslconfig_required"]
            if not approve:
                actions.append(f"DRY_RUN: would upsert section-scoped keys {d['detail']} in %USERPROFILE%\\.wslconfig")
                continue
            assert eff_backup_dir is not None
            eff_backup_dir.mkdir(parents=True, exist_ok=True)
            if wsl_p.is_file():
                shutil.copy2(wsl_p, eff_backup_dir / f".wslconfig.{ts}.bak")
            raw = wsl_p.read_text(encoding="utf-8", errors="replace") if wsl_p.is_file() else ""
            updated = upsert_ini_sections(raw, req_secs)
            wsl_p.write_text(updated, encoding="utf-8")
            parsed = parse_ini_sections(wsl_p.read_text(encoding="utf-8", errors="replace"))
            still_bad: list[str] = []
            for sec, kv in req_secs.items():
                for k, v in kv.items():
                    if parsed.get(sec.lower(), {}).get(k.lower(), "").lower() != str(v).lower():
                        still_bad.append(f"[{sec}]{k}={v}")
            if still_bad:
                verify_failed = True
                actions.append(f"VERIFY_FAILED: .wslconfig still mismatched {still_bad}")
            else:
                actions.append("APPLIED: upserted section-scoped keys in %USERPROFILE%\\.wslconfig")
        else:
            actions.append(f"MANUAL_OR_DEDICATED_HEAL_REQUIRED: {d['domain']}:{d['id']} ({d['detail']})")

    return {"mode": "apply-user", "approved": approve, "actions": actions, "status": "verify_failed" if verify_failed else "ok"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.2 Portable Declarative Desired-State Reconciler")
    ap.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    ap.add_argument("--mode", choices=["plan", "verify", "apply-user"], default="plan")
    ap.add_argument("--approve", action="store_true", help="Required for --mode apply-user mutations")
    ap.add_argument("--probe-agent-clis", action="store_true", help="Opt-in: also run optional agent CLI --version checks during verify")
    # Default None so `--mode plan` NEVER calls tempfile.gettempdir() (strictly zero O_CREAT probes!)
    ap.add_argument("--backup-dir", type=Path, default=None)
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--strict", action="store_true", help="Exit 2 when drift_count > 0 or any verify check fails")
    ap.add_argument("--strict-unverified", action="store_true", help="Also exit 2 when mirrors lack WinGet sources or required groups are unknown")
    args = ap.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    if args.mode == "plan":
        res = evaluate_plan(spec)
    elif args.mode == "verify":
        res = run_verify(spec, probe_agent_clis=args.probe_agent_clis)
    else:
        res = apply_user_drifts(spec, args.backup_dir, args.approve)

    if args.as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        if args.mode in ("plan", "verify"):
            print(
                f"schema=harness-foundry-reconcile/v2.2 mode={args.mode} "
                f"drift_count={res['drift_count']} host_defects={res['host_defect_count']} "
                f"layout_not_adopted={res['layout_not_adopted_count']}"
            )
            for d in res["drifts"]:
                print(f"  DRIFT [{d['scope']}/{d.get('category', 'host_defect')}] {d['domain']}.{d['id']}: {d['detail']}")
            gaps = res["checks"].get("verification_gaps", {})
            if gaps.get("unverified_mirrors"):
                print(f"unverified_mirrors={','.join(gaps['unverified_mirrors'])}")
            if gaps.get("unknown_groups"):
                print(f"unknown_groups={','.join(gaps['unknown_groups'])}")
            if gaps.get("unknown_write_dac"):
                print(f"unknown_write_dac={','.join(gaps['unknown_write_dac'])}")
            if args.mode == "verify":
                v = res["verify"]
                wr_pass = "not_applicable" if v["all_write_refusals_passed"] is None else str(v["all_write_refusals_passed"]).lower()
                print(f"verify_write_refusals_all_pass={wr_pass}")
                for wr in v["negative_write_refusal"]:
                    wd = "na" if wr.get("write_dac_refused") is None else str(wr["write_dac_refused"]).lower()
                    print(f"  WRITE_REFUSAL {wr['id']}: refused={str(wr['refused']).lower()} write_dac_refused={wd} ({wr['reason']})")
                print(f"verify_all_tools_rc0={str(v['all_tools_rc0']).lower()}")
                for tn, tv in v["tool_probes"].items():
                    print(f"  TOOL {tn}: rc={tv['rc']} status={tv['status']}")
                print(f"verify_user_uv_cache_status={v['user_uv_cache_status']}")
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))

    if args.mode == "apply-user" and res.get("status") == "verify_failed":
        return 2
    if args.strict_unverified and args.mode in ("plan", "verify"):
        gaps = res["checks"].get("verification_gaps", {})
        if gaps.get("unverified_mirrors") or gaps.get("unknown_groups") or gaps.get("unknown_write_dac"):
            return 2
    if args.strict:
        if args.mode == "plan" and res["drift_count"] > 0:
            return 2
        if args.mode == "verify":
            v = res["verify"]
            if (
                res["drift_count"] > 0
                or v["all_write_refusals_passed"] is not True
                or not v["all_tools_rc0"]
                or v["user_uv_cache_status"] in ("unwritable", "non_owner_write_leak")
            ):
                return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
