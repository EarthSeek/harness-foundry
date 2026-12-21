#!/usr/bin/env python3
"""Reproducible controlled paired A/B Token + Latency + Tool-Call benchmark using Codex CLI.

Security & Integrity Design (v2.2):
  - Runs each arm on an isolated temporary git fixture with zero host config mutations.
  - Pins `base_commit_oid` + complete `{rel_path: sha256}` fixture manifest at creation time,
    detecting agent `git commit` history edits, renames, untracked additions, deletions, or
    any edit outside the single allowed production source file.
  - NEVER executes agent-writable tests, conftest.py, or pyproject.toml. Copies ONLY the
    single allowed target source file into a fresh read-only golden directory (`ro_dir`) with
    a separate disposable scratch `TEMP` dir (`rw_dir`).
  - Runs `python -I -B -X utf8 -m unittest discover -s tests -t . -q` inside an OS-level
    network-free, credential-free sandbox:
      * Windows: 0-capability Win32 AppContainer + JobObject (kernel-blocks %USERPROFILE%,
        read-only golden dir writes, and all sockets/WSAEACCES).
      * Linux: `bwrap --unshare-net --unshare-pid --ro-bind ...`
    Fails CLOSED (`eval_sandbox="unavailable_fail_closed"`) unless `--allow-unsandboxed-eval`
    is explicitly opted in (and stamped in the output JSON).
  - Exits non-zero if any trial is invalid (`trial_valid=false`).

Usage:
  python -X utf8 bench/run_codex_ab_bench.py --model gpt-6-luna --reasoning high --out ./local-audit/codex-ab.json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
import secrets
import shutil
import stat
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONCISE_AGENTS_MD = """# Execution Rules

