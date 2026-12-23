#!/usr/bin/env python3
"""Standalone Windows 10/11 Home offline Hyper-V servicing probe & safe .bat generator.

Extracted from scripts/hf.py in Batch B1 (see docs/decisions/ADR-011-batch-b1-repository-pruning-and-extras-split.md).

Safety invariants:
  - Pure Python 3.10+ stdlib; strictly ZERO disk writes unless `--emit-dir` is explicitly passed.
  - Dynamically matches the host's exact/newest `Microsoft-Hyper-V-ClientEdition-Package*.mum`
    under `C:\\Windows\\servicing\\Packages` and verifies referenced sub-packages exist.
  - Emits strict CRLF `.bat` with ZERO parenthesized `if (...)` blocks and top-level
    `set "RC=%ERRORLEVEL%"` checks (accepting 0 and 3010), `/NoRestart`, and explicit
    preservation of `VirtualMachinePlatform` (WSL2), plus reversible DISM rollback commands.

Usage:
  python -B -X utf8 extras/hyperv-home/enable_hyperv_home.py --lang zh
  python -B -X utf8 extras/hyperv-home/enable_hyperv_home.py --emit-dir ./local-audit --lang zh
  python -B -X utf8 extras/hyperv-home/enable_hyperv_home.py --json
"""

from __future__ import annotations

import sys

# Must be set BEFORE importing stdlib or sibling modules so default runs write ZERO .pyc files
sys.dont_write_bytecode = True

import argparse
import json
import locale
import os
import platform
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import hf_common  # noqa: E402

try:
    import winreg
except ImportError:  # Non-Windows CI / unit-test import safety
    winreg = None  # type: ignore[assignment]

HOME_EDITIONS = frozenset({"core", "corecountryspecific", "coresinglelanguage", "coren"})

ROLLBACK_COMMANDS = [
    "dism.exe /Online /Disable-Feature /FeatureName:Microsoft-Hyper-V-All /NoRestart",
    "dism.exe /Online /Enable-Feature /FeatureName:VirtualMachinePlatform /NoRestart",
]


def _get_total_ram_gb() -> float | None:
    """Return total physical RAM in GB using pure stdlib (no subprocess spawn)."""
    if os.name == "nt":
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_uint32),
                    ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return round(st.ullTotalPhys / (1024**3), 1)
        except Exception:
            return None
    else:
        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"^MemTotal:\s+(\d+)\s+kB", meminfo, re.M)
            if m:
                return round(int(m.group(1)) / (1024**2), 1)
        except OSError:
            return None
    return None


def get_windows_edition_info() -> dict[str, Any]:
    """Read Windows EditionID, CurrentBuild, UBR, DisplayVersion passively from HKLM (zero admin)."""
    info: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()}",
        "edition_id": "",
        "display_version": "",
        "build": "",
        "ubr": "",
        "build_ubr": "",
        "is_windows_home": False,
        "total_ram_gb": None,
    }
    if os.name == "nt":
        if winreg is not None:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                    for reg_k, dst_k in (
                        ("EditionID", "edition_id"),
                        ("DisplayVersion", "display_version"),
                        ("CurrentBuild", "build"),
                        ("UBR", "ubr"),
                    ):
                        try:
                            v, _ = winreg.QueryValueEx(k, reg_k)
                            info[dst_k] = str(v)
                        except OSError:
                            pass
            except OSError:
                pass
        if info["build"] and info["ubr"]:
            info["build_ubr"] = f"{info['build']}.{info['ubr']}"
        info["is_windows_home"] = info["edition_id"].lower() in HOME_EDITIONS
    info["total_ram_gb"] = _get_total_ram_gb()
    return info


def _parse_mum_version(filename: str) -> tuple[int, ...]:
    """Extract numeric version tuple from a CBS .mum filename for accurate version ordering."""
    m = re.search(r"~([0-9]+(?:\.[0-9]+)+)\.mum$", filename, re.I)
    if not m:
        return (0,)
    return tuple(int(p) for p in m.group(1).split("."))


def _pick_best_mum(candidates: list[str], build_ubr: str) -> str:
    """Select exact build_ubr match if present, else highest numeric servicing version."""
    if not candidates:
        return ""
    if build_ubr:
        exact = [
            c
            for c in candidates
            if c.lower().endswith(f".{build_ubr.lower()}.mum")
            or f"~10.0.{build_ubr.lower()}.mum" in c.lower()
        ]
        if exact:
            return sorted(exact)[-1]
    return max(candidates, key=_parse_mum_version)


