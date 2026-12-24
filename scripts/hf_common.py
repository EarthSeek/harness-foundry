#!/usr/bin/env python3
"""Shared stdlib-only helpers for EarthSeek/harness-foundry (v2.2).

Centralizes:
  - String-aware JSONC comment stripping (preserves URLs like "https://..." inside strings)
  - Consistent PII redaction (%USERPROFILE%, <HOST>, <user>)
  - Safe DSH permission mode enum normalization
  - Structured icacls ACE policy parsers (handling DENY, IO inherit-only, DELETE/WDAC/WO, SIDs)
  - Native Windows Win32 Owner-SID and WRITE_DAC inspection via ctypes (no external dependencies)
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

try:
    import winreg
except ImportError:
    winreg = None  # type: ignore[assignment]

# DENY ACE marker detector (must never be misclassified as Allow write or Allow RX)
DENY_ACE_RX = re.compile(r"\(\s*(?:DENY|N)\s*\)", re.I)

# Inherit-Only marker: an (IO) ACE does NOT apply to the directory object itself
INHERIT_ONLY_RX = re.compile(r"\(\s*IO\s*\)", re.I)

# Principals (English/localized names + well-known SIDs) representing non-admin identities
NON_ADMIN_PRINCIPAL_PAT = (
    r"(?:Authenticated Users|BUILTIN\\Users|Everyone|CodexSandboxUsers|"
    r"S-1-5-11|S-1-1-0|S-1-5-32-545|S-1-5-21-[0-9-]+)"
)

# Exact token match inside parentheses for write / delete / DACL-modify / generic-write rights.
# Never false-positives on (I), (OI), (CI), (IO), (ID), (R), or (RX).
WRITE_TOKEN_PAT = r"(?:F|M|W|D|DE|WD|AD|WA|WEA|DC|WDAC|WO|GW|GA)"

WRITE_TOKEN_IN_RIGHTS_RX = re.compile(
    r"\((?:[^()\r\n]*,)?" + WRITE_TOKEN_PAT + r"(?:,[^()\r\n]*)?\)",
    re.I,
)

# Matches an icacls ACE segment at end of line: `<principal>:(<rights>)...`
ACE_LINE_RX = re.compile(r"([^:\r\n]+):(\([^()\r\n]+\)(?:\([^()\r\n]+\))*)\s*$")

NON_ADMIN_WRITE_RX = re.compile(
    NON_ADMIN_PRINCIPAL_PAT
    + r":[^\r\n]*\((?:[^()\r\n]*,)?"
    + WRITE_TOKEN_PAT
    + r"(?:,[^()\r\n]*)?\)",
    re.I,
)

PRIVATE_OTHER_USERS_RX = re.compile(
    r"(Authenticated Users|BUILTIN\\Users|Everyone|CodexSandboxUsers|S-1-5-11|S-1-1-0|S-1-5-32-545):",
    re.I,
)

PRINCIPAL_SID_MAP: dict[str, tuple[str, ...]] = {
    "builtin\\users": ("BUILTIN\\Users", "S-1-5-32-545"),
    "authenticated users": ("Authenticated Users", "S-1-5-11"),
    "everyone": ("Everyone", "S-1-1-0"),
    "all application packages": ("ALL APPLICATION PACKAGES", "S-1-15-2-1"),
    "all restricted application packages": ("ALL RESTRICTED APPLICATION PACKAGES", "S-1-15-2-2"),
}

# Well-known Windows administrative / OS owner SIDs (safe owners for machine-wide hardened trees)
ADMIN_OWNER_SIDS: frozenset[str] = frozenset(
    {
        "S-1-5-18",  # NT AUTHORITY\SYSTEM
        "S-1-5-32-544",  # BUILTIN\Administrators
        "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",  # NT SERVICE\TrustedInstaller
    }
)


def redact(text: str) -> str:
    """Scrub local user profile path, hostname, and non-generic username."""
    out = str(text or "")
    up = os.environ.get("USERPROFILE", "")
    cn = os.environ.get("COMPUTERNAME", "")
    un = os.environ.get("USERNAME", "")
    if up:
        out = out.replace(up, "%USERPROFILE%").replace(up.replace("\\", "/"), "%USERPROFILE%")
    if cn:
        out = out.replace(cn, "<HOST>")
    if un and un.lower() not in {"user", "admin", "dev", "root", "runner", "runneradmin"}:
        out = re.sub(re.escape(un), "<user>", out, flags=re.I)
    return out


def strip_jsonc_comments(text: str) -> str:
    """Remove // and /* ... */ comments from JSONC while strictly preserving quoted strings."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def strip_jsonc_trailing_commas(text: str) -> str:
    """Remove trailing commas before `}` or `]` outside quoted strings."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def loads_jsonc(text: str) -> object:
    """Parse JSONC (line/block comments + trailing commas) strictly without regex fallbacks."""
    import json

    cleaned = strip_jsonc_trailing_commas(strip_jsonc_comments(text))
    return json.loads(cleaned)


def sanitize_dsh_permission_mode(raw: str) -> str:
    """Normalize DSH_PERMISSION_MODE to a fixed safe enum (never echoes arbitrary raw strings)."""
    val = str(raw or "").strip().lower()
    if not val:
        return "unset"
    if val == "danger-full-access":
        return "danger-full-access"
    if val in {"workspace-write", "read-only", "strict"}:
        return val
    return "custom_non_danger"


def has_rx_ace(acl_text: str, principal: str) -> bool:
    """Check for an effective ALLOW RX/F/M ACE matching principal name or SID.

    Ignores (DENY)/(N) lines AND (IO) Inherit-Only lines (which do not grant RX on the dir itself).
    """
    candidates = PRINCIPAL_SID_MAP.get(principal.lower(), (principal,))
    pats = [
        re.compile(re.escape(c) + r":[^\r\n]*\((?:[^()\r\n]*,)?(?:RX|F|M)(?:,[^()\r\n]*)?\)", re.I)
        for c in candidates
    ]
    for ln in acl_text.splitlines():
        s = ln.strip()
        if not s or DENY_ACE_RX.search(s) or INHERIT_ONLY_RX.search(s):
            continue
        if any(p.search(s) for p in pats):
            return True
    return False


def has_non_admin_write(acl_text: str) -> list[str]:
    """Detect ALLOW non-admin write/delete/DACL-modify/full-control ACEs using admin-allowlist default-deny.

    Catches EVERY non-admin principal (including named accounts like `HOST\\alice:(M)`, SIDs, and
    localized principal names) while ignoring (DENY)/(N) lines, built-in administrative principals,
    and inherit-only `CREATOR OWNER:(IO)`.
    """
    hits: list[str] = []
    for ln in acl_text.splitlines():
        s = ln.strip()
        if not s or DENY_ACE_RX.search(s):
            continue
        m = ACE_LINE_RX.search(s)
        if not m:
            continue
        principal_part, rights_part = m.group(1), m.group(2)
        p_up = principal_part.upper()
        if (
            "NT AUTHORITY\\SYSTEM" in p_up
            or "BUILTIN\\ADMINISTRATORS" in p_up
            or "TRUSTEDINSTALLER" in p_up
            or p_up.rstrip().endswith("S-1-5-18")
            or p_up.rstrip().endswith("S-1-5-32-544")
        ):
            continue
        if "CREATOR OWNER" in p_up and INHERIT_ONLY_RX.search(rights_part):
            continue
        if WRITE_TOKEN_IN_RIGHTS_RX.search(rights_part):
            hits.append(redact(s))
    return hits


def is_windows_appcontainer_token() -> bool | None:
    """Return True if current Windows process token is an AppContainer (TokenIsAppContainer=29)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import ctypes.wintypes as w

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = w.HANDLE
        advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        advapi32.OpenProcessToken.restype = w.BOOL
        advapi32.GetTokenInformation.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        advapi32.GetTokenInformation.restype = w.BOOL
        kernel32.CloseHandle.argtypes = [w.HANDLE]

        h_tok = w.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(h_tok)):
            return None
        try:
            is_ac = w.DWORD(0)
            needed = w.DWORD(0)
            if not advapi32.GetTokenInformation(h_tok, 29, ctypes.byref(is_ac), ctypes.sizeof(is_ac), ctypes.byref(needed)):
                return None
            return bool(is_ac.value)
        finally:
            kernel32.CloseHandle(h_tok)
    except Exception:
        return None


