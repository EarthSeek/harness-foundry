#!/usr/bin/env python3
"""Tier 0 Zero-API Standardized Environment Comparative Benchmark Runner.

Stdlib-only Python 3.10+. Generates a deterministic synthetic corpus on Windows
NTFS and (optionally) inside a WSL2 Linux ext4 distro, measures file discovery
(fd), full-text search (rg), shell spawn, WSL2 PATH hygiene, and bwrap sandbox
overhead, and writes a strictly PII-free JSON report conforming to
schemas/tier0-benchmark.schema.json.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import platform
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

NEEDLE = "EARTHSEEK_BENCH_NEEDLE"
EXTS = (".py", ".ts", ".md", ".json")


def get_ram_gb() -> float:
    if os.name == "nt":
        class MemoryStatusEx(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        st = MemoryStatusEx()
        st.dwLength = ctypes.sizeof(MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return round(st.ullTotalPhys / (1024**3), 1)
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024**2), 1)
    except OSError:
        pass
    return 0.0


def get_win_build() -> str:
    if os.name != "nt":
        return platform.release()
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        ) as key:
            build = winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
            ubr = winreg.QueryValueEx(key, "UBR")[0]
            return f"{build}.{ubr}"
    except OSError:
        return platform.version()


def detect_pwsh() -> tuple[str | None, str, str]:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        return None, "not_installed", "none"
    low = pwsh.lower()
    if "windowsapps" in low:
        pkg_form = "msix"
    elif "program files\\powershell" in low:
        pkg_form = "msi"
    else:
        pkg_form = "zip-or-custom"
    try:
        out = subprocess.run(
            [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"],
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout.strip()
        ver = out.splitlines()[-1].strip() if out else "unknown"
    except Exception:
        ver = "unknown"
    return pwsh, ver, pkg_form


def detect_git_bash() -> str | None:
    for cand in [
        r"D:\Git\bin\bash.exe",
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
    ]:
        if Path(cand).is_file():
            return cand
    git = shutil.which("git")
    if git:
        p = Path(git).resolve().parent.parent / "bin" / "bash.exe"
        if p.is_file():
            return str(p)
    return None


def summarize(samples_ms: list[float]) -> dict[str, Any]:
    s = sorted(samples_ms)
    n = len(s)
    p95_idx = min(n - 1, max(0, int(round(0.95 * (n - 1)))))
    return {
        "median": round(statistics.median(s), 2),
        "min": round(s[0], 2),
        "p95": round(s[p95_idx], 2),
        "max": round(s[-1], 2),
        "runs": n,
    }


def time_cmd(cmd: list[str], runs: int, warmup: int = 1, cwd: Path | None = None, check: bool = True) -> list[float]:
    for _ in range(warmup):
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if check and r.returncode != 0:
            raise RuntimeError(f"Command failed during warmup: {cmd[0]} rc={r.returncode}")
    samples: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if check and r.returncode != 0:
            raise RuntimeError(f"Command failed: {cmd[0]} rc={r.returncode}")
        samples.append(elapsed_ms)
    return samples


def create_synthetic_corpus(root: Path, file_count: int, dir_count: int, seed: int) -> int:
    rng = random.Random(seed)
    total_bytes = 0
    dirs = [root / f"pkg_{i:02d}" for i in range(dir_count)]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    words = [
        "workspace", "sandbox", "pipeline", "telemetry", "cache", "module",
        "dispatch", "handler", "protocol", "latency", "benchmark", "verify",
    ]
    for idx in range(file_count):
        d = dirs[idx % dir_count]
        ext = EXTS[idx % len(EXTS)]
        p = d / f"file_{idx:04d}{ext}"
        lines = [f"// deterministic synthetic benchmark fixture #{idx} seed={seed}"]
        for ln in range(18):
            chunk = " ".join(rng.choices(words, k=8))
            lines.append(f"item_{idx}_{ln}: {chunk}")
        if idx % 6 == 0:
            lines.append(f"marker = '{NEEDLE}_{idx}'")
        payload = ("\n".join(lines) + "\n").encode("utf-8")
        p.write_bytes(payload)
        total_bytes += len(payload)
    return total_bytes


def safe_cleanup_dir(root: Path) -> None:
    if not root.exists():
        return
    for p in sorted(root.rglob("*"), reverse=True):
        if p.is_file() or p.is_symlink():
            p.unlink(missing_ok=True)
        elif p.is_dir():
            p.rmdir()
    root.rmdir()


def run_wsl_tier0(distro: str, user: str, file_count: int, dir_count: int, seed: int, fs_runs: int, shell_runs: int) -> dict[str, Any]:
    remote_py = f"""
import json, os, random, shutil, statistics, subprocess, sys, tempfile, time
from pathlib import Path