def find_hyperv_servicing_packages(
    servicing_dir: Path,
    *,
    build_ubr: str = "",
    preferred_lang: str = "",
) -> dict[str, Any]:
    """Dynamically locate the exact/newest Windows ClientEdition Hyper-V servicing packages.

    Avoids scanning or installing 40+ superseded old build .mum files and verifies all sub-packages
    referenced inside the selected ClientEdition XML manifest exist in `servicing_dir`.
    """
    res: dict[str, Any] = {
        "servicing_dir_exists": servicing_dir.is_dir(),
        "ready": False,
        "main_pkg": "",
        "lang_pkg": "",
        "wow_pkg": "",
        "wow_lang_pkg": "",
        "matched_lang": "",
        "verified_sub_pkgs": 0,
        "missing_sub_pkgs": [],
    }
    if not servicing_dir.is_dir():
        return res

    names = [p.name for p in servicing_dir.iterdir() if p.is_file() and p.name.lower().endswith(".mum")]
    main_cands = [
        n
        for n in names
        if re.match(r"^Microsoft-Hyper-V-ClientEdition-Package~[^~]+~amd64~~[0-9.]+\.mum$", n, re.I)
    ]
    wow_cands = [
        n
        for n in names
        if re.match(r"^Microsoft-Hyper-V-ClientEdition-WOW64-Package~[^~]+~amd64~~[0-9.]+\.mum$", n, re.I)
    ]

    main_pkg = _pick_best_mum(main_cands, build_ubr)
    wow_pkg = _pick_best_mum(wow_cands, build_ubr)
    res["main_pkg"] = main_pkg
    res["wow_pkg"] = wow_pkg
    if not main_pkg:
        return res

    lang_probes: list[str] = []
    if preferred_lang:
        lang_probes.append(preferred_lang)
    try:
        sys_loc = (locale.getlocale()[0] or "").replace("_", "-")
        if sys_loc:
            lang_probes.append(sys_loc)
    except Exception:
        pass
    for fallback_loc in ("zh-CN", "en-US"):
        if fallback_loc not in lang_probes:
            lang_probes.append(fallback_loc)

    for loc in lang_probes:
        loc_cands = [
            n
            for n in names
            if re.match(rf"^Microsoft-Hyper-V-ClientEdition-Package~[^~]+~amd64~{re.escape(loc)}~[0-9.]+\.mum$", n, re.I)
        ]
        if loc_cands:
            res["lang_pkg"] = _pick_best_mum(loc_cands, build_ubr)
            res["matched_lang"] = loc
            wow_loc_cands = [
                n
                for n in names
                if re.match(rf"^Microsoft-Hyper-V-ClientEdition-WOW64-Package~[^~]+~amd64~{re.escape(loc)}~[0-9.]+\.mum$", n, re.I)
            ]
            if wow_loc_cands:
                res["wow_lang_pkg"] = _pick_best_mum(wow_loc_cands, build_ubr)
            break

    name_set_lower = {n.lower() for n in names}
    verified = 0
    missing: list[str] = []
    try:
        root = ET.fromstring((servicing_dir / main_pkg).read_text(encoding="utf-8", errors="replace"))
        for elem in root.iter():
            if elem.tag.endswith("package") and elem.attrib.get("contained") == "false":
                for child in elem:
                    if child.tag.endswith("assemblyIdentity"):
                        sub_name = child.attrib.get("name", "")
                        sub_ver = child.attrib.get("version", "")
                        sub_arch = child.attrib.get("processorArchitecture", "amd64")
                        sub_pkt = child.attrib.get("publicKeyToken", "31bf3856ad364e35")
                        if sub_name and sub_ver:
                            expected_mum = f"{sub_name}~{sub_pkt}~{sub_arch}~~{sub_ver}.mum"
                            if expected_mum.lower() in name_set_lower:
                                verified += 1
                            else:
                                missing.append(expected_mum)
    except Exception:
        pass

    res["verified_sub_pkgs"] = verified
    res["missing_sub_pkgs"] = missing
    res["ready"] = bool(main_pkg) and not missing
    return res