def is_windows_process_elevated() -> bool | None:
    """Return True if running elevated Administrator on Windows, False if non-admin, None on non-Windows."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.IsUserAnAdmin.argtypes = []
        shell32.IsUserAnAdmin.restype = ctypes.c_int
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return None


def get_current_process_user_sid() -> str | None:
    """Return current Windows process user SID string (e.g. S-1-5-21-...), or None on failure/non-Windows."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import ctypes.wintypes as w

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        kernel32.GetCurrentProcess.restype = w.HANDLE
        advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        advapi32.OpenProcessToken.restype = w.BOOL
        advapi32.GetTokenInformation.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        advapi32.GetTokenInformation.restype = w.BOOL
        advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
        advapi32.ConvertSidToStringSidW.restype = w.BOOL
        kernel32.CloseHandle.argtypes = [w.HANDLE]
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]

        TOKEN_QUERY = 0x0008
        TokenUser = 1
        h_tok = w.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(h_tok)):
            return None
        try:
            needed = w.DWORD(0)
            advapi32.GetTokenInformation(h_tok, TokenUser, None, 0, ctypes.byref(needed))
            if needed.value == 0:
                return None
            buf = ctypes.create_string_buffer(needed.value)
            if not advapi32.GetTokenInformation(h_tok, TokenUser, buf, needed.value, ctypes.byref(needed)):
                return None
            sid_ptr = ctypes.c_void_p.from_buffer(buf).value
            if not sid_ptr:
                return None
            sid_str_p = w.LPWSTR()
            if not advapi32.ConvertSidToStringSidW(sid_ptr, ctypes.byref(sid_str_p)):
                return None
            try:
                return str(sid_str_p.value)
            finally:
                kernel32.LocalFree(sid_str_p)
        finally:
            kernel32.CloseHandle(h_tok)
    except Exception:
        return None