NEEDLE = {NEEDLE!r}
EXTS = {EXTS!r}
file_count = {file_count}
dir_count = {dir_count}
seed = {seed}
fs_runs = {fs_runs}
shell_runs = {shell_runs}

def summarize(vals):
    s = sorted(vals)
    n = len(s)
    p95 = s[min(n - 1, max(0, int(round(0.95 * (n - 1)))))]
    return {{"median": round(statistics.median(s), 2), "min": round(s[0], 2), "p95": round(p95, 2), "max": round(s[-1], 2), "runs": n}}

def time_cmd(cmd, runs, warmup=1, cwd=None, check=True):
    for _ in range(warmup):
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if check and r.returncode != 0:
            raise RuntimeError(f"warmup fail {{cmd}} rc={{r.returncode}}")
    out = []
    for _ in range(runs):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if check and r.returncode != 0:
            raise RuntimeError(f"cmd fail {{cmd}} rc={{r.returncode}}")
        out.append(dt_ms)
    return out

tmp = Path(tempfile.mkdtemp(prefix="wao-tier0-corpus-"))
res = {{"kernel": os.uname().release, "metrics": []}}
try:
    rng = random.Random(seed)
    dirs = [tmp / f"pkg_{{i:02d}}" for i in range(dir_count)]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    words = ["workspace","sandbox","pipeline","telemetry","cache","module","dispatch","handler","protocol","latency","benchmark","verify"]
    total_bytes = 0
    for idx in range(file_count):
        d = dirs[idx % dir_count]
        p = d / f"file_{{idx:04d}}{{EXTS[idx % len(EXTS)]}}"
        lines = [f"// deterministic synthetic benchmark fixture #{{idx}} seed={{seed}}"]
        for ln in range(18):
            lines.append(f"item_{{idx}}_{{ln}}: " + " ".join(rng.choices(words, k=8)))
        if idx % 6 == 0:
            lines.append(f"marker = '{{NEEDLE}}_{{idx}}'")
        payload = ("\\n".join(lines) + "\\n").encode("utf-8")
        p.write_bytes(payload)
        total_bytes += len(payload)
    res["total_bytes"] = total_bytes

    fd_bin = shutil.which("fd") or shutil.which("fdfind")
    if fd_bin:
        s = summarize(time_cmd([fd_bin, "--type", "f", ".", str(tmp)], fs_runs))
        res["metrics"].append({{"suite": "fs_search", "metric_id": "fd_wsl_ext4", "label": f"fd file discovery ({{file_count}} files)", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}} ext4", "unit": "ms", **s, "status": "pass", "notes": "Deterministic synthetic corpus on Linux ext4"}})

    rg_bin = shutil.which("rg")
    if rg_bin:
        s = summarize(time_cmd([rg_bin, "--no-config", "-li", NEEDLE, str(tmp)], fs_runs))
        res["metrics"].append({{"suite": "fs_search", "metric_id": "rg_wsl_ext4", "label": f"rg full-text search ({{file_count}} files)", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}} ext4", "unit": "ms", **s, "status": "pass", "notes": "Deterministic synthetic corpus on Linux ext4"}})

    s_bash = summarize(time_cmd(["/bin/bash", "-c", "echo OK"], shell_runs))
    res["metrics"].append({{"suite": "shell_spawn", "metric_id": "bash_wsl_non_login", "label": "Linux /bin/bash -c spawn", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}}", "unit": "ms", **s_bash, "status": "pass", "notes": "Non-interactive POSIX shell spawn"}})

    bwrap_bin = shutil.which("bwrap")
    if bwrap_bin:
        try:
            s_bw = summarize(time_cmd([bwrap_bin, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--", "/bin/bash", "-c", "echo OK"], shell_runs))
            res["metrics"].append({{"suite": "sandbox", "metric_id": "bwrap_wsl_bash", "label": "bubblewrap (bwrap) sandbox + bash", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}}", "unit": "ms", **s_bw, "status": "pass", "notes": "Unprivileged Linux namespace sandbox overhead"}})
        except Exception as exc:
            res["metrics"].append({{"suite": "sandbox", "metric_id": "bwrap_wsl_bash", "label": "bubblewrap (bwrap) sandbox + bash", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}}", "unit": "ms", "median": 0.0, "min": None, "p95": None, "max": None, "runs": 1, "status": "fail", "notes": str(exc)[:120]}})

    mnt_cnt = sum(1 for p in os.environ.get("PATH", "").split(":") if p.startswith("/mnt/"))
    s_miss = summarize(time_cmd(["/bin/bash", "-c", "__wao_nonexistent_cmd__ 2>/dev/null || true"], shell_runs, check=False))
    res["metrics"].append({{"suite": "path_hygiene", "metric_id": "wsl_missing_cmd_lookup", "label": f"WSL2 missing-command lookup ({{mnt_cnt}} /mnt/ PATH entries)", "env": f"WSL2 {{os.environ.get('WSL_DISTRO_NAME', 'Linux')}}", "unit": "ms", **s_miss, "status": "pass", "notes": f"PATH_MNT_WIN_ENTRIES={{mnt_cnt}}"}})
    res["mnt_path_entries"] = mnt_cnt
finally:
    for p in sorted(tmp.rglob("*"), reverse=True):
        if p.is_file() or p.is_symlink():
            p.unlink(missing_ok=True)
        elif p.is_dir():
            p.rmdir()
    if tmp.exists():
        tmp.rmdir()

print("WAO_WSL_RESULT=" + json.dumps(res))
"""
    proc = subprocess.run(
        ["wsl.exe", "-d", distro, "-u", user, "--exec", "python3", "-"],
        input=remote_py.replace("\r\n", "\n").encode("utf-8"),
        capture_output=True,
        timeout=180,
        check=True,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    for line in out.splitlines():
        if line.startswith("WAO_WSL_RESULT="):
            return json.loads(line.split("=", 1)[1])
    raise RuntimeError("Missing WAO_WSL_RESULT marker from WSL2 runner")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run standardized zero-API Tier 0 comparative environment benchmark.")
    parser.add_argument("--files", type=int, default=4000, help="Deterministic synthetic corpus file count (default: 4000)")
    parser.add_argument("--dirs", type=int, default=40, help="Synthetic corpus directory count (default: 40)")
    parser.add_argument("--seed", type=int, default=20261208, help="Deterministic RNG seed (default: 20261208)")
    parser.add_argument("--fs-runs", type=int, default=5, help="Timed runs for fd/rg (default: 5)")
    parser.add_argument("--shell-runs", type=int, default=10, help="Timed runs for shell/sandbox (default: 10)")
    parser.add_argument("--wsl-distro", type=str, default=None, help="Optional WSL2 distro name (e.g. Ubuntu)")
    parser.add_argument("--wsl-user", type=str, default="dev", help="WSL2 username (default: dev)")
    parser.add_argument("--out", type=str, default=None, help="Output JSON path (default under data/benchmarks/tier0/)")
    args = parser.parse_args()

    os_build = get_win_build()
    cpu_logical = os.cpu_count() or 1
    ram_gb = get_ram_gb()
    pwsh_bin, pwsh_ver, pwsh_form = detect_pwsh()
    git_bash = detect_git_bash()

    # Anonymized deterministic machine identifier (zero PII)
    fp_raw = f"{platform.system()}|{os_build}|{cpu_logical}|{round(ram_gb)}"
    machine_id = f"win11-{os_build.replace('.', '-')}-{hashlib.sha256(fp_raw.encode()).hexdigest()[:6]}"
    today = dt.date.today().isoformat()

    metrics: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    wsl_kernel = "not_tested"
    wsl_ver = "not_tested"

    # 1. Windows NTFS deterministic synthetic corpus
    win_tmp = Path(tempfile.mkdtemp(prefix="wao-tier0-win-"))
    try:
        total_bytes = create_synthetic_corpus(win_tmp, args.files, args.dirs, args.seed)
        fd_bin = shutil.which("fd")
        if fd_bin:
            s = summarize(time_cmd([fd_bin, "--type", "f", ".", str(win_tmp)], args.fs_runs))
            metrics.append({
                "suite": "fs_search",
                "metric_id": "fd_win_ntfs",
                "label": f"fd file discovery ({args.files} files)",
                "env": "Windows Native NTFS",
                "unit": "ms",
                **s,
                "status": "pass",
                "notes": "Deterministic synthetic corpus on Windows NTFS",
            })

        rg_bin = shutil.which("rg")
        if rg_bin:
            s = summarize(time_cmd([rg_bin, "--no-config", "-li", NEEDLE, str(win_tmp)], args.fs_runs))
            metrics.append({
                "suite": "fs_search",
                "metric_id": "rg_win_ntfs",
                "label": f"rg full-text search ({args.files} files)",
                "env": "Windows Native NTFS",
                "unit": "ms",
                **s,
                "status": "pass",
                "notes": "Deterministic synthetic corpus on Windows NTFS",
            })
    finally:
        safe_cleanup_dir(win_tmp)

    # 2. Windows shells
    if pwsh_bin:
        s = summarize(time_cmd([pwsh_bin, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "Write-Output OK"], args.shell_runs))
        metrics.append({
            "suite": "shell_spawn",
            "metric_id": "pwsh_win_spawn",
            "label": f"PowerShell {pwsh_ver} ({pwsh_form.upper()}) spawn",
            "env": f"Windows pwsh {pwsh_ver} ({pwsh_form})",
            "unit": "ms",
            **s,
            "status": "pass",
            "notes": "-NoLogo -NoProfile -NonInteractive cold process spawn",
        })

    ps51 = shutil.which("powershell.exe")
    if ps51:
        s = summarize(time_cmd([ps51, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "Write-Output OK"], args.shell_runs))
        metrics.append({
            "suite": "shell_spawn",
            "metric_id": "ps51_win_spawn",
            "label": "Windows PowerShell 5.1 spawn",
            "env": "Windows PowerShell 5.1",
            "unit": "ms",
            **s,
            "status": "pass",
            "notes": "Built-in Windows PowerShell 5.1 baseline",
        })

    if git_bash:
        s = summarize(time_cmd([git_bash, "-c", "echo OK"], args.shell_runs))
        metrics.append({
            "suite": "shell_spawn",
            "metric_id": "git_bash_win_non_login",
            "label": "Windows Git Bash (-c) spawn",
            "env": "Windows Git Bash (MSYS2)",
            "unit": "ms",
            **s,
            "status": "pass",
            "notes": "Non-login MSYS2 bash spawn",
        })

    # 3. Optional WSL2 Linux ext4 comparison
    if args.wsl_distro and shutil.which("wsl.exe"):
        wsl_ver = "WSL2"
        wsl_res = run_wsl_tier0(
            args.wsl_distro,
            args.wsl_user,
            args.files,
            args.dirs,
            args.seed,
            args.fs_runs,
            args.shell_runs,
        )
        wsl_kernel = wsl_res.get("kernel", "unknown")
        metrics.extend(wsl_res.get("metrics", []))

    # 4. Build standardized comparative pairs
    by_id = {m["metric_id"]: m for m in metrics}
    pair_specs = [
        ("cmp_fd_ext4_vs_ntfs", f"fd File Discovery ({args.files} files): Win NTFS vs WSL2 ext4", "filesystem", "fd_win_ntfs", "fd_wsl_ext4"),
        ("cmp_rg_ext4_vs_ntfs", f"rg Full-Text Search ({args.files} files): Win NTFS vs WSL2 ext4", "filesystem", "rg_win_ntfs", "rg_wsl_ext4"),
        ("cmp_shell_bash_vs_pwsh", "Shell Spawn: Windows pwsh vs WSL2 /bin/bash", "shell", "pwsh_win_spawn", "bash_wsl_non_login"),
        ("cmp_shell_bash_vs_gitbash", "Shell Spawn: Windows Git Bash vs WSL2 /bin/bash", "shell", "git_bash_win_non_login", "bash_wsl_non_login"),
    ]
    for cid, title, cat, base_k, opt_k in pair_specs:
        if base_k in by_id and opt_k in by_id and by_id[opt_k]["median"] > 0:
            bv = by_id[base_k]["median"]
            ov = by_id[opt_k]["median"]
            comparisons.append({
                "id": cid,
                "title": title,
                "category": cat,
                "baseline_label": by_id[base_k]["env"],
                "baseline_val": bv,
                "optimized_label": by_id[opt_k]["env"],
                "optimized_val": ov,
                "unit": by_id[base_k]["unit"],
                "speedup_ratio": round(bv / ov, 2),
                "notes": f"Same deterministic {args.files}-file synthetic corpus (seed={args.seed})",
            })

    report = {
        "schema_version": "1.0",
        "run_id": f"{today}_{machine_id}_std-corpus",
        "title": f"Standardized Synthetic Corpus ({args.files} files) — Win11 {os_build}",
        "recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_kind": "synthetic-standard",
        "evidence_grade": "C+",
        "machine_profile": {
            "machine_id": machine_id,
            "os_name": f"{platform.system()} {platform.release()}",
            "os_build": os_build,
            "cpu_logical": cpu_logical,
            "ram_gb": ram_gb,
            "wsl_version": wsl_ver,
            "wsl_kernel": wsl_kernel,
            "pwsh_version": pwsh_ver,
            "pwsh_pkg_form": pwsh_form,
        },
        "corpus": {
            "kind": "deterministic-synthetic",
            "file_count": args.files,
            "total_bytes": total_bytes,
            "deterministic_seed": args.seed,
            "description": f"{args.files} files across {args.dirs} dirs (.py/.ts/.md/.json), 1/6 match density",
        },
        "metrics": metrics,
        "comparisons": comparisons,
    }

    repo_root = Path(__file__).resolve().parent.parent
    out_path = Path(args.out) if args.out else repo_root / "data" / "benchmarks" / "tier0" / f"{today}_{machine_id}_std-corpus.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"TIER0_BENCH_WRITTEN={out_path.name} metrics={len(metrics)} comparisons={len(comparisons)}")
    for c in comparisons:
        print(f"  {c['id']}: {c['baseline_val']}{c['unit']} -> {c['optimized_val']}{c['unit']} ({c['speedup_ratio']}x)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
