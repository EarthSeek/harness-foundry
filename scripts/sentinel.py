#!/usr/bin/env python3
"""Portable Zero-Wakeup Self-Healing Background Sentinel for EarthSeek/harness-foundry (v2.0).

Designed to run at logon / hourly under Limited user privileges (<1s steady-state no-op):
  1. Antigravity Version Drift Pre-Warm (ZERO WSL wakeup when version unchanged):
     Compares local Antigravity app.asar version against %LOCALAPPDATA%\\HarnessFoundry\\sentinel-state.json.
     ONLY when a version bump is detected does it invoke scripts/wsl_agy_prewarm.py (20-stream parallel),
     permanently eliminating post-update 15-minute SSH timeouts.
  2. Idle ZCode WSL Daemon RAM Reclaim (ZERO WSL wakeup):
     Checks `wsl.exe --list --running --quiet` (raw bytes UTF-16LE safe). ONLY if a ZCode WSL distro
     is already running AND no Windows `ZCode.exe` process exists does it invoke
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
import re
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


def decode_wsl_output(raw: bytes) -> str:
    """Decode wsl.exe stdout/stderr safely whether UTF-16LE or UTF-8."""
    if not raw:
        return ""
    if b"\x00" in raw:
        return raw.decode("utf-16le", errors="replace").lstrip("\ufeff")
    return raw.decode("utf-8", errors="replace").lstrip("\ufeff")


def list_running_wsl_distros() -> list[str]:
    """Zero-wakeup query of currently running WSL distros (UTF-16LE safe)."""
    try:
        r = subprocess.run(["wsl.exe", "--list", "--running", "--quiet"], capture_output=True, timeout=10)
    except Exception:
        return []
    text = decode_wsl_output(r.stdout)
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def detect_ssh_wsl_target() -> tuple[str, str]:
    """Auto-discover Antigravity WSL distro & user from ~/.ssh/config ProxyCommand (`wsl.exe -d <D> -u <U>`)."""
    ssh_cfg = Path.home() / ".ssh" / "config"
    if not ssh_cfg.is_file():
        return "", ""
    txt = ssh_cfg.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"ProxyCommand[^\r\n]*wsl\.exe[^\r\n]*-d\s+([^\s]+)[^\r\n]*-u\s+([^\s]+)", txt, re.I)
    if m:
        return m.group(1).strip(), m.group(2).strip()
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
        # Empty user lets wsl.exe use the distro's default user configured in /etc/wsl.conf
        u = "" if cfg_user == "auto" else cfg_user
        return (d if cfg_distro == "auto" else cfg_distro), u
    return "", ""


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
    running = list_running_wsl_distros()

    events: list[str] = []

    # 1. Antigravity version drift -> trigger parallel pre-warm ONLY when version changed
    local_agy_ver = reconcile.detect_local_agy_version()
    last_agy_ver = str(state.get("last_prewarmed_agy_version", ""))
    wa = spec["wsl_and_antigravity"]
    agy_distro, agy_user = resolve_wsl_target(
        wa.get("antigravity_wsl_distro", "auto"),
        wa.get("antigravity_wsl_user", "auto"),
        running,
        kind="antigravity",
    )
    if local_agy_ver and agy_distro and agy_user and local_agy_ver != last_agy_ver:
        if allow_prewarm:
            prewarm_script = REPO_ROOT / "scripts" / "wsl_agy_prewarm.py"
            r = subprocess.run(
                [sys.executable, "-X", "utf8", str(prewarm_script), "--distro", agy_distro, "--user", agy_user, "--mode", "all"],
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
    elif not agy_distro:
        events.append("antigravity_wsl_ssh_not_configured_skip")
    else:
        events.append(f"antigravity_version_synced:{local_agy_ver or 'none'}")

    # 2. Idle ZCode WSL daemon RAM reclaim (zero wakeup!)
    z_distro, z_user = resolve_wsl_target(
        wa.get("zcode_idle_reap_distro", "auto"),
        wa.get("zcode_idle_reap_user", "auto"),
        running,
        kind="zcode",
    )
    if allow_zcode_reap and z_distro and (z_distro in running):
        if not is_process_running("ZCode.exe"):
            cmd = ["wsl.exe", "-d", z_distro]
            if z_user:
                cmd += ["-u", z_user]
            cmd += ["--exec", "bash", "-lc", "if [ -x ~/.zcode/server/bin/zcode ]; then ~/.zcode/server/bin/zcode stop --json 2>/dev/null || true; fi"]
            r_stop = subprocess.run(cmd, capture_output=True, timeout=20)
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
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.is_file():
        pyw = Path(sys.executable)
    script = REPO_ROOT / "scripts" / "sentinel.py"
    xml_out = backup_dir / f"{TASK_NAME}.xml"
    ps_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        "$userId = \"$env:USERDOMAIN\\$env:USERNAME\"; "
        f"$act = New-ScheduledTaskAction -Execute '{pyw}' -Argument '\"{script}\" --once'; "
        "$t1 = New-ScheduledTaskTrigger -AtLogOn -User $userId; "
        "$t2 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1); "
        "$pr = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited; "
        "$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15); "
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
    if r.stdout.strip():
        print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Harness Foundry v2.0 Portable Zero-Wakeup Self-Healing Sentinel")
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