def render_home_hyperv_enabler_bat(pkg_info: dict[str, Any], *, build_label: str = "") -> str:
    """Render a cmd.exe-safe, CRLF, zero-parenthesized-if-block one-time Windows Home Hyper-V .bat installer.

    Explicitly avoids the two classic cmd.exe parser traps:
      1. Zero parenthesized `if (...)` blocks (uses `goto :label` jumps so unescaped `)` can never break blocks)
      2. Every `dism.exe` exit code is captured at top-level (`set "RC=%ERRORLEVEL%"`) accepting 0 and 3010
    """
    main_pkg = pkg_info.get("main_pkg", "")
    lang_pkg = pkg_info.get("lang_pkg", "")
    wow_pkg = pkg_info.get("wow_pkg", "")
    wow_lang_pkg = pkg_info.get("wow_lang_pkg", "")
    header_build = f"Build {build_label}" if build_label else "Windows 10/11 Home"

    lines = [
        "@echo off",
        "setlocal EnableExtensions",
        "chcp 65001 >nul",
        "",
        "echo ============================================================================",
        f"echo  Harness Foundry - One-Time Full Hyper-V Installer ({header_build})",
        "echo  Uses ONLY built-in DISM + C:\\Windows\\servicing\\Packages - No 3rd-party tools",
        "echo ============================================================================",
        "echo.",
        "",
        ":: 1. Verify Administrator elevation",
        "net session >nul 2>&1",
        'if not "%ERRORLEVEL%"=="0" goto :need_admin',
        "",
        'set "PKG_DIR=%SystemRoot%\\servicing\\Packages"',
        f'set "PKG_MAIN=%PKG_DIR%\\{main_pkg}"',
    ]
    if lang_pkg:
        lines.append(f'set "PKG_LANG=%PKG_DIR%\\{lang_pkg}"')
    if wow_pkg:
        lines.append(f'set "PKG_WOW=%PKG_DIR%\\{wow_pkg}"')
    if wow_lang_pkg:
        lines.append(f'set "PKG_WOW_LANG=%PKG_DIR%\\{wow_lang_pkg}"')

    lines.extend([
        "",
        'if not exist "%PKG_MAIN%" goto :missing_main',
        "",
        ":: 2. Install verified ClientEdition servicing packages with /NoRestart",
        "echo [1/3] Installing Microsoft-Hyper-V-ClientEdition core package...",
        'dism.exe /Online /NoRestart /Add-Package /PackagePath:"%PKG_MAIN%"',
        'set "RC=%ERRORLEVEL%"',
        'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
    ])

    if lang_pkg:
        lines.extend([
            "",
            ":pkg_lang",
            'if not exist "%PKG_LANG%" goto :pkg_wow',
            "echo [1b/3] Installing localized Hyper-V Manager language resources...",
            'dism.exe /Online /NoRestart /Add-Package /PackagePath:"%PKG_LANG%"',
            'set "RC=%ERRORLEVEL%"',
            'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
        ])

    lines.append("")
    lines.append(":pkg_wow")
    if wow_pkg:
        lines.extend([
            'if not exist "%PKG_WOW%" goto :pkg_wow_lang',
            "echo [1c/3] Installing WOW64 Hyper-V compatibility package...",
            'dism.exe /Online /NoRestart /Add-Package /PackagePath:"%PKG_WOW%"',
            'set "RC=%ERRORLEVEL%"',
            'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
        ])

    lines.append("")
    lines.append(":pkg_wow_lang")
    if wow_lang_pkg:
        lines.extend([
            'if not exist "%PKG_WOW_LANG%" goto :enable_hv',
            "echo [1d/3] Installing WOW64 localized language resources...",
            'dism.exe /Online /NoRestart /Add-Package /PackagePath:"%PKG_WOW_LANG%"',
            'set "RC=%ERRORLEVEL%"',
            'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
        ])

    lines.extend([
        "",
        ":enable_hv",
        ":: 3. Enable full Hyper-V feature set while preserving VirtualMachinePlatform / WSL2",
        "echo.",
        "echo [2/3] Enabling Microsoft-Hyper-V-All...",
        "dism.exe /Online /Enable-Feature /FeatureName:Microsoft-Hyper-V-All /All /LimitAccess /NoRestart",
        'set "RC=%ERRORLEVEL%"',
        'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
        "",
        "echo.",
        "echo [3/3] Verifying VirtualMachinePlatform for WSL2 stays enabled...",
        "dism.exe /Online /Enable-Feature /FeatureName:VirtualMachinePlatform /NoRestart",
        'set "RC=%ERRORLEVEL%"',
        'if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail',
        "",
        "echo.",
        "echo ============================================================================",
        "echo  [SUCCESS] Full Hyper-V staged with RC=%RC%. No automatic reboot triggered.",
        "echo  Save your work and manually restart Windows to activate Hyper-V.",
        "echo  Rollback if ever needed - Admin CMD then restart:",
        f"echo    {ROLLBACK_COMMANDS[0]}",
        f"echo    {ROLLBACK_COMMANDS[1]}",
        "echo ============================================================================",
        "echo.",
        "pause",
        "exit /b 0",
        "",
        ":need_admin",
        "echo [ERROR] Administrator privileges are required.",
        'echo         Right-click this .bat file and choose "Run as administrator".',
        "echo.",
        "pause",
        "exit /b 1",
        "",
        ":missing_main",
        "echo [ERROR] Expected Hyper-V servicing package not found:",
        "echo         %PKG_MAIN%",
        "echo         Windows may have updated to a newer build. Re-run extras/hyperv-home/enable_hyperv_home.py.",
        "echo.",
        "pause",
        "exit /b 2",
        "",
        ":fail",
        "echo.",
        "echo [FAILED] DISM exited with error code %RC%. No reboot was triggered.",
        "echo          Inspect C:\\Windows\\Logs\\DISM\\dism.log for details.",
        "echo.",
        "pause",
        "exit /b %RC%",
    ])
    return "\r\n".join(lines) + "\r\n"


