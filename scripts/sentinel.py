#!/usr/bin/env python3
"""Zero-Wakeup Self-Healing Background Sentinel for EarthSeek/harness-foundry (v2.0).

Designed to run at logon / hourly under Limited user privileges (<300ms steady-state no-op):
  1. Antigravity Version Drift Pre-Warm (ZERO WSL wakeup when version unchanged):
     Compares local Antigravity app.asar version against %LOCALAPPDATA%\\HarnessFoundry\\sentinel-state.json.
     ONLY when a version bump is detected does it invoke scripts/wsl_agy_prewarm.py (20-stream parallel),
     permanently eliminating post-update 15-minute SSH timeouts.
  2. Idle ZCode WSL Daemon RAM Reclaim (ZERO WSL wakeup):
     Checks `wsl.exe --list --running --quiet` (raw bytes UTF-16LE safe). ONLY if the configured
     ZCode distro is already running AND no Windows `ZCode.exe` process exists does it invoke
     `~/.zcode/server/bin/zcode stop --json` to reclaim ~1.5-1.8 GB idle daemon RAM (#1303).
  3. Desired-State Drift Snapshot:
     Runs scripts/reconcile.py --mode plan (read-only) and saves sanitized status to
     %LOCALAPPDATA%\\HarnessFoundry\\last-sentinel.json. Never touches Claude or leaks secrets.

Usage:
  python -X utf8 scripts/sentinel.py --once
  python -X utf8 scripts/sentinel.py --install-task --approve
  python -X utf8 scripts/sentinel.py --uninstall-task --approve
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import reconcile  # noqa: E402

STATE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "HarnessFoundry"
STATE_FILE = STATE_DIR / "sentinel-state.json"
STATUS_FILE = STATE_DIR / "last-sentinel.json"
TASK_NAME = "HarnessFoundry-Sentinel"


def list_running_wsl_distros() -> list[str]:
    """Zero-wakeup query of currently running WSL distros (UTF-16LE safe)."""
    try:
        r = subprocess.run(["wsl.exe", "--list", "--running", "--quiet"], capture_output=True, timeout=10)
    except Exception:
        return []
    raw = r.stdout
    text = raw.decode("utf-16le", errors="replace") if b"\x00" in raw else raw.decode("utf-8", errors="replace")
    return [ln.strip().lstrip("\ufeff") for ln in text.splitlines() if ln.strip()]


def is_process_running(image_name: str) -> bool:
    try:
        r = subprocess.run(
            ["tasklist.exe", "/FI", f"IMAGENAME eq {image_name}", "/NH", "/FO", "CSV"],
            capture_output=True,
            timeout=10,
        )
        out = r.stdout.decode("mbcs", errors="replace")
        return image_name.lower() in out.lower()
    except Exception:
        return True  # fail-safe: assume running so we never reap an active app


def run_once(spec_path: Path, *, allow_prewarm: bool = True, allow_zcode_reap: bool = True) -> dict:
    t0 = time.perf_counter()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.is_file() else {}

    events: list[str] = []

    # 1. Antigravity version drift -> trigger parallel pre-warm ONLY when version changed
    local_agy_ver = reconcile.detect_local_agy_version()
    last_agy_ver = str(state.get("last_prewarmed_agy_version", ""))
    if local_agy_ver and local_agy_ver != last_agy_ver:
        if allow_prewarm:
            distro = spec["wsl_and_antigravity"]["antigravity_wsl_distro"]
            user = spec["wsl_and_antigravity"]["antigravity_wsl_user"]
            prewarm_script = REPO_ROOT / "scripts" / "wsl_agy_prewarm.py"
            r = subprocess.run(
                [sys.executable, "-X", "utf8", str(prewarm_script), "--distro", distro, "--user", user, "--mode", "all"],
                capture_output=True,
                text=True,
            )
            if r.returncode == 0:
                state["last_prewarmed_agy_version"] = local_agy_ver
                events.append(f"prewarmed_antigravity:{local_agy_ver}")
            else:
                events.append(f"prewarm_failed:{local_agy_ver}:rc={r.returncode}")
        else:
            events.append(f"antigravity_version_drift_detected:{last_agy_ver or 'none'}->{local_agy_ver}")
    else:
        events.append(f"antigravity_version_synced:{local_agy_ver or 'none'}")

    # 2. Idle ZCode WSL daemon RAM reclaim (zero wakeup!)
    z_distro = spec["wsl_and_antigravity"].get("zcode_idle_reap_distro", "")
    z_user = spec["wsl_and_antigravity"].get("zcode_idle_reap_user", "")
    running = list_running_wsl_distros()
    if allow_zcode_reap and z_distro and z_user and (z_distro in running):
        if not is_process_running("ZCode.exe"):
            r_stop = subprocess.run(
                ["wsl.exe", "-d", z_distro, "-u", z_user, "--exec", "bash", "-lc",
                 "if [ -x ~/.zcode/server/bin/zcode ]; then ~/.zcode/server/bin/zcode stop --json 2>/dev/null || true; fi"],
                capture_output=True,
                timeout=20,
            )
            events.append(f"zcode_idle_reap:{z_distro}:rc={r_stop.returncode}")
        else:
            events.append(f"zcode_active_skip_reap:{z_distro}")
    else:
        events.append("zcode_distro_not_running_skip")

    # 3. Desired-state read-only drift audit
    plan = reconcile.evaluate_plan(spec)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    state["last_run_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary = {
        "schema": "harness-foundry-sentinel/v2",
        "ran_at": state["last_run_at"],
        "elapsed_ms": elapsed_ms,
        "local_antigravity_version": local_agy_ver,
        "running_wsl_distros": running,
        "drift_count": plan["drift_count"],
        "drifts": plan["drifts"],
        "events": events,
    }
    STATUS_FILE.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def install_task(approve: bool, backup_dir: Path) -> int:
    pyw = Path(r"D:\Python314\current\pythonw.exe")
    if not pyw.is_file():
        pyw = Path(sys.executable).with_name("pythonw.exe")
        if not pyw.is_file():
            pyw = Path(sys.executable)
    script = REPO_ROOT / "scripts" / "sentinel.py"
    xml_out = backup_dir / f"{TASK_NAME}.xml"
    ps_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        f"$userId = \"$env:USERDOMAIN\\$env:USERNAME\"; "
        f"$act = New-ScheduledTaskAction -Execute '{pyw}' -Argument '\"{script}\" --once'; "
        f"$t1 = New-ScheduledTaskTrigger -AtLogOn -User $userId; "
        f"$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1); "
        f"$pr = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited; "
        f"$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15); "
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $act -Trigger @($t1,$t2) -Principal $pr -Settings $set -Force | Out-Null; "
        f"Export-ScheduledTask -TaskName '{TASK_NAME}' | Out-File -FilePath '{xml_out}' -Encoding UTF8; "
        f"Write-Output 'TASK_INSTALLED={TASK_NAME}'"
    )
    if not approve:
        print(f"DRY_RUN: would register Limited user ScheduledTask '{TASK_NAME}' -> {pyw} \"{script}\" --once")
        return 0
    backup_dir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
    if r.stdout.strip():
        print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


def uninstall_task(approve: bool) -> int:
    if not approve:
        print(f"DRY_RUN: would unregister ScheduledTask '{TASK_NAME}'")
        return 0
    r = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-Command",
         f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false -ErrorAction SilentlyContinue; Write-Output 'TASK_REMOVED={TASK_NAME}'"],
        capture_output=True,
        text=True,
    )
    print(r.stdout.strip(), r.stderr.strip())
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.0 Zero-Wakeup Self-Healing Sentinel")
    ap.add_argument("--spec", type=Path, default=reconcile.DEFAULT_SPEC)
    ap.add_argument("--once", action="store_true", help="Run one sentinel pass")
    ap.add_argument("--no-prewarm", action="store_true", help="Detect Antigravity drift without running prewarm")
    ap.add_argument("--no-zcode-reap", action="store_true", help="Skip idle ZCode WSL daemon reclaim")
    ap.add_argument("--install-task", action="store_true")
    ap.add_argument("--uninstall-task", action="store_true")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--backup-dir", type=Path, default=STATE_DIR / "backups")
    args = ap.parse_args()

    if args.install_task:
        return install_task(args.approve, args.backup_dir)
    if args.uninstall_task:
        return uninstall_task(args.approve)

    summary = run_once(args.spec, allow_prewarm=not args.no_prewarm, allow_zcode_reap=not args.no_zcode_reap)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
