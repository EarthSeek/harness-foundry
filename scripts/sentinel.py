#!/usr/bin/env python3
"""Portable Zero-Wakeup Self-Healing Sentinel for EarthSeek/harness-foundry (v2.1).

Strictly READ-ONLY / ZERO-WRITE / ZERO-WAKEUP by default:
  Running `python -X utf8 scripts/sentinel.py --once` NEVER creates directories,
  NEVER writes state files, NEVER wakes stopped WSL distros, NEVER downloads binaries,
  and NEVER stops processes. It prints a sanitized JSON diagnostic plan to stdout.

Active actions require explicit opt-in flags:
  --write-state        Create %LOCALAPPDATA%\\HarnessFoundry and persist state/status JSON
  --allow-prewarm      Run scripts/wsl_agy_prewarm.py when local Antigravity version bumps
                       (strictly requires target distro already running unless --allow-cold-start)
  --allow-zcode-reap   Reclaim idle ZCode WSL daemon RAM (#1303) ONLY when WSL running-list
                       query succeeded, target distro is running, AND tasklist confirms ZCode.exe stopped

Usage:
  python -X utf8 scripts/sentinel.py --once
  python -X utf8 scripts/sentinel.py --once --write-state --allow-prewarm --allow-zcode-reap
  python -X utf8 scripts/sentinel.py --install-task --approve
  python -X utf8 scripts/sentinel.py --uninstall-task --approve
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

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


def detect_ssh_wsl_target() -> tuple[str, str]:
    """Auto-discover Antigravity WSL distro & user from active ~/.ssh/config ProxyCommand lines.

    Ignores blank lines, comment lines starting with `#`, and inline comments.
    """
    ssh_cfg = Path.home() / ".ssh" / "config"
    if not ssh_cfg.is_file():
        return "", ""
    try:
        txt = ssh_cfg.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "", ""

    current_host = ""
    for raw_line in txt.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        # Strip unquoted inline comments
        if " #" in line:
            line = line.split(" #", 1)[0].strip()
        m_host = re.match(r"^Host\s+(.+)$", line, re.I)
        if m_host:
            current_host = m_host.group(1).strip()
            continue
        if current_host == "*":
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
            return m_d.group(1).strip('"'), m_u.group(1).strip('"')
    return "", ""


def resolve_wsl_target(cfg_distro: str, cfg_user: str, running: list[str], *, kind: str) -> tuple[str, str]:
    if cfg_distro != "auto" and cfg_user != "auto":
        return cfg_distro, cfg_user
    if kind == "antigravity":
        d, u = detect_ssh_wsl_target()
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


def run_once(
    spec_path: Path,
    *,
    write_state: bool = False,
    allow_prewarm: bool = False,
    allow_cold_start: bool = False,
    allow_first_run_prewarm: bool = False,
    allow_zcode_reap: bool = False,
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

    # 1. Antigravity version drift check (strictly zero-wakeup unless explicitly allowed)
    local_agy_ver = reconcile.detect_local_agy_version()
    last_agy_ver = str(state.get("last_prewarmed_agy_version", ""))
    wa = spec.get("wsl_and_antigravity", {})
    agy_distro, agy_user = resolve_wsl_target(
        wa.get("antigravity_wsl_distro", "auto"),
        wa.get("antigravity_wsl_user", "auto"),
        running,
        kind="antigravity",
    )

    if not local_agy_ver:
        events.append("antigravity_not_detected_skip")
    elif not agy_distro or not agy_user:
        events.append("antigravity_wsl_ssh_not_configured_skip")
    elif local_agy_ver == last_agy_ver:
        events.append(f"antigravity_version_synced:{local_agy_ver}")
    elif not last_agy_ver and not allow_first_run_prewarm:
        events.append(f"antigravity_baseline_unrecorded:{local_agy_ver}")
        if write_state:
            state["last_prewarmed_agy_version"] = local_agy_ver
    else:
        if not allow_prewarm:
            events.append(f"antigravity_version_drift_plan:{last_agy_ver or 'none'}->{local_agy_ver}")
        elif not wsl_query_ok:
            events.append(f"antigravity_prewarm_skipped_wsl_unknown:{local_agy_ver}")
        elif (agy_distro not in running) and not allow_cold_start:
            events.append(f"antigravity_prewarm_skipped_distro_stopped:{agy_distro}")
        else:
            prewarm_script = REPO_ROOT / "scripts" / "wsl_agy_prewarm.py"
            try:
                r = subprocess.run(
                    [sys.executable, "-X", "utf8", str(prewarm_script), "--distro", agy_distro, "--user", agy_user, "--mode", "all"],
                    capture_output=True,
                    text=True,
                    timeout=600,
                )
                if r.returncode == 0:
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
    if not wsl_query_ok:
        events.append("zcode_reap_skipped_wsl_unknown")
    elif not z_distro or (z_distro not in running):
        events.append("zcode_distro_not_running_skip")
    elif not allow_zcode_reap:
        events.append(f"zcode_reap_plan_only:{z_distro}")
    else:
        proc_state = get_process_state("ZCode.exe")
        if proc_state == "unknown":
            events.append(f"zcode_process_query_unknown_skip:{z_distro}")
        elif proc_state == "running":
            events.append(f"zcode_active_skip_reap:{z_distro}")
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
                    events.append(f"zcode_idle_reap_ok:{z_distro}")
                else:
                    events.append(f"zcode_idle_reap_failed:{z_distro}:rc={r_stop.returncode}")
            except subprocess.TimeoutExpired:
                events.append(f"zcode_idle_reap_failed:{z_distro}:timeout")
            except OSError as exc:
                events.append(f"zcode_idle_reap_failed:{z_distro}:oserror_{getattr(exc, 'winerror', exc.errno)}")

    # 3. Desired-state read-only drift audit
    plan = reconcile.evaluate_plan(spec)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    ran_at = datetime.datetime.now().isoformat(timespec="seconds")

    summary: dict[str, Any] = {
        "schema": "harness-foundry-sentinel/v2.1",
        "mode": "active" if (write_state or allow_prewarm or allow_zcode_reap) else "dry_run_readonly",
        "ran_at": ran_at,
        "elapsed_ms": elapsed_ms,
        "local_antigravity_version": local_agy_ver or "not_detected",
        "wsl_running_query_ok": wsl_query_ok,
        "running_wsl_distros": running if wsl_query_ok else None,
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
    script = REPO_ROOT / "scripts" / "sentinel.py"
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    prev_xml = backup_dir / f"{TASK_NAME}.pre-existing.{ts}.xml"
    new_xml = backup_dir / f"{TASK_NAME}.installed.{ts}.xml"
    task_args = f'"{script}" --once --write-state --allow-prewarm --allow-zcode-reap'
    if not approve:
        print(f"DRY_RUN: would register Limited user ScheduledTask '{TASK_NAME}' -> {pyw} {task_args}")
        print(f"DRY_RUN: pre-existing task (if any) would be backed up to {reconcile.redact(str(prev_xml))}")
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
        print(reconcile.redact(r.stdout.strip()))
    if r.stderr.strip():
        print(reconcile.redact(r.stderr.strip()), file=sys.stderr)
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
        print(reconcile.redact(r.stdout.strip()))
    if r.stderr.strip():
        print(reconcile.redact(r.stderr.strip()), file=sys.stderr)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.1 Portable Zero-Wakeup Sentinel (read-only by default)")
    ap.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    ap.add_argument("--once", action="store_true", help="Run one sentinel pass (read-only dry-run unless opt-in flags are set)")
    ap.add_argument("--write-state", action="store_true", help="Opt-in: persist sentinel-state.json & last-sentinel.json under LOCALAPPDATA")
    ap.add_argument("--allow-prewarm", action="store_true", help="Opt-in: run Antigravity WSL pre-warmer on version bump (running distros only)")
    ap.add_argument("--allow-cold-start", action="store_true", help="Opt-in with --allow-prewarm: allow starting a stopped WSL distro")
    ap.add_argument("--allow-first-run-prewarm", action="store_true", help="Opt-in with --allow-prewarm: allow prewarm when no prior baseline version exists")
    ap.add_argument("--allow-zcode-reap", action="store_true", help="Opt-in: reclaim idle ZCode WSL daemon RAM when ZCode.exe is confirmed stopped")
    ap.add_argument("--install-task", action="store_true")
    ap.add_argument("--uninstall-task", action="store_true")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--backup-dir", type=Path, default=STATE_DIR / "backups")
    args = ap.parse_args()

    if args.install_task:
        return install_task(args.approve, args.backup_dir)
    if args.uninstall_task:
        return uninstall_task(args.approve)

    summary = run_once(
        args.spec,
        write_state=args.write_state,
        allow_prewarm=args.allow_prewarm,
        allow_cold_start=args.allow_cold_start,
        allow_first_run_prewarm=args.allow_first_run_prewarm,
        allow_zcode_reap=args.allow_zcode_reap,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