def recommend_vm_fixed_ram_mb(total_ram_gb: float | None) -> dict[str, int]:
    """Recommend fixed (non-dynamic) VM RAM sizes in MB based on host physical RAM."""
    if total_ram_gb is None or total_ram_gb <= 18.0:
        return {"linux_desktop_mb": 4096, "windows_test_mb": 4096, "windows_test_max_mb": 6144}
    if total_ram_gb <= 34.0:
        return {"linux_desktop_mb": 6144, "windows_test_mb": 8192, "windows_test_max_mb": 8192}
    return {"linux_desktop_mb": 8192, "windows_test_mb": 12288, "windows_test_max_mb": 16384}


def detect_hyperv_status(
    ed_info: dict[str, Any],
    *,
    servicing_dir: Path | None = None,
) -> dict[str, Any]:
    """Passively detect Hyper-V availability and Windows Home offline servicing packages."""
    ram_rec = recommend_vm_fixed_ram_mb(ed_info.get("total_ram_gb"))
    if os.name != "nt":
        return {
            "status": "windows_only",
            "fixed_ram_recommendation": ram_rec,
            "note_zh": "仅适用于 Windows 宿主机",
            "note_en": "Windows host only",
        }

    sys32 = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
    hv_present = (sys32 / "vmconnect.exe").is_file() or (sys32 / "virtmgmt.msc").is_file()
    if hv_present:
        return {
            "status": "ready",
            "fixed_ram_recommendation": ram_rec,
            "note_zh": f"完整 Hyper-V 已就绪：推荐关闭动态内存，Linux 固定 {ram_rec['linux_desktop_mb']} MB / Win11 固定 {ram_rec['windows_test_mb']}–{ram_rec['windows_test_max_mb']} MB + Checkpoint 快照验证",
            "note_en": f"Full Hyper-V ready: use fixed RAM (Linux {ram_rec['linux_desktop_mb']} MB / Win11 {ram_rec['windows_test_mb']}-{ram_rec['windows_test_max_mb']} MB) + Checkpoints",
        }

    if ed_info.get("is_windows_home"):
        s_dir = servicing_dir or (Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "servicing" / "Packages")
        pkg_info = find_hyperv_servicing_packages(s_dir, build_ubr=ed_info.get("build_ubr", ""))
        if pkg_info["ready"]:
            return {
                "status": "unlockable_home_dism",
                "fixed_ram_recommendation": ram_rec,
                "servicing_packages": pkg_info,
                "note_zh": f"Windows 家庭版可离线解锁完整 Hyper-V（已核验本机 Build {ed_info.get('build_ubr') or ed_info.get('build')} 伞包及 {pkg_info['verified_sub_pkgs']} 个子包齐全）：传 --emit-dir 生成零解析坑一次性 .bat",
                "note_en": f"Windows Home can unlock full Hyper-V offline (verified ClientEdition + {pkg_info['verified_sub_pkgs']} sub-packages for Build {ed_info.get('build_ubr') or ed_info.get('build')}): pass --emit-dir to emit safe one-time .bat",
            }
        return {
            "status": "servicing_packages_missing",
            "fixed_ram_recommendation": ram_rec,
            "servicing_packages": pkg_info,
            "note_zh": "未在 servicing\\Packages 找到完整 ClientEdition Hyper-V 包，不可离线解锁",
            "note_en": "ClientEdition Hyper-V packages incomplete in servicing\\Packages",
        }

    return {
        "status": "enableable_feature",
        "fixed_ram_recommendation": ram_rec,
        "note_zh": "专业版/企业版可直接用管理员命令启用 Microsoft-Hyper-V-All",
        "note_en": "Enable Microsoft-Hyper-V-All via elevated DISM on Pro/Enterprise",
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="enable_hyperv_home.py",
        description="Windows 10/11 Home offline Hyper-V servicing probe & cmd.exe-safe .bat generator (zero-write unless --emit-dir)",
    )
    ap.add_argument("--emit-dir", type=Path, default=None, help="Opt-in directory to write enable-hyper-v-home.bat")
    ap.add_argument("--servicing-dir", type=Path, default=None, help="Optional custom servicing\\Packages directory")
    ap.add_argument("--lang", choices=["zh", "en"], default="zh")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()

    zh = args.lang == "zh"
    ed_info = get_windows_edition_info()
    hv_info = detect_hyperv_status(ed_info, servicing_dir=args.servicing_dir)
    ram_rec = hv_info.get("fixed_ram_recommendation") or recommend_vm_fixed_ram_mb(ed_info.get("total_ram_gb"))

    emitted_bat = ""
    bat_content = ""
    if hv_info["status"] == "unlockable_home_dism":
        bat_content = render_home_hyperv_enabler_bat(
            hv_info["servicing_packages"],
            build_label=ed_info.get("build_ubr") or ed_info.get("build"),
        )
        if args.emit_dir is not None:
            emit_d = args.emit_dir.resolve()
            emit_d.mkdir(parents=True, exist_ok=True)
            bat_p = emit_d / "enable-hyper-v-home.bat"
            bat_p.write_bytes(bat_content.encode("utf-8"))
            emitted_bat = hf_common.redact(str(bat_p))

    payload: dict[str, Any] = {
        "schema": "harness-foundry-hyperv-home/v1.0",
        "environment": ed_info,
        "status": hv_info["status"],
        "fixed_ram_recommendation": ram_rec,
        "emitted_enabler_bat": emitted_bat,
        "rollback_commands": list(ROLLBACK_COMMANDS),
    }
    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    title = "Windows 家庭版 Hyper-V 离线解锁预检与生成器" if zh else "Windows Home Offline Hyper-V Probe & Enabler Generator"
    print(f"## {title}\n")
    print(f"- {'状态' if zh else 'Status'}: `{hv_info['status']}` — {hv_info['note_zh'] if zh else hv_info['note_en']}")
    if zh:
        print(
            f"- **固定内存建议（关闭动态内存）**：Linux 桌面 `{ram_rec['linux_desktop_mb']} MB` · "
            f"Windows 11 测试机 `{ram_rec['windows_test_mb']}–{ram_rec['windows_test_max_mb']} MB`"
        )
        print('- **一键直连窗口**：`C:\\Windows\\System32\\vmconnect.exe localhost "<虚拟机名>"`（将当前用户加入 `Hyper-V Administrators` 组可免每次弹 UAC）')
        print("- **增强会话 + 虚拟桌面秒切**：开启「增强会话模式」并将 Hyper-V 键盘设为「仅在物理计算机上」，即可用 `Ctrl+Win+左右键` 丝滑切换")
        print("- **可逆回滚命令（保护现有 WSL2）**：")
    else:
        print(
            f"- **Fixed RAM (Dynamic Memory OFF)**: Linux `{ram_rec['linux_desktop_mb']} MB` · "
            f"Windows 11 `{ram_rec['windows_test_mb']}-{ram_rec['windows_test_max_mb']} MB`"
        )
        print('- **1-Click VM Connect**: `C:\\Windows\\System32\\vmconnect.exe localhost "<VMName>"` (add user to `Hyper-V Administrators` for UAC-free connect)')
        print("- **Enhanced Session + Virtual Desktops**: Enable Enhanced Session Mode + set Hyper-V Keyboard to *Physical computer only* for `Ctrl+Win+Left/Right` switching")
        print("- **Reversible Rollback (preserves WSL2)**:")
    print("```cmd\n" + "\n".join(ROLLBACK_COMMANDS) + "\n```")
    if emitted_bat:
        print(
            f"- **{'已生成一次性家庭版 Hyper-V 安装脚本（CRLF、零 if(...) 陷阱、/NoRestart）' if zh else 'Emitted one-time Home Hyper-V installer (CRLF, zero if(...) traps, /NoRestart)'}**: `{emitted_bat}`"
        )
    elif bat_content:
        if zh:
            print("- 传 `--emit-dir <目录>`（例如 `--emit-dir ./local-audit` 或桌面路径）即可自动生成匹配本机 Build 的一次性 `enable-hyper-v-home.bat`。")
        else:
            print("- Pass `--emit-dir <DIR>` (e.g. `--emit-dir ./local-audit`) to write the build-matched one-time `enable-hyper-v-home.bat`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
