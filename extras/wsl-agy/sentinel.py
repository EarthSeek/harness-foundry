#!/usr/bin/env python3
"""Portable Zero-Wakeup Self-Healing Sentinel for EarthSeek/harness-foundry (v2.2).

Strictly READ-ONLY / ZERO-WRITE / ZERO-WAKEUP by default:
  Running `python -B -X utf8 extras/wsl-agy/sentinel.py --once` NEVER writes bytecode caches,
  NEVER creates directories, NEVER writes state files, NEVER wakes stopped WSL distros,
  NEVER downloads binaries, and NEVER stops processes. It prints a sanitized JSON
  diagnostic plan to stdout (WSL distro names redacted unless --show-distro-names).

Active actions require explicit opt-in flags:
  --write-state        Create %LOCALAPPDATA%\\HarnessFoundry and persist state/status JSON
  --allow-prewarm      Run extras/wsl-agy/wsl_agy_prewarm.py when local Antigravity version bumps
                       (strictly requires target distro already running unless --allow-cold-start)
  --allow-zcode-reap   Reclaim idle ZCode WSL daemon RAM (#1303) ONLY when WSL running-list
                       query succeeded, target distro is running, AND tasklist confirms ZCode.exe stopped

Usage:
  python -B -X utf8 extras/wsl-agy/sentinel.py --once
  python -B -X utf8 extras/wsl-agy/sentinel.py --once --write-state --allow-prewarm --allow-zcode-reap
  python -B -X utf8 extras/wsl-agy/sentinel.py --install-task --approve
  python -B -X utf8 extras/wsl-agy/sentinel.py --uninstall-task --approve
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing any stdlib or sibling modules so --once writes ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import datetime
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

EXTRA_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXTRA_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import hf_common  # noqa: E402
import reconcile  # noqa: E402

STATE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "HarnessFoundry"
STATE_FILE = STATE_DIR / "sentinel-state.json"
STATUS_FILE = STATE_DIR / "last-sentinel.json"
TASK_NAME = "HarnessFoundry-Sentinel"


def decode_wsl_output(raw: bytes) -> str:
    """Decode wsl.exe stdout/stderr safely whether UTF-16LE or UTF-8."""
    if not raw:
        return ""
    if b"\x00" in raw:
        return raw.decode("utf-16le", errors="replace").lstrip("\ufeff")
    return raw.decode("utf-8", errors="replace").lstrip("\ufeff")


def list_running_wsl_distros() -> tuple[bool, list[str], str]:
    """Zero-wakeup query of currently running WSL distros (UTF-16LE safe).

    Returns (query_ok, distros, error_reason). Never treats non-zero wsl.exe output as distro names.
    """
    try:
        r = subprocess.run(["wsl.exe", "--list", "--running", "--quiet"], capture_output=True, timeout=10)
    except FileNotFoundError:
        return False, [], "wsl_not_found"
    except subprocess.TimeoutExpired:
        return False, [], "wsl_timeout"
    except OSError as exc:
        return False, [], f"wsl_oserror_{getattr(exc, 'winerror', exc.errno)}"
    if r.returncode != 0:
        return False, [], f"wsl_rc_{r.returncode}"
    text = decode_wsl_output(r.stdout)
    distros = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return True, distros, ""


def detect_ssh_wsl_target(preferred_host: str = "auto") -> tuple[str, str]:
    """Auto-discover Antigravity WSL distro & user from active ~/.ssh/config ProxyCommand lines.

    Ignores blank lines, `#` comment lines, and inline `#` comments preceded by spaces OR tabs.
    Supports explicit `preferred_host` selection; in `auto` mode prioritizes host aliases
    containing `antigravity` or `wsl` over unrelated SSH hosts.
    """
    ssh_cfg = Path.home() / ".ssh" / "config"
    if not ssh_cfg.is_file():
        return "", ""
    try:
        txt = ssh_cfg.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""

    candidates: list[tuple[list[str], str, str]] = []
    current_hosts: list[str] = []
    for raw_line in txt.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        # Strip unquoted inline comments preceded by ANY whitespace (space or tab)
        line = re.split(r"\s+#", line, maxsplit=1)[0].strip()
        if not line:
            continue
        m_host = re.match(r"^Host\s+(.+)$", line, re.I)
        if m_host:
            current_hosts = m_host.group(1).strip().split()
            continue
        if not current_hosts or all(h == "*" for h in current_hosts):
            continue
        m_pc = re.match(r"^ProxyCommand\s+(.+)$", line, re.I)
        if not m_pc:
            continue
        pc = m_pc.group(1)
        if "wsl.exe" not in pc.lower() and not re.search(r"\bwsl\b", pc, re.I):
            continue
        m_d = re.search(r"(?:^|\s)(?:-d|--distribution)\s+(\"[^\"]+\"|\S+)", pc, re.I)
        m_u = re.search(r"(?:^|\s)(?:-u|--user)\s+(\"[^\"]+\"|\S+)", pc, re.I)
        if m_d and m_u:
            candidates.append((list(current_hosts), m_d.group(1).strip('"'), m_u.group(1).strip('"')))

    if not candidates:
        return "", ""

    pref = (preferred_host or "auto").strip()
    if pref and pref.lower() != "auto":
        for hosts, distro, user in candidates:
            if any(h.lower() == pref.lower() for h in hosts):
                return distro, user
        return "", ""

    # Auto mode: prefer explicit antigravity/wsl host aliases over unrelated Host blocks
    for keyword in ("antigravity", "agy", "wsl"):
        for hosts, distro, user in candidates:
            if any(keyword in h.lower() for h in hosts):
                return distro, user
    return candidates[0][1], candidates[0][2]


def resolve_wsl_target(
    cfg_distro: str,
    cfg_user: str,
    running: list[str],
    *,
    kind: str,
    preferred_ssh_host: str = "auto",
) -> tuple[str, str]:
    if cfg_distro != "auto" and cfg_user != "auto":
        return cfg_distro, cfg_user
    if kind == "antigravity":
        d, u = detect_ssh_wsl_target(preferred_host=preferred_ssh_host)
        return (d if cfg_distro == "auto" else cfg_distro), (u if cfg_user == "auto" else cfg_user)
    if kind == "zcode":
        z_distros = [d for d in running if "zcode" in d.lower()]
        d = z_distros[0] if z_distros else ""
        u = "" if cfg_user == "auto" else cfg_user
        return (d if cfg_distro == "auto" else cfg_distro), u
    return "", ""


def get_process_state(image_name: str) -> str:
    """Return 'running', 'not_running', or 'unknown' (fail-safe on any query failure)."""
    try:
        r = subprocess.run(
            ["tasklist.exe", "/FI", f"IMAGENAME eq {image_name}", "/NH", "/FO", "CSV"],
            capture_output=True,
            timeout=10,
        )
    except Exception:
        return "unknown"
    if r.returncode != 0:
        return "unknown"
    out = r.stdout.decode("mbcs", errors="replace")
    return "running" if image_name.lower() in out.lower() else "not_running"


def is_process_running(image_name: str) -> bool:
    """Backwards-compatible fail-safe wrapper: treats 'unknown' as running."""
    return get_process_state(image_name) != "not_running"


def _fmt_distro(name: str, show_distro_names: bool, label: str = "<wsl-distro>") -> str:
    return name if show_distro_names else label


def run_once(
    spec_path: Path,
    *,
    write_state: bool = False,
    allow_prewarm: bool = False,
    allow_cold_start: bool = False,
    allow_first_run_prewarm: bool = False,
    allow_zcode_reap: bool = False,
    show_distro_names: bool = False,
    ssh_host: str = "",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    state: dict[str, Any] = {}
    if STATE_FILE.is_file():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    wsl_query_ok, running, wsl_query_err = list_running_wsl_distros()
    events: list[str] = []
    if not wsl_query_ok:
        events.append(f"wsl_running_query_unknown:{wsl_query_err}")

    # 1. Antigravity version drift check (strictly separates observed vs prewarmed version)
    local_agy_ver = reconcile.detect_local_agy_version()
    last_prewarmed_ver = str(state.get("last_prewarmed_agy_version", ""))
    last_observed_ver = str(state.get("last_observed_agy_version", ""))
    wa = spec.get("wsl_and_antigravity", {})
    preferred_host = ssh_host or str(wa.get("antigravity_ssh_host", "auto"))
    agy_distro, agy_user = resolve_wsl_target(
        wa.get("antigravity_wsl_distro", "auto"),
        wa.get("antigravity_wsl_user", "auto"),
        running,
        kind="antigravity",
        preferred_ssh_host=preferred_host,
    )
    agy_distro_pub = _fmt_distro(agy_distro, show_distro_names, "<agy-wsl-distro>")

    if not local_agy_ver:
        events.append("antigravity_not_detected_skip")
    elif not agy_distro or not agy_user:
        events.append("antigravity_wsl_ssh_not_configured_skip")
    elif last_prewarmed_ver and local_agy_ver == last_prewarmed_ver:
        events.append(f"antigravity_version_synced:{local_agy_ver}")
    elif not last_prewarmed_ver and not allow_first_run_prewarm and (not last_observed_ver or local_agy_ver == last_observed_ver):
        # Never claim version_synced until an actual prewarm succeeds; record observed version separately
        events.append(f"antigravity_baseline_unrecorded:{local_agy_ver}")
        if write_state:
            state["last_observed_agy_version"] = local_agy_ver
    else:
        prev_ref = last_prewarmed_ver or last_observed_ver or "none"
        if not allow_prewarm:
            events.append(f"antigravity_version_drift_plan:{prev_ref}->{local_agy_ver}")
            if write_state:
                state["last_observed_agy_version"] = local_agy_ver
        elif not wsl_query_ok:
            events.append(f"antigravity_prewarm_skipped_wsl_unknown:{local_agy_ver}")
        elif (agy_distro not in running) and not allow_cold_start:
            events.append(f"antigravity_prewarm_skipped_distro_stopped:{agy_distro_pub}")
        else:
            prewarm_script = EXTRA_DIR / "wsl_agy_prewarm.py"
            try:
                r = subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", str(prewarm_script), "--distro", agy_distro, "--user", agy_user, "--mode", "all"],
                    capture_output=True,
                    text=True,
                    timeout=600,
                )
                if r.returncode == 0:
                    state["last_observed_agy_version"] = local_agy_ver
                    state["last_prewarmed_agy_version"] = local_agy_ver
                    events.append(f"prewarmed_antigravity:{local_agy_ver}")
                else:
                    events.append(f"prewarm_failed:{local_agy_ver}:rc={r.returncode}")
            except subprocess.TimeoutExpired:
                events.append(f"prewarm_failed:{local_agy_ver}:timeout")
            except OSError as exc:
                events.append(f"prewarm_failed:{local_agy_ver}:oserror_{getattr(exc, 'winerror', exc.errno)}")

    # 2. Idle ZCode WSL daemon RAM reclaim (zero-wakeup, fail-safe on query errors)
    z_distro, z_user = resolve_wsl_target(
        wa.get("zcode_idle_reap_distro", "auto"),
        wa.get("zcode_idle_reap_user", "auto"),
        running,
        kind="zcode",
    )
    z_distro_pub = _fmt_distro(z_distro, show_distro_names, "<zcode-wsl-distro>")
    if not wsl_query_ok:
        events.append("zcode_reap_skipped_wsl_unknown")
    elif not z_distro or (z_distro not in running):
        events.append("zcode_distro_not_running_skip")
    elif not allow_zcode_reap:
        events.append(f"zcode_reap_plan_only:{z_distro_pub}")
    else:
        proc_state = get_process_state("ZCode.exe")
        if proc_state == "unknown":
            events.append(f"zcode_process_query_unknown_skip:{z_distro_pub}")
        elif proc_state == "running":
            events.append(f"zcode_active_skip_reap:{z_distro_pub}")
        else:
            cmd = ["wsl.exe", "-d", z_distro]
            if z_user:
                cmd += ["-u", z_user]
            cmd += [
                "--exec",
                "bash",
                "-lc",
                "if [ -x \"$HOME/.zcode/server/bin/zcode\" ]; then \"$HOME/.zcode/server/bin/zcode\" stop --json; else exit 0; fi",
            ]
            try:
                r_stop = subprocess.run(cmd, capture_output=True, timeout=20)
                if r_stop.returncode == 0:
                    events.append(f"zcode_idle_reap_ok:{z_distro_pub}")
                else:
                    events.append(f"zcode_idle_reap_failed:{z_distro_pub}:rc={r_stop.returncode}")
            except subprocess.TimeoutExpired:
                events.append(f"zcode_idle_reap_failed:{z_distro_pub}:timeout")
            except OSError as exc:
                events.append(f"zcode_idle_reap_failed:{z_distro_pub}:oserror_{getattr(exc, 'winerror', exc.errno)}")

    # 3. Desired-state read-only drift audit
    plan = reconcile.evaluate_plan(spec)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    ran_at = datetime.datetime.now().isoformat(timespec="seconds")

    running_pub: list[str] | None
    if not wsl_query_ok:
        running_pub = None
    elif show_distro_names:
        running_pub = running
    else:
        running_pub = [f"<distro-{idx + 1}>" for idx in range(len(running))]

    summary: dict[str, Any] = {
        "schema": "harness-foundry-sentinel/v2.2",
        "mode": "active" if (write_state or allow_prewarm or allow_zcode_reap) else "dry_run_readonly",
        "ran_at": ran_at,
        "elapsed_ms": elapsed_ms,
        "local_antigravity_version": local_agy_ver or "not_detected",
        "wsl_running_query_ok": wsl_query_ok,
        "running_wsl_distro_count": len(running) if wsl_query_ok else None,
        "running_wsl_distros": running_pub,
        "state_written": False,
        "drift_count": plan["drift_count"],
        "drifts": plan["drifts"],
        "events": events,
    }

    if write_state:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        state["last_run_at"] = ran_at
        STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        summary["state_written"] = True
        STATUS_FILE.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return summary


def install_task(approve: bool, backup_dir: Path) -> int:
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.is_file():
        pyw = Path(sys.executable)
    script = EXTRA_DIR / "sentinel.py"
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    prev_xml = backup_dir / f"{TASK_NAME}.pre-existing.{ts}.xml"
    new_xml = backup_dir / f"{TASK_NAME}.installed.{ts}.xml"
    task_args = f'"{script}" --once --write-state --allow-prewarm --allow-zcode-reap'
    if not approve:
        print(
            f"DRY_RUN: would register Limited user ScheduledTask '{TASK_NAME}' -> "
            f"{hf_common.redact(str(pyw))} {hf_common.redact(task_args)}"
        )
        print(f"DRY_RUN: pre-existing task (if any) would be backed up to {hf_common.redact(str(prev_xml))}")
        return 0
    backup_dir.mkdir(parents=True, exist_ok=True)
    ps_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        f"$existing = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        f"if ($existing) {{ Export-ScheduledTask -TaskName '{TASK_NAME}' | Out-File -FilePath '{prev_xml}' -Encoding UTF8; Write-Output 'PREV_TASK_BACKED_UP=true' }} "
        "$userId = \"$env:USERDOMAIN\\$env:USERNAME\"; "
        f"$act = New-ScheduledTaskAction -Execute '{pyw}' -Argument '{task_args}'; "
        "$t1 = New-ScheduledTaskTrigger -AtLogOn -User $userId; "
        "$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1); "
        "$pr = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited; "
        "$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15); "
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $act -Trigger @($t1,$t2) -Principal $pr -Settings $set -Force | Out-Null; "
        f"Export-ScheduledTask -TaskName '{TASK_NAME}' | Out-File -FilePath '{new_xml}' -Encoding UTF8; "
        f"Write-Output 'TASK_INSTALLED={TASK_NAME}'"
    )
    r = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=30)
    if r.stdout.strip():
        print(hf_common.redact(r.stdout.strip()))
    if r.stderr.strip():
        print(hf_common.redact(r.stderr.strip()), file=sys.stderr)
    return r.returncode


def uninstall_task(approve: bool) -> int:
    if not approve:
        print(f"DRY_RUN: would unregister ScheduledTask '{TASK_NAME}'")
        return 0
    ps_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        f"$existing = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        f"if (-not $existing) {{ Write-Output 'TASK_NOT_FOUND={TASK_NAME}'; exit 0 }} "
        f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false; "
        f"Write-Output 'TASK_REMOVED={TASK_NAME}'"
    )
    r = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=30)
    if r.stdout.strip():
        print(hf_common.redact(r.stdout.strip()))
    if r.stderr.strip():
        print(hf_common.redact(r.stderr.strip()), file=sys.stderr)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.2 Portable Zero-Wakeup Sentinel (read-only by default)")
    ap.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    ap.add_argument("--once", action="store_true", help="Run one sentinel pass (read-only dry-run unless opt-in flags are set)")
    ap.add_argument("--write-state", action="store_true", help="Opt-in: persist sentinel-state.json & last-sentinel.json under LOCALAPPDATA")
    ap.add_argument("--allow-prewarm", action="store_true", help="Opt-in: run Antigravity WSL pre-warmer on version bump (running distros only)")
    ap.add_argument("--allow-cold-start", action="store_true", help="Opt-in with --allow-prewarm: allow starting a stopped WSL distro")
    ap.add_argument("--allow-first-run-prewarm", action="store_true", help="Opt-in with --allow-prewarm: allow prewarm when no prior baseline version exists")
    ap.add_argument("--allow-zcode-reap", action="store_true", help="Opt-in: reclaim idle ZCode WSL daemon RAM when ZCode.exe is confirmed stopped")
    ap.add_argument("--ssh-host", default="", help="Optional explicit ~/.ssh/config Host alias for Antigravity WSL target")
    ap.add_argument("--show-distro-names", action="store_true", help="Opt-in: show raw WSL distro names instead of redacted placeholders")
    ap.add_argument("--install-task", action="store_true")
    ap.add_argument("--uninstall-task", action="store_true")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--backup-dir", type=Path, default=None)
    args = ap.parse_args()

    if args.install_task:
        return install_task(args.approve, args.backup_dir or (STATE_DIR / "backups"))
    if args.uninstall_task:
        return uninstall_task(args.approve)

    summary = run_once(
        args.spec,
        write_state=args.write_state,
        allow_prewarm=args.allow_prewarm,
        allow_cold_start=args.allow_cold_start,
        allow_first_run_prewarm=args.allow_first_run_prewarm,
        allow_zcode_reap=args.allow_zcode_reap,
        show_distro_names=args.show_distro_names,
        ssh_host=args.ssh_host,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