def get_windows_path_owner_sid(path: Path) -> str | None:
    """Return NTFS owner SID string for `path` via GetNamedSecurityInfoW, or None on failure/non-Windows."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import ctypes.wintypes as w

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        advapi32.GetNamedSecurityInfoW.argtypes = [
            w.LPCWSTR,
            w.DWORD,
            w.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.GetNamedSecurityInfoW.restype = w.DWORD
        advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
        advapi32.ConvertSidToStringSidW.restype = w.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]

        SE_FILE_OBJECT = 1
        OWNER_SECURITY_INFORMATION = 0x00000001
        owner_sid = ctypes.c_void_p()
        sd_ptr = ctypes.c_void_p()
        rc = advapi32.GetNamedSecurityInfoW(
            str(path),
            SE_FILE_OBJECT,
            OWNER_SECURITY_INFORMATION,
            ctypes.byref(owner_sid),
            None,
            None,
            None,
            ctypes.byref(sd_ptr),
        )
        if rc != 0 or not owner_sid.value:
            return None
        try:
            sid_str_p = w.LPWSTR()
            if not advapi32.ConvertSidToStringSidW(owner_sid, ctypes.byref(sid_str_p)):
                return None
            try:
                return str(sid_str_p.value)
            finally:
                kernel32.LocalFree(sid_str_p)
        finally:
            if sd_ptr.value:
                kernel32.LocalFree(sd_ptr)
    except Exception:
        return None


def check_windows_write_dac(path: Path) -> bool | None:
    """Non-mutating probe: request WRITE_DAC (0x40000) handle on existing path and immediately close it.

    Returns True if WRITE_DAC was granted (non-admin can alter DACL!), False if denied (WinError 5),
    or None if non-Windows / path cannot be queried.
    """
    if os.name != "nt":
        return None
    try:
        import ctypes
        import ctypes.wintypes as w

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            w.LPCWSTR,
            w.DWORD,
            w.DWORD,
            ctypes.c_void_p,
            w.DWORD,
            w.DWORD,
            w.HANDLE,
        ]
        kernel32.CreateFileW.restype = w.HANDLE
        kernel32.CloseHandle.argtypes = [w.HANDLE]

        WRITE_DAC = 0x00040000
        FILE_SHARE_ALL = 0x00000007
        OPEN_EXISTING = 3
        FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
        INVALID_HANDLE_VALUE = w.HANDLE(-1).value

        h = kernel32.CreateFileW(
            str(path),
            WRITE_DAC,
            FILE_SHARE_ALL,
            None,
            OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS,
            None,
        )
        if h != INVALID_HANDLE_VALUE:
            kernel32.CloseHandle(h)
            return True
        err = ctypes.get_last_error()
        if err in (5, 1314):  # ERROR_ACCESS_DENIED / ERROR_PRIVILEGE_NOT_HELD
            return False
        return None
    except Exception:
        return None


def _load_isolated_user_env() -> dict[str, Any]:
    """Load optional JSON env store used in isolated test mode (HF_PROCESS_ENV_ONLY=1)."""
    env_file = os.environ.get("HF_USER_ENV_FILE", "").strip()
    if not env_file:
        return {}
    try:
        p = Path(env_file)
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def expand_windows_env_vars(value: str) -> str:
    """Expand %VAR% placeholders using isolated user env (if active) and process environment (case-insensitive)."""
    raw = str(value or "")
    if "%" not in raw:
        return raw
    lookup: dict[str, str] = {k.upper(): v for k, v in os.environ.items()}
    if os.environ.get("HF_PROCESS_ENV_ONLY") == "1":
        for k, v in _load_isolated_user_env().items():
            if v is not None:
                lookup[str(k).upper()] = str(v)

    def _repl(match: re.Match[str]) -> str:
        key = match.group(1).upper()
        return lookup.get(key, match.group(0))

    expanded = re.sub(r"%([^%]+)%", _repl, raw)
    if os.name == "nt" and "%" in expanded:
        expanded = os.path.expandvars(expanded)
    return expanded


def read_reg_env(scope: str, name: str, *, expand: bool = True) -> str:
    """Read a persisted Machine or User environment variable directly from Windows registry (zero write)."""
    if winreg is None:
        return ""
    hive = winreg.HKEY_LOCAL_MACHINE if scope == "Machine" else winreg.HKEY_CURRENT_USER
    sub = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment" if scope == "Machine" else r"Environment"
    try:
        with winreg.OpenKey(hive, sub) as k:
            val, _ = winreg.QueryValueEx(k, name)
            text = str(val)
            return expand_windows_env_vars(text) if expand else text
    except OSError:
        return ""


def read_effective_env(name: str) -> str:
    """Read fresh User-scope environment variable rather than only stale process os.environ.

    - Real Windows (HF_PROCESS_ENV_ONLY != '1'): checks HKCU\\Environment, then Machine registry,
      then process os.environ, expanding %VAR% placeholders.
    - Isolated test mode (HF_PROCESS_ENV_ONLY == '1'): checks optional HF_USER_ENV_FILE JSON store
      first, then process os.environ (never bleeds host HKCU\\Environment into tests), expanding %VAR%.
    """
    if os.environ.get("HF_PROCESS_ENV_ONLY") == "1":
        data = _load_isolated_user_env()
        if name in data:
            return "" if data[name] is None else expand_windows_env_vars(str(data[name]))
        return expand_windows_env_vars(os.environ.get(name, ""))
    if os.name == "nt":
        u_val = read_reg_env("User", name, expand=True)
        if u_val:
            return u_val
        m_val = read_reg_env("Machine", name, expand=True)
        if m_val:
            return m_val
    return expand_windows_env_vars(os.environ.get(name, ""))


def read_fresh_registry_path() -> str:
    """Build fresh expanded User + Machine PATH string (or isolated HF_USER_ENV_FILE Path in test mode)."""
    parts: list[str] = []
    if os.environ.get("HF_PROCESS_ENV_ONLY") == "1":
        data = _load_isolated_user_env()
        for key in ("Path", "PATH", "MachinePath"):
            val = data.get(key)
            if val:
                parts.append(expand_windows_env_vars(str(val)))
        return os.pathsep.join(p for p in parts if p)
    if os.name == "nt":
        u_path = read_reg_env("User", "Path", expand=True)
        m_path = read_reg_env("Machine", "Path", expand=True)
        for p in (u_path, m_path):
            if p:
                parts.append(p)
    return os.pathsep.join(parts)


def which_in_fresh_path(tool: str) -> tuple[str | None, bool]:
    """Locate a tool in process PATH first, then fresh User+Machine registry PATH.

    Returns `(resolved_path, found_only_in_registry_path)`.
    """
    proc_hit = shutil.which(tool)
    if proc_hit:
        return proc_hit, False
    reg_path = read_fresh_registry_path()
    if reg_path:
        reg_hit = shutil.which(tool, path=reg_path)
        if reg_hit:
            return reg_hit, True
    return None, False
