#!/usr/bin/env python3
"""Parallel HTTP Range pre-warmer for Antigravity SSH remote server & pinned plugin binaries in WSL2.

Solves single-stream `storage.googleapis.com` throttling (~0.09 MiB/s) that causes:
  1. `CONNECTION_FAILED: Timed out connecting to <wsl-host>` after Antigravity Desktop updates
     (while `install.lock.d` is held by a slow single-stream `curl` fetching ~230 MiB).
  2. Infinite Marketplace spinner / `context canceled` when `plugin_binaries.go` downloads
     pinned `binaries.json` CLIs (e.g., `gdrive`, `gdocs`, ~40 MiB each) into `plugin_bin/`.

Strictly stdlib-only; verifies exact Content-Length, ELF x86_64/arm64 header, and pinned SHA-256.

Examples:
  python -X utf8 scripts/wsl_agy_prewarm.py --distro Ubuntu --user dev --mode server
  python -X utf8 scripts/wsl_agy_prewarm.py --distro Ubuntu --user dev --mode plugins
  python -X utf8 scripts/wsl_agy_prewarm.py --distro Ubuntu --user dev --mode all
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path


def detect_local_agy_server(arch: str = "x64") -> tuple[str, str]:
    """Extract current Antigravity version & official linux server URL from local app.asar.

    Supports both legacy hardcoded URLs (<=2.38.x) and dynamic updater `/releases`
    resolution (>=2.40.x / 2.42.x).
    """
    local_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    asar = None
    for folder in ("Antigravity", "antigravity"):
        cand = local_app / "Programs" / folder / "resources" / "app.asar"
        if cand.is_file():
            asar = cand
            break
    if asar is None:
        raise SystemExit(
            f"Antigravity app.asar not found under {local_app / 'Programs'}; "
            "pass --version and --server-url explicitly."
        )
    raw = asar.read_bytes()

    # Path 1: legacy embedded full GCS URL (e.g. Antigravity 2.38.x)
    m_legacy = re.search(
        rf"https://storage\.googleapis\.com/antigravity-public/antigravity-hub/([0-9]+\.[0-9]+\.[0-9]+)-[0-9]+/unsigned/language_server-linux-{re.escape(arch)}".encode("ascii"),
        raw,
    )
    if m_legacy:
        return m_legacy.group(1).decode("ascii"), m_legacy.group(0).decode("ascii")

    # Path 2: dynamic resolution via package.json version + DEFAULT_UPDATER_BASE_URL/releases (>=2.40.x / 2.42.x)
    m_ver = re.search(
        rb'"name"\s*:\s*"antigravity"[^\}]{0,500}"version"\s*:\s*"([0-9]+\.[0-9]+\.[0-9]+)"',
        raw,
    )
    m_upd = re.search(rb"DEFAULT_UPDATER_BASE_URL\s*=\s*['\"]([^'\"]+)['\"]", raw)
    m_pub = re.search(rb"PUBLIC_ARTIFACT_BASE_URL\s*=\s*['\"]([^'\"]+)['\"]", raw)
    if not m_ver or not m_upd:
        raise SystemExit(
            "Could not extract version or DEFAULT_UPDATER_BASE_URL from app.asar; "
            "pass --version and --server-url explicitly."
        )
    ver = m_ver.group(1).decode("ascii")
    upd_base = m_upd.group(1).decode("ascii").rstrip("/")
    pub_base = (
        m_pub.group(1).decode("ascii").rstrip("/")
        if m_pub
        else "https://storage.googleapis.com/antigravity-public"
    )
    with urllib.request.urlopen(f"{upd_base}/releases", timeout=20) as resp:
        releases = json.loads(resp.read().decode("utf-8"))
    hit = next((r for r in releases if r.get("version") == ver and r.get("execution_id")), None)
    if not hit:
        raise SystemExit(f"Release {ver} not found at {upd_base}/releases")
    url = f"{pub_base}/antigravity-hub/{ver}-{hit['execution_id']}/unsigned/language_server-linux-{arch}"
    return ver, url


def parallel_download(url: str, out_file: Path, workers: int = 20, expected_sha256: str = "") -> str:
    req_h = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req_h, timeout=20) as resp:
        total = int(resp.headers["Content-Length"])
    chunk = 2 * 1024 * 1024
    tasks = [(pos, min(pos + chunk - 1, total - 1)) for pos in range(0, total, chunk)]

    def fetch(se: tuple[int, int]) -> tuple[int, bytes]:
        s, e = se
        want = e - s + 1
        for attempt in range(1, 6):
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={s}-{e}"})
                with urllib.request.urlopen(req, timeout=45) as r:
                    data = r.read()
                    if len(data) == want:
                        return s, data
            except Exception:
                if attempt == 5:
                    raise
                time.sleep(attempt)
        raise AssertionError("unreachable")

    t0 = time.perf_counter()
    with out_file.open("wb") as f:
        f.truncate(total)
    with out_file.open("r+b") as f:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            for s, data in ex.map(fetch, tasks):
                f.seek(s)
                f.write(data)
    el = time.perf_counter() - t0
    head = out_file.read_bytes()[:20]
    if list(head[:6]) != [127, 69, 76, 70, 2, 1]:
        raise SystemExit("Downloaded binary failed 64-bit ELF magic verification.")
    h = hashlib.sha256()
    with out_file.open("rb") as f:
        for blk in iter(lambda: f.read(1048576), b""):
            h.update(blk)
    sha = h.hexdigest()
    if expected_sha256 and sha.lower() != expected_sha256.lower():
        raise SystemExit(f"SHA-256 mismatch: got {sha}, expected {expected_sha256}")
    print(f"DOWNLOADED {out_file.name}: {total/1048576:.1f} MiB in {el:.1f}s ({total/1048576/el:.2f} MiB/s) sha256={sha}", flush=True)
    return sha


def _run_wsl(distro: str, user: str, argv: list[str], *, input_bytes: bytes | None = None, stdin_file=None, check: bool = True) -> tuple[int, str, str]:
    """Run wsl.exe capturing raw bytes so UTF-16LE WSL stderr warnings never crash UTF-8 text decoders."""
    kwargs = {"capture_output": True, "check": check}
    if stdin_file is not None:
        kwargs["stdin"] = stdin_file
    elif input_bytes is not None:
        kwargs["input"] = input_bytes
    p = subprocess.run(["wsl.exe", "-d", distro, "-u", user, "--", *argv], **kwargs)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-16le", errors="replace") if b"\x00" in p.stderr else p.stderr.decode("utf-8", errors="replace")
    return p.returncode, out, err


def prewarm_server(distro: str, user: str, version: str, url: str, workers: int) -> None:
    req_h = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req_h, timeout=20) as resp:
        expected_size = int(resp.headers["Content-Length"])
    _, chk_out, _ = _run_wsl(
        distro, user,
        ["bash", "-lc", f"stat -c %s ~/.antigravity-hub-server/bin/{version}-x64/language_server 2>/dev/null || echo 0"],
        check=False,
    )
    cur_size = int((chk_out.strip() or "0").splitlines()[-1])
    if cur_size == expected_size:
        print(f"SKIP server {version}: already installed with exact size ({expected_size} B)", flush=True)
        return
    with tempfile.TemporaryDirectory(prefix="agy_prewarm_") as td:
        tmp_bin = Path(td) / f"language_server-{version}"
        parallel_download(url, tmp_bin, workers=workers)
        cleanup = (
            "pkill -f 'language_server-linux-x64' 2>/dev/null || true\n"
            f"rm -f ~/.antigravity-hub-server/bin/{version}-x64/.partial.* 2>/dev/null || true\n"
            "if [ -d ~/.antigravity-hub-server/install.lock.d ]; then\n"
            "  rm -f ~/.antigravity-hub-server/install.lock.d/pid 2>/dev/null || true\n"
            "  rmdir ~/.antigravity-hub-server/install.lock.d 2>/dev/null || true\n"
            "fi\n"
            f"mkdir -p ~/.antigravity-hub-server/bin/{version}-x64\n"
        )
        _run_wsl(distro, user, ["bash", "-s"], input_bytes=cleanup.encode())
        install = (
            f"cat > ~/.antigravity-hub-server/bin/{version}-x64/.staged && "
            f"chmod 755 ~/.antigravity-hub-server/bin/{version}-x64/.staged && "
            f"mv -f ~/.antigravity-hub-server/bin/{version}-x64/.staged ~/.antigravity-hub-server/bin/{version}-x64/language_server && "
            f"ls -lh ~/.antigravity-hub-server/bin/{version}-x64/language_server"
        )
        with tmp_bin.open("rb") as f:
            _, out, _ = _run_wsl(distro, user, ["bash", "-c", install], stdin_file=f)
        print("SERVER_PREWARMED:", out.strip(), flush=True)


def prewarm_plugins(distro: str, user: str, workers: int) -> None:
    probe_py = (
        "import glob, json, pathlib\n"
        "out = []\n"
        "for p in sorted(glob.glob(str(pathlib.Path.home() / '.gemini/config/plugins/*/binaries.json'))):\n"
        "    doc = json.loads(pathlib.Path(p).read_text())\n"
        "    plugin = pathlib.Path(p).parent.name\n"
        "    for cli, plats in (doc.get('binaries') or {}).items():\n"
        "        if 'linux_amd64' in plats:\n"
        "            out.append({'plugin': plugin, 'cli': cli, **plats['linux_amd64']})\n"
        "print(json.dumps(out))\n"
    )
    _, probe_out, _ = _run_wsl(distro, user, ["python3", "-"], input_bytes=probe_py.encode("utf-8"))
    items = json.loads(probe_out.strip() or "[]")
    if not items:
        print("NO_REMOTE_PLUGIN_BINARIES_FOUND")
        return
    with tempfile.TemporaryDirectory(prefix="agy_plug_") as td:
        for it in items:
            plugin, cli, url, sha = it["plugin"], it["cli"], it["url"], it["sha256"]
            _, chk_out, _ = _run_wsl(
                distro, user,
                ["bash", "-lc", f"sha256sum ~/.gemini/antigravity/plugin_bin/{plugin}/{cli} 2>/dev/null || true"],
                check=False,
            )
            if sha.lower() in chk_out.lower():
                print(f"SKIP {plugin}/{cli}: already verified on disk ({sha[:12]}...)")
                continue
            tmp_bin = Path(td) / f"{plugin}-{cli}"
            parallel_download(url, tmp_bin, workers=workers, expected_sha256=sha)
            inst = (
                f"mkdir -p ~/.gemini/antigravity/plugin_bin/{plugin} && "
                f"cat > ~/.gemini/antigravity/plugin_bin/{plugin}/.staged && "
                f"chmod 755 ~/.gemini/antigravity/plugin_bin/{plugin}/.staged && "
                f"mv -f ~/.gemini/antigravity/plugin_bin/{plugin}/.staged ~/.gemini/antigravity/plugin_bin/{plugin}/{cli} && "
                f"~/.gemini/antigravity/plugin_bin/{plugin}/{cli} --version"
            )
            with tmp_bin.open("rb") as f:
                _, res_out, _ = _run_wsl(distro, user, ["bash", "-c", inst], stdin_file=f)
            print(f"PLUGIN_PREWARMED {plugin}/{cli}: {res_out.strip()}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Parallel pre-warmer for Antigravity SSH server & plugin binaries in WSL2")
    ap.add_argument("--distro", default="Ubuntu")
    ap.add_argument("--user", default="dev")
    ap.add_argument("--mode", choices=["server", "plugins", "all"], default="all")
    ap.add_argument("--version", default="", help="Override Antigravity version (auto-detected from app.asar if omitted)")
    ap.add_argument("--server-url", default="", help="Override official language_server-linux-x64 URL")
    ap.add_argument("--workers", type=int, default=20)
    args = ap.parse_args()

    if args.mode in ("server", "all"):
        ver, url = (args.version, args.server_url) if (args.version and args.server_url) else detect_local_agy_server()
        prewarm_server(args.distro, args.user, ver, url, args.workers)
    if args.mode in ("plugins", "all"):
        prewarm_plugins(args.distro, args.user, args.workers)


if __name__ == "__main__":
    main()