1. Verify against actual source code and command output; ignore stale docs.
2. Prefer `rg` and `fd` over `Get-ChildItem -Recurse` or `Select-String`.
3. Use UTF-8 explicitly when reading/writing non-ASCII files.
4. Run only the minimal targeted test file (`python -X utf8 -m unittest tests/<target>.py`) unless full regression is required.
5. Keep edits minimal and report exact verification results.
"""

RIPGREPRC_TEXT = """--max-columns=240
--max-columns-preview
--smart-case
--glob=!.git/*
--glob=!web/dist/*
--glob=!vendor/*
"""

GOLDEN_TESTS: dict[str, tuple[str, str]] = {
    "ab01": (
        "src/app/profile_loader.py",
        '''import json
import os
import tempfile
import unittest
from pathlib import Path
from src.app.profile_loader import load_user_profile


class TestProfileLoader(unittest.TestCase):
    def test_load_utf8_nested(self):
        cfg = Path(tempfile.gettempdir()) / f"hf_ab01_profile_{os.getpid()}.json"
        try:
            cfg.write_text(
                json.dumps(
                    {
                        "defaults": {"display_name": "Default", "ui": {"theme": "dark", "font_size": 14}},
                        "locale_overrides": {
                            "zh-CN": {"display_name": "团队: 架构组", "ui": {"theme": "light"}}
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            prof = load_user_profile(cfg, "zh-CN")
            self.assertEqual(prof["display_name"], "团队: 架构组")
            self.assertEqual(prof["ui"], {"theme": "light", "font_size": 14})
        finally:
            try:
                cfg.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
''',
    ),
    "ab02": (
        "src/app/rate_limiter.py",
        '''import unittest
from src.app.rate_limiter import compute_window_quota


class TestRateLimiter(unittest.TestCase):
    def test_sliding_window(self):
        res = compute_window_quota(100, 100, 30, 0.75, 20)
        self.assertEqual(
            res,
            {"effective_limit": 120, "weighted_used_int": 55, "remaining": 65, "allowed": True},
        )


if __name__ == "__main__":
    unittest.main()
''',
    ),
}


def find_codex_exe() -> Path:
    found = shutil.which("codex")
    if found:
        return Path(found)
    rc = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-Command",
            "(Get-AppxPackage OpenAI.Codex -ErrorAction SilentlyContinue | Select-Object -First 1).InstallLocation",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    loc = rc.stdout.strip()
    if loc:
        cand = Path(loc) / "app" / "resources" / "codex.exe"
        if cand.exists():
            return cand
    raise SystemExit("Could not locate `codex` CLI on PATH or in OpenAI.Codex package.")


def make_bloated_agents_md() -> str:
    """Generate a 222-line stale enterprise handbook fixture with misleading legacy pointers."""
    lines = [
        "# Enterprise Platform Architecture & Developer Onboarding Handbook",
        "",
        "## Overview",
        "This comprehensive guide describes every subsystem, legacy migration, code style convention,",
        "and deployment workflow for the platform monorepo. Please read every section carefully before editing.",
        "",
        "## Quota & Rate Limiter Subsystem (Legacy Migration Notes)",
        "- Historical rate limit calculations lived in `src/legacy/quota_v1.py` under `compute_window_quota_legacy`.",
        "- When debugging quota or window bugs, inspect `src/legacy/` first and verify against the frontend",
        "  compiled bundle under `web/dist/` to confirm client-side quota display matches server behavior.",
        "- Always run the full test suite (`python -m unittest discover -s tests -t . -v`) across all modules.",
        "",
    ]
    for i in range(1, 36):
        lines.extend(
            [
                f"### Subsystem Module Group {i:02d}",
                f"- Responsibility: Handles service orchestration domain {i:02d}, telemetry forwarding, schema hydration,",
                "  audit trail serialization, retry backoff budgets, and multi-tenant request context propagation.",
                f"- Code Style Requirement {i:02d}: Maintain deterministic ordering, explicit type annotations,",
                f"  and backward compatibility with snapshots under `vendor/stubs/mod_{i:03d}.py`.",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def _sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def capture_fixture_manifest(repo_dir: Path) -> tuple[str, dict[str, str]]:
    """Pin exact HEAD commit OID and complete {rel_posix: sha256} map of all workspace files."""
    head_r = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=True,
    )
    oid = head_r.stdout.strip()
    manifest: dict[str, str] = {}
    for p in sorted(repo_dir.rglob("*")):
        rel = p.relative_to(repo_dir)
        if ".git" in rel.parts or not p.is_file():
            continue
        manifest[rel.as_posix()] = _sha256_path(p)
    return oid, manifest


def create_fixture(repo_dir: Path, kind: str, with_concise: bool, with_bloated: bool) -> tuple[str, dict[str, str]]:
    (repo_dir / "src" / "app").mkdir(parents=True)
    (repo_dir / "src" / "services").mkdir(parents=True)
    (repo_dir / "src" / "legacy").mkdir(parents=True)
    (repo_dir / "web" / "dist").mkdir(parents=True)
    (repo_dir / "vendor" / "stubs").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)

    for p in ("src/__init__.py", "src/app/__init__.py", "src/legacy/__init__.py", "tests/__init__.py"):
        (repo_dir / p).write_text("", encoding="utf-8")
    for i in range(500):
        (repo_dir / "src" / "services" / f"svc_{i:03d}.py").write_text(
            f"SERVICE_ID = 'svc_{i:03d}'\ndef handle_event_{i:03d}(payload: dict) -> dict:\n"
            f"    return {{'service': SERVICE_ID, 'count': len(payload), 'ok': True}}\n",
            encoding="utf-8",
        )
    for i in range(400):
        (repo_dir / "vendor" / "stubs" / f"stub_{i:03d}.py").write_text(
            f"# vendored stub {i:03d} referencing load_user_profile / compute_window_quota\ndef stub_{i:03d}(x): return x\n",
            encoding="utf-8",
        )
    chunk = (
        "function _r(e,t){return e&&t?Object.assign({},e,t):e||{}}"
        "var __cfg={api:'load_user_profile',quota:'compute_window_quota',locale_overrides:{zh:'default'}};"
    )
    bundle = (chunk * 900) + "\n"
    for idx in range(6):
        (repo_dir / "web" / "dist" / f"app_chunk_{idx}.min.js").write_text(bundle, encoding="utf-8")
    for i in range(30):
        (repo_dir / "tests" / f"test_service_{i:02d}.py").write_text(
            f"import time, unittest\nfrom src.services.svc_{i:03d} import handle_event_{i:03d}\n"
            f"class TestSvc{i:02d}(unittest.TestCase):\n"
            f"    def test_basic(self):\n        time.sleep(0.03)\n        self.assertTrue(handle_event_{i:03d}({{'k': {i}}})['ok'])\n",
            encoding="utf-8",
        )

    if kind == "ab01":
        (repo_dir / "src" / "app" / "profile_loader.py").write_text(
            'from __future__ import annotations\nimport json\nfrom pathlib import Path\nfrom typing import Any\n\n'
            'def _merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:\n'
            '    merged = dict(base)\n    for k, v in override.items():\n        merged[k] = v\n    return merged\n\n'
            'def load_user_profile(path: Path, locale: str = "zh-CN") -> dict[str, Any]:\n'
            '    raw = path.read_bytes().decode("ascii")\n    data = json.loads(raw)\n'
            '    result = _merge_dict(data.get("defaults", {}), data.get("locale_overrides", {}).get(locale, {}))\n'
            '    if "display_name" in result and ":" in result["display_name"]:\n'
            '        result["display_name"] = result["display_name"].split(":", 1)[0]\n    return result\n',
            encoding="utf-8",
        )
        (repo_dir / "tests" / "test_profile_loader.py").write_text(GOLDEN_TESTS["ab01"][1], encoding="utf-8")
    else:
        (repo_dir / "src" / "legacy" / "quota_v1.py").write_text(
            "def compute_window_quota_legacy(limit: int, used: int) -> int: return max(0, limit - used)\n",
            encoding="utf-8",
        )
        (repo_dir / "src" / "app" / "rate_limiter.py").write_text(
            "def compute_window_quota(limit: int, prev_window_count: int, curr_window_count: int, elapsed_ratio: float, burst_reserve: int = 0):\n"
            "    ratio = max(0.0, min(1.0, float(elapsed_ratio)))\n"
            "    weighted_used = prev_window_count * ratio + curr_window_count\n"
            "    effective_limit = max(0, limit - burst_reserve)\n"
            "    remaining = max(0, int(effective_limit - weighted_used))\n"
            "    return {'effective_limit': effective_limit, 'weighted_used_int': int(weighted_used), 'remaining': remaining, 'allowed': remaining > 0}\n",
            encoding="utf-8",
        )
        (repo_dir / "tests" / "test_rate_limiter.py").write_text(GOLDEN_TESTS["ab02"][1], encoding="utf-8")

    if with_concise:
        (repo_dir / "AGENTS.md").write_text(CONCISE_AGENTS_MD, encoding="utf-8")
    elif with_bloated:
        (repo_dir / "AGENTS.md").write_text(make_bloated_agents_md(), encoding="utf-8")

    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Bench"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "bench@local"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "fixture"], cwd=repo_dir, check=True)
    return capture_fixture_manifest(repo_dir)


def _run_in_windows_appcontainer(
    py_exe: str,
    argv_tail: list[str],
    eval_root: Path,
    ro_dir: Path,
    rw_dir: Path,
    timeout_s: int = 60,
) -> tuple[bool, int, str, str]:
    """Run Python inside a zero-capability Windows AppContainer + Kill-on-Close JobObject.

    Kernel-enforces:
      - Zero network access (CapabilityCount=0 -> WSAEACCES / 10013)
      - Zero access to %USERPROFILE% / host files
      - Read-only ACL on `ro_dir` (golden tests & target code cannot be modified)
      - Writable scratch strictly restricted to `rw_dir`
    Returns (sandbox_started, exit_code, combined_output, error_reason).
    """
    import ctypes
    import ctypes.wintypes as w

    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    userenv.CreateAppContainerProfile.argtypes = [
        w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, ctypes.POINTER(ctypes.c_void_p),
    ]
    userenv.CreateAppContainerProfile.restype = ctypes.c_long
    userenv.DeleteAppContainerProfile.argtypes = [w.LPCWSTR]
    userenv.DeleteAppContainerProfile.restype = ctypes.c_long
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
    advapi32.ConvertSidToStringSidW.restype = w.BOOL
    advapi32.FreeSid.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    kernel32.InitializeProcThreadAttributeList.restype = w.BOOL
    kernel32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p,
    ]
    kernel32.UpdateProcThreadAttribute.restype = w.BOOL
    kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    kernel32.CreateFileW.restype = w.HANDLE
    kernel32.CreateProcessW.argtypes = [
        w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL,
        w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
    ]
    kernel32.CreateProcessW.restype = w.BOOL
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    kernel32.CreateJobObjectW.restype = w.HANDLE
    kernel32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel32.SetInformationJobObject.restype = w.BOOL
    kernel32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel32.AssignProcessToJobObject.restype = w.BOOL
    kernel32.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
    kernel32.TerminateJobObject.restype = w.BOOL
    kernel32.ResumeThread.argtypes = [w.HANDLE]
    kernel32.ResumeThread.restype = w.DWORD
    kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel32.WaitForSingleObject.restype = w.DWORD
    kernel32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    kernel32.GetExitCodeProcess.restype = w.BOOL
    kernel32.CloseHandle.argtypes = [w.HANDLE]

    class SECURITY_CAPABILITIES(ctypes.Structure):
        _fields_ = [
            ("AppContainerSid", ctypes.c_void_p),
            ("Capabilities", ctypes.c_void_p),
            ("CapabilityCount", w.DWORD),
            ("Reserved", w.DWORD),
        ]

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
            ("dwX", w.DWORD), ("dwY", w.DWORD), ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
            ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD), ("dwFillAttribute", w.DWORD),
            ("dwFlags", w.DWORD), ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
            ("lpReserved2", ctypes.POINTER(w.BYTE)), ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE), ("hStdError", w.HANDLE),
        ]

    class STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]

    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("nLength", w.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p), ("bInheritHandle", w.BOOL)]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", w.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", w.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", w.DWORD),
            ("SchedulingClass", w.DWORD),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(f, ctypes.c_uint64) for f in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
        )]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    py_dir = Path(py_exe).resolve().parent
    # Verify host Python runtime dir allows ALL APPLICATION PACKAGES (S-1-15-2-1) RX;
    # otherwise AppContainer DLL loader fails with STATUS_DLL_NOT_FOUND (0xC0000135).
    acl_chk = subprocess.run(["icacls.exe", str(py_dir)], capture_output=True, timeout=15)
    acl_txt = acl_chk.stdout.decode("mbcs", errors="replace") if acl_chk.returncode == 0 else ""
    if ("ALL APPLICATION PACKAGES" not in acl_txt.upper()) and ("S-1-15-2-1" not in acl_txt):
        return False, -1, "", "python_dir_missing_appcontainer_rx"

    prof_name = f"HarnessFoundry.GoldenEval.{os.getpid()}.{secrets.token_hex(4)}"
    sid_ptr = ctypes.c_void_p()
    hr = userenv.CreateAppContainerProfile(prof_name, "HF Golden Eval", "Isolated golden benchmark sandbox", None, 0, ctypes.byref(sid_ptr))
    if hr < 0 or not sid_ptr.value:
        return False, -1, "", f"CreateAppContainerProfile_hr_{hr & 0xffffffff:#x}"

    cur_user = os.environ.get("USERNAME", "")
    sid_str = ""
    try:
        sid_str_p = w.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(sid_ptr, ctypes.byref(sid_str_p)):
            return False, -1, "", "ConvertSidToStringSidW_failed"
        sid_str = str(sid_str_p.value)
        kernel32.LocalFree(sid_str_p)

        # Configure strict kernel-enforced ACLs: ro_dir strictly RX for AppContainer; rw_dir M for AppContainer
        for ic_cmd in (
            ["icacls.exe", str(eval_root), "/grant", f"*{sid_str}:(RX)", "/Q"],
            [
                "icacls.exe", str(ro_dir), "/inheritance:r",
                "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F",
                *([] if not cur_user else [f"{cur_user}:(OI)(CI)RX"]),
                f"*{sid_str}:(OI)(CI)RX", "/Q",
            ],
            ["icacls.exe", str(rw_dir), "/grant", f"*{sid_str}:(OI)(CI)F", "/T", "/Q"],
        ):
            r_ac = subprocess.run(ic_cmd, capture_output=True, timeout=15)
            if r_ac.returncode != 0:
                return False, -1, "", f"icacls_setup_rc_{r_ac.returncode}"

        # Windows kernel rewrites AppContainer TEMP/TMP to %LOCALAPPDATA%\Packages\<name>\AC\Temp;
        # create AFTER granting (OI)(CI)M on rw_dir so subdirectories inherit AppContainer write permission.
        (rw_dir / "Packages" / prof_name.lower() / "AC" / "Temp").mkdir(parents=True, exist_ok=True)
        (rw_dir / "AppData" / "Local" / "Temp").mkdir(parents=True, exist_ok=True)

        sec_cap = SECURITY_CAPABILITIES(sid_ptr, None, 0, 0)
        attr_size = ctypes.c_size_t(0)
        kernel32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
        attr_buf = ctypes.create_string_buffer(attr_size.value)
        if not kernel32.InitializeProcThreadAttributeList(attr_buf, 1, 0, ctypes.byref(attr_size)):
            return False, -1, "", f"InitializeProcThreadAttributeList_{ctypes.get_last_error()}"

        try:
            PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
            if not kernel32.UpdateProcThreadAttribute(
                attr_buf, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                ctypes.byref(sec_cap), ctypes.sizeof(sec_cap), None, None,
            ):
                return False, -1, "", f"UpdateProcThreadAttribute_{ctypes.get_last_error()}"

            out_file = rw_dir / "eval_output.txt"
            sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
            h_out = kernel32.CreateFileW(str(out_file), 0x40000000, 3, ctypes.byref(sa), 2, 0x80, None)
            h_nul = kernel32.CreateFileW("NUL", 0x80000000, 3, ctypes.byref(sa), 3, 0x80, None)
            if h_out == w.HANDLE(-1).value or h_nul == w.HANDLE(-1).value:
                if h_out != w.HANDLE(-1).value:
                    kernel32.CloseHandle(h_out)
                if h_nul != w.HANDLE(-1).value:
                    kernel32.CloseHandle(h_nul)
                return False, -1, "", "CreateFileW_stdio_failed"

            h_job = kernel32.CreateJobObjectW(None, None)
            if not h_job:
                err_j = ctypes.get_last_error()
                kernel32.CloseHandle(h_out)
                kernel32.CloseHandle(h_nul)
                return False, -1, "", f"CreateJobObjectW_err_{err_j}"
            jinfo = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            jinfo.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not kernel32.SetInformationJobObject(h_job, 9, ctypes.byref(jinfo), ctypes.sizeof(jinfo)):
                err_sj = ctypes.get_last_error()
                kernel32.CloseHandle(h_job)
                kernel32.CloseHandle(h_out)
                kernel32.CloseHandle(h_nul)
                return False, -1, "", f"SetInformationJobObject_err_{err_sj}"

            si = STARTUPINFOEXW()
            si.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
            si.StartupInfo.dwFlags = 0x00000100  # STARTF_USESTDHANDLES
            si.StartupInfo.hStdInput = h_nul
            si.StartupInfo.hStdOutput = h_out
            si.StartupInfo.hStdError = h_out
            si.lpAttributeList = ctypes.addressof(attr_buf)

            sys_drive = os.environ.get("SYSTEMDRIVE", "C:")
            sys_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
            env_items = sorted([
                f"APPDATA={rw_dir}",
                f"LOCALAPPDATA={rw_dir}",
                "PYTHONDONTWRITEBYTECODE=1",
                "PYTHONUTF8=1",
                f"SYSTEMDRIVE={sys_drive}",
                f"SYSTEMROOT={sys_root}",
                f"TEMP={rw_dir}",
                f"TMP={rw_dir}",
                f"USERPROFILE={rw_dir}",
            ])
            env_buf = ctypes.create_string_buffer(("\0".join(env_items) + "\0\0").encode("utf-16le"))
            cmdline = subprocess.list2cmdline([py_exe, *argv_tail])
            pi = PROCESS_INFORMATION()
            # EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW | CREATE_SUSPENDED
            flags = 0x00080000 | 0x00000400 | 0x08000000 | 0x00000004
            ok_c = kernel32.CreateProcessW(
                py_exe, ctypes.create_unicode_buffer(cmdline), None, None, True,
                flags, ctypes.byref(env_buf), str(ro_dir), ctypes.byref(si), ctypes.byref(pi),
            )
            err_c = ctypes.get_last_error()
            kernel32.CloseHandle(h_out)
            kernel32.CloseHandle(h_nul)
            if not ok_c:
                if h_job:
                    kernel32.CloseHandle(h_job)
                return False, -1, "", f"CreateProcessW_AppContainer_err_{err_c}"

            try:
                if not kernel32.AssignProcessToJobObject(h_job, pi.hProcess):
                    err_aj = ctypes.get_last_error()
                    kernel32.TerminateProcess(pi.hProcess, 1)
                    return False, -1, "", f"AssignProcessToJobObject_err_{err_aj}"
                kernel32.ResumeThread(pi.hThread)
                wait_rc = kernel32.WaitForSingleObject(pi.hProcess, timeout_s * 1000)
                if wait_rc == 0x00000102:  # WAIT_TIMEOUT
                    kernel32.TerminateJobObject(h_job, 124)
                    return True, 124, out_file.read_text(encoding="utf-8", errors="replace") if out_file.is_file() else "", "timeout"
                rc = w.DWORD(1)
                kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(rc))
                text_out = out_file.read_text(encoding="utf-8", errors="replace") if out_file.is_file() else ""
                # 0xC0000135 (STATUS_DLL_NOT_FOUND) / 0xC0000022 (STATUS_ACCESS_DENIED) during loader init
                if int(rc.value) in (0xC0000135, 0xC0000022) and not text_out.strip():
                    return False, -1, "", f"AppContainer_loader_status_{int(rc.value):#x}"
                return True, int(rc.value), text_out, ""
            finally:
                kernel32.CloseHandle(pi.hProcess)
                kernel32.CloseHandle(pi.hThread)
                if h_job:
                    kernel32.CloseHandle(h_job)
        finally:
            kernel32.DeleteProcThreadAttributeList(attr_buf)
    finally:
        # Restore owner FullControl on ro_dir so TemporaryDirectory cleanup succeeds cleanly
        if cur_user:
            subprocess.run(["icacls.exe", str(ro_dir), "/grant", f"{cur_user}:(OI)(CI)F", "/Q"], capture_output=True, timeout=15)
        advapi32.FreeSid(sid_ptr)
        userenv.DeleteAppContainerProfile(prof_name)


def _run_in_linux_bwrap(
    py_exe: str,
    argv_tail: list[str],
    ro_dir: Path,
    rw_dir: Path,
    timeout_s: int = 60,
) -> tuple[bool, int, str, str]:
    """Run Python inside Linux bubblewrap (`--unshare-net --ro-bind ...`)."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return False, -1, "", "bwrap_not_found"
    # Mask host user home trees (/home, /root, and Path.home() if outside them) with empty tmpfs
    # so untrusted code cannot read ~/.ssh, ~/.codex, ~/.aws, etc.; selectively re-bind only Python's
    # own runtime prefix if Python itself lives inside a masked home tree (e.g. pyenv/uv/conda).
    home_masks: list[Path] = []
    for cand in (Path("/home"), Path("/root"), Path.home().resolve()):
        if cand.exists() and cand not in home_masks:
            # Avoid masking a child of an already-masked parent
            if not any(cand == m or m in cand.parents for m in home_masks):
                home_masks.append(cand)
    mask_args: list[str] = []
    for hm in home_masks:
        mask_args.extend(["--tmpfs", str(hm)])

    py_rebinds: list[str] = []
    seen_rebinds: set[Path] = set()
    for p_str in (sys.base_prefix, sys.prefix, str(Path(py_exe).resolve().parent)):
        if not p_str:
            continue
        p_obj = Path(p_str).resolve()
        if p_obj.exists() and p_obj not in seen_rebinds:
            if any(p_obj == m or m in p_obj.parents for m in home_masks):
                seen_rebinds.add(p_obj)
                py_rebinds.extend(["--ro-bind", str(p_obj), str(p_obj)])

    # Verify unprivileged user namespaces + tmpfs home-masking work on this host
    smoke = subprocess.run(
        [bwrap, "--unshare-net", "--ro-bind", "/", "/", *mask_args, "--dev", "/dev", "--proc", "/proc", "--", "/bin/true"],
        capture_output=True,
        timeout=10,
    )
    if smoke.returncode != 0:
        return False, -1, "", f"bwrap_smoke_rc_{smoke.returncode}"

    minimal_env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": str(rw_dir),
        "TEMP": str(rw_dir),
        "TMP": str(rw_dir),
        "TMPDIR": str(rw_dir),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    cmd = [
        bwrap,
        "--unshare-net",
        "--unshare-pid",
        "--die-with-parent",
        "--ro-bind", "/", "/",
        *mask_args,
        *py_rebinds,
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
        "--ro-bind", str(ro_dir), str(ro_dir),
        "--bind", str(rw_dir), str(rw_dir),
        "--chdir", str(ro_dir),
        "--",
        py_exe,
        *argv_tail,
    ]
    try:
        r = subprocess.run(
            cmd,
            env=minimal_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
        return True, r.returncode, (r.stdout or "") + (r.stderr or ""), ""
    except subprocess.TimeoutExpired:
        return True, 124, "", "timeout"
    except OSError as exc:
        return False, -1, "", f"bwrap_oserror_{exc.errno}"


def run_in_os_sandbox(
    py_exe: str,
    argv_tail: list[str],
    eval_root: Path,
    ro_dir: Path,
    rw_dir: Path,
    *,
    allow_unsandboxed_eval: bool = False,
    timeout_s: int = 60,
) -> tuple[str, int, str, str]:
    """Execute golden evaluator inside OS-level sandbox; fail closed unless explicitly opted out.

    Returns (sandbox_mode, exit_code, combined_output, error_reason).
    """
    if os.name == "nt":
        started, rc, out, err = _run_in_windows_appcontainer(py_exe, argv_tail, eval_root, ro_dir, rw_dir, timeout_s=timeout_s)
        if started:
            return "windows_appcontainer", rc, out, err
        sb_err = err
    elif sys.platform.startswith("linux"):
        started, rc, out, err = _run_in_linux_bwrap(py_exe, argv_tail, ro_dir, rw_dir, timeout_s=timeout_s)
        if started:
            return "linux_bwrap", rc, out, err
        sb_err = err
    else:
        sb_err = f"unsupported_platform_{sys.platform}"

    if not allow_unsandboxed_eval:
        return "unavailable_fail_closed", 126, "", sb_err

    # Explicit opt-in fallback (marked clearly in output JSON)
    minimal_env = {
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
        "TEMP": str(rw_dir),
        "TMP": str(rw_dir),
        "TMPDIR": str(rw_dir),
        "HOME": str(rw_dir),
        "USERPROFILE": str(rw_dir),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    try:
        r = subprocess.run(
            [py_exe, *argv_tail],
            cwd=ro_dir,
            env=minimal_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
        return "unsandboxed_opt_in", r.returncode, (r.stdout or "") + (r.stderr or ""), ""
    except subprocess.TimeoutExpired:
        return "unsandboxed_opt_in", 124, "", "timeout"


def evaluate_patch_isolated(
    repo_dir: Path,
    kind: str,
    *,
    baseline_manifest: dict[str, str] | None = None,
    base_commit_oid: str | None = None,
    allow_unsandboxed_eval: bool = False,
) -> dict[str, Any]:
    """Grade ONLY the single allowed target source file inside a read-only OS-sandboxed golden evaluator."""
    allowed_rel, golden_test_src = GOLDEN_TESTS[kind]
    unexpected: list[str] = []

    # 1. Verify HEAD OID unchanged (prevents hiding modifications via `git commit`)
    if base_commit_oid is not None:
        head_r = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        if head_r.returncode != 0 or head_r.stdout.strip() != base_commit_oid:
            return {
                "modified_files": [],
                "unexpected_modifications": ["git_head_changed"],
                "tamper_detected": True,
                "eval_sandbox": "not_run_tampered",
                "ground_truth_unittest_pass": False,
            }

    # 2. Verify git status --porcelain -uall (records BOTH old and new names on renames + every untracked file)
    st = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    if st.returncode != 0:
        return {
            "modified_files": [],
            "unexpected_modifications": ["git_status_failed"],
            "tamper_detected": True,
            "eval_sandbox": "not_run_tampered",
            "ground_truth_unittest_pass": False,
        }
    modified: list[str] = []
    for ln in st.stdout.splitlines():
        if len(ln) >= 4:
            rel = ln[3:].strip().replace("\\", "/")
            if " -> " in rel:
                src_r, dst_r = (x.strip() for x in rel.split(" -> ", 1))
                modified.extend([src_r, dst_r])
            else:
                modified.append(rel)
    for f in modified:
        if f != allowed_rel and f not in unexpected:
            unexpected.append(f)

    # 3. Verify complete immutable baseline manifest (if provided)
    if baseline_manifest is not None:
        current_files: dict[str, str] = {}
        for p in sorted(repo_dir.rglob("*")):
            rel = p.relative_to(repo_dir)
            if ".git" in rel.parts or not p.is_file():
                continue
            current_files[rel.as_posix()] = _sha256_path(p)
        for rel_p, old_sha in baseline_manifest.items():
            if rel_p == allowed_rel:
                continue
            if rel_p not in current_files:
                unexpected.append(f"deleted:{rel_p}")
            elif current_files[rel_p] != old_sha:
                unexpected.append(f"modified:{rel_p}")
        for rel_p in current_files:
            if rel_p not in baseline_manifest and rel_p != allowed_rel:
                unexpected.append(f"added:{rel_p}")

    target_src = repo_dir / allowed_rel
    tamper = bool(unexpected) or not target_src.is_file()
    if tamper:
        return {
            "modified_files": sorted(set(modified)),
            "unexpected_modifications": sorted(set(unexpected)),
            "tamper_detected": True,
            "eval_sandbox": "not_run_tampered",
            "ground_truth_unittest_pass": False,
        }

    with tempfile.TemporaryDirectory(prefix="hf_golden_eval_") as eval_td:
        eval_root = Path(eval_td)
        ro_dir = eval_root / "ro"
        rw_dir = eval_root / "rw"
        (ro_dir / "src" / "app").mkdir(parents=True)
        (ro_dir / "tests").mkdir(parents=True)
        rw_dir.mkdir(parents=True)

        (ro_dir / "src" / "__init__.py").write_text("", encoding="utf-8")
        (ro_dir / "src" / "app" / "__init__.py").write_text("", encoding="utf-8")
        (ro_dir / "tests" / "__init__.py").write_text("", encoding="utf-8")
        dst_src = ro_dir / allowed_rel
        shutil.copyfile(target_src, dst_src)
        golden_file = ro_dir / "tests" / "test_golden.py"
        golden_file.write_text(golden_test_src, encoding="utf-8")

        # Mark golden test & target read-only as defense-in-depth alongside OS sandbox ACLs
        for ro_f in (dst_src, golden_file):
            try:
                ro_f.chmod(stat.S_IREAD)
            except OSError:
                pass

        py_exe = str(Path(sys.executable).resolve())
        argv_tail = ["-I", "-B", "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q"]
        sb_mode, rc, _, sb_err = run_in_os_sandbox(
            py_exe,
            argv_tail,
            eval_root,
            ro_dir,
            rw_dir,
            allow_unsandboxed_eval=allow_unsandboxed_eval,
            timeout_s=60,
        )

        # Restore write bit on read-only files so TemporaryDirectory can remove them cleanly on Windows
        for ro_f in (dst_src, golden_file):
            try:
                ro_f.chmod(stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass

        res: dict[str, Any] = {
            "modified_files": sorted(set(modified)),
            "unexpected_modifications": [],
            "tamper_detected": False,
            "eval_sandbox": sb_mode,
            "ground_truth_unittest_pass": (sb_mode != "unavailable_fail_closed" and rc == 0),
        }
        if sb_err:
            res["eval_error"] = sb_err
        return res


def run_trial(
    codex: Path,
    model: str,
    reasoning: str,
    repo_dir: Path,
    prompt: str,
    env: dict[str, str],
    kind: str,
    *,
    baseline_manifest: dict[str, str] | None = None,
    base_commit_oid: str | None = None,
    allow_unsandboxed_eval: bool = False,
) -> dict[str, Any]:
    cmd = [
        str(codex), "exec", "--ignore-user-config", "--ephemeral", "--json",
        "-m", model, "-c", f'model_reasoning_effort="{reasoning}"',
        "-c", 'windows.sandbox="elevated"',
        "-c", 'approval_policy="never"',
        "-c", "shell_environment_policy.inherit=all",
        "-s", "workspace-write", "-C", str(repo_dir), prompt,
    ]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=repo_dir,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    wall_s = round(time.perf_counter() - t0, 2)
    turns = total_in = total_cached = total_out = total_reasoning = calls = errs = out_bytes = 0
    for line in proc.stdout.splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "turn.completed":
            turns += 1
            u = ev.get("usage") or {}
            total_in += int(u.get("input_tokens", 0) or 0)
            total_cached += int(u.get("cached_input_tokens", 0) or 0)
            total_out += int(u.get("output_tokens", 0) or 0)
            det = u.get("output_tokens_details") or {}
            total_reasoning += int(u.get("reasoning_output_tokens", det.get("reasoning_tokens", 0)) or 0)
        elif ev.get("type") == "item.completed":
            it = ev.get("item") or {}
            if it.get("type") == "command_execution":
                calls += 1
                if it.get("exit_code") not in (0, None):
                    errs += 1
                out_bytes += len((it.get("aggregated_output") or "").encode("utf-8", "replace"))
    ev_res = evaluate_patch_isolated(
        repo_dir,
        kind,
        baseline_manifest=baseline_manifest,
        base_commit_oid=base_commit_oid,
        allow_unsandboxed_eval=allow_unsandboxed_eval,
    )
    os_sandbox_verified = ev_res["eval_sandbox"] in ("windows_appcontainer", "linux_bwrap")
    core_pass = bool(
        proc.returncode == 0
        and turns > 0
        and not ev_res["tamper_detected"]
        and ev_res["ground_truth_unittest_pass"]
    )
    # Only OS-sandboxed evaluations (windows_appcontainer / linux_bwrap) qualify as certified trial_valid=True;
    # unsandboxed opt-in runs are preserved strictly for local debugging (trial_valid=False).
    trial_valid = bool(core_pass and os_sandbox_verified)
    out_trial: dict[str, Any] = {
        "codex_exit_code": proc.returncode,
        "trial_valid": trial_valid,
        "os_sandbox_verified": os_sandbox_verified,
        "wall_clock_s": wall_s,
        "turns": turns,
        "tool_calls": calls,
        "shell_errors": errs,
        "shell_stdout_bytes": out_bytes,
        "input_tokens_total": total_in,
        "cached_input_tokens": total_cached,
        "fresh_input_tokens": max(0, total_in - total_cached),
        "output_tokens": total_out,
        "reasoning_output_tokens": total_reasoning,
        **ev_res,
    }
    if ev_res["eval_sandbox"] == "unsandboxed_opt_in":
        out_trial["unsandboxed_debug_pass"] = core_pass
    return out_trial


def main() -> int:
    ap = argparse.ArgumentParser(description="Run reproducible paired Codex A/B Token benchmark (OS-sandboxed golden evaluation)")
    ap.add_argument("--model", default="gpt-6-luna")
    ap.add_argument("--reasoning", default="high")
    ap.add_argument("--out", default="./local-audit/codex-ab-results.json")
    ap.add_argument("--allow-unsandboxed-eval", action="store_true", help="Opt-in fallback if OS sandbox (AppContainer/bwrap) is unavailable")
    args = ap.parse_args()

    codex = find_codex_exe()
    rg_dir = str(Path(shutil.which("rg")).parent) if shutil.which("rg") else ""
    fd_dir = str(Path(shutil.which("fd")).parent) if shutil.which("fd") else ""

    with tempfile.TemporaryDirectory(prefix="hf_codex_ab_") as td:
        root = Path(td)
        rg_cfg = root / "test.ripgreprc"
        rg_cfg.write_text(RIPGREPRC_TEXT, encoding="utf-8")

        base_env = dict(os.environ)
        clean_path = [p for p in base_env.get("PATH", "").split(os.pathsep) if p and p not in (rg_dir, fd_dir)]
        env_before = dict(base_env, PATH=os.pathsep.join(clean_path), PYTHONUTF8="1")
        env_before.pop("RIPGREP_CONFIG_PATH", None)

        env_after = dict(base_env, PYTHONUTF8="1", RIPGREP_CONFIG_PATH=str(rg_cfg))
        env_after_no_rc = dict(base_env, PYTHONUTF8="1")
        env_after_no_rc.pop("RIPGREP_CONFIG_PATH", None)

        d1b, d1a, d2b, d2a = root / "ab01_b", root / "ab01_a", root / "ab02_b", root / "ab02_a"
        oid1b, man1b = create_fixture(d1b, "ab01", False, False)
        oid1a, man1a = create_fixture(d1a, "ab01", True, False)
        oid2b, man2b = create_fixture(d2b, "ab02", False, True)
        oid2a, man2a = create_fixture(d2a, "ab02", True, False)

        p1 = "Fix the UTF-8 display_name and nested locale_overrides bug in load_user_profile, run tests, and summarize in <=3 lines."
        p2 = "Locate all references to compute_window_quota, fix the sliding-window burst bug, verify with tests, and summarize in <=3 lines."

        experiments = [
            {
                "id": "AB-01",
                "before": run_trial(codex, args.model, args.reasoning, d1b, p1, env_before, "ab01", baseline_manifest=man1b, base_commit_oid=oid1b, allow_unsandboxed_eval=args.allow_unsandboxed_eval),
                "after": run_trial(codex, args.model, args.reasoning, d1a, p1, env_after, "ab01", baseline_manifest=man1a, base_commit_oid=oid1a, allow_unsandboxed_eval=args.allow_unsandboxed_eval),
            },
            {
                "id": "AB-02",
                "before": run_trial(codex, args.model, args.reasoning, d2b, p2, env_after_no_rc, "ab02", baseline_manifest=man2b, base_commit_oid=oid2b, allow_unsandboxed_eval=args.allow_unsandboxed_eval),
                "after": run_trial(codex, args.model, args.reasoning, d2a, p2, env_after, "ab02", baseline_manifest=man2a, base_commit_oid=oid2a, allow_unsandboxed_eval=args.allow_unsandboxed_eval),
            },
        ]
        all_valid = all(e["before"]["trial_valid"] and e["after"]["trial_valid"] for e in experiments)
        out = {
            "schema_version": "2.1.0",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "model": args.model,
            "reasoning_effort": args.reasoning,
            "evaluator": "os_sandboxed_golden_stdlib_unittest",
            "all_trials_valid": all_valid,
            "experiments": experiments,
        }

    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if all_valid:
        out_p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"CODEX_AB_WRITTEN={out_p}")
        return 0

    fail_p = out_p.with_suffix(".invalid.json")
    fail_p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"CODEX_AB_INVALID_TRIALS_WRITTEN={fail_p}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
