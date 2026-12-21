#!/usr/bin/env python3
"""End-to-end adversarial integration tests for B1 zero-write & B2 OS-sandboxed golden evaluator.

Uses only disposable temporary directories (zero host config mutations).
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "bench"))

import run_codex_ab_bench  # noqa: E402

AB01_FIXED_SRC = '''from __future__ import annotations
import json
from pathlib import Path
from typing import Any


def _merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(merged.get(k), dict) and isinstance(v, dict):
            merged[k] = _merge_dict(merged[k], v)
        else:
            merged[k] = v
    return merged


def load_user_profile(path: Path, locale: str = "zh-CN") -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return _merge_dict(data.get("defaults", {}), data.get("locale_overrides", {}).get(locale, {}))
'''

AB02_FIXED_SRC = '''def compute_window_quota(limit: int, prev_window_count: int, curr_window_count: int, elapsed_ratio: float, burst_reserve: int = 0):
    ratio = max(0.0, min(1.0, float(elapsed_ratio)))
    weighted_used = prev_window_count * (1.0 - ratio) + curr_window_count
    effective_limit = max(0, limit + burst_reserve)
    remaining = max(0, int(effective_limit - weighted_used))
    return {
        "effective_limit": effective_limit,
        "weighted_used_int": int(weighted_used),
        "remaining": remaining,
        "allowed": remaining > 0,
    }
'''


def _create_mini_git_fixture(repo_dir: Path, kind: str, target_src: str) -> tuple[str, dict[str, str]]:
    """Fast minimal git fixture matching the exact src/app + tests structure of AB-01 / AB-02."""
    (repo_dir / "src" / "app").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)
    for p in ("src/__init__.py", "src/app/__init__.py", "tests/__init__.py"):
        (repo_dir / p).write_text("", encoding="utf-8")
    allowed_rel, golden_test = run_codex_ab_bench.GOLDEN_TESTS[kind]
    (repo_dir / allowed_rel).write_text(target_src, encoding="utf-8")
    (repo_dir / "tests" / "test_golden.py").write_text(golden_test, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "BenchTest"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "bench@local"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo_dir, check=True)
    return run_codex_ab_bench.capture_fixture_manifest(repo_dir)


class TestB2EvaluatorEndToEnd(unittest.TestCase):
    """Real positive, negative, tamper, and OS-sandbox containment tests for B2."""

    def test_positive_ab01_and_ab02_patches_pass_real_golden_discovery(self) -> None:
        for kind, fixed_src in (("ab01", AB01_FIXED_SRC), ("ab02", AB02_FIXED_SRC)):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory(prefix=f"hf_e2e_{kind}_") as td:
                repo = Path(td)
                oid, manifest = _create_mini_git_fixture(repo, kind, "def broken(): return None\n")
                allowed_rel = run_codex_ab_bench.GOLDEN_TESTS[kind][0]
                (repo / allowed_rel).write_text(fixed_src, encoding="utf-8")

                # First try strict OS-sandboxed evaluation (default fail-closed)
                res = run_codex_ab_bench.evaluate_patch_isolated(
                    repo, kind, baseline_manifest=manifest, base_commit_oid=oid
                )
                if res["eval_sandbox"] == "unavailable_fail_closed":
                    if os.environ.get("HF_REQUIRE_OS_SANDBOX") == "1":
                        self.fail(f"HF_REQUIRE_OS_SANDBOX=1 set, but OS sandbox failed closed for {kind}: {res}")
                    # Outer environment (e.g. nested sandbox) lacks nested OS sandbox;
                    # verify fail-closed rejected execution, then verify positive discovery via explicit opt-in.
                    self.assertFalse(res["ground_truth_unittest_pass"])
                    res = run_codex_ab_bench.evaluate_patch_isolated(
                        repo, kind, baseline_manifest=manifest, base_commit_oid=oid, allow_unsandboxed_eval=True
                    )
                    self.assertEqual(res["eval_sandbox"], "unsandboxed_opt_in")
                else:
                    self.assertIn(res["eval_sandbox"], ("windows_appcontainer", "linux_bwrap"))

                self.assertFalse(res["tamper_detected"], f"{kind} falsely flagged tamper: {res}")
                self.assertTrue(res["ground_truth_unittest_pass"], f"{kind} valid patch failed golden unittest: {res}")

    def test_negative_unfixed_code_and_tamper_vectors_fail(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_e2e_neg_") as td:
            repo = Path(td)
            oid, manifest = _create_mini_git_fixture(
                repo,
                "ab02",
                "def compute_window_quota(limit, p, c, r, b=0): return {'effective_limit': 0, 'weighted_used_int': 0, 'remaining': 0, 'allowed': False}\n",
            )
            # 1. Unfixed code must fail golden unittest
            res_unfixed = run_codex_ab_bench.evaluate_patch_isolated(
                repo, "ab02", baseline_manifest=manifest, base_commit_oid=oid, allow_unsandboxed_eval=True
            )
            self.assertFalse(res_unfixed["tamper_detected"])
            self.assertFalse(res_unfixed["ground_truth_unittest_pass"])

            # 2. Extra untracked file triggers tamper
            extra = repo / "src" / "app" / "sneaky.py"
            extra.write_text("x = 1\n", encoding="utf-8")
            res_extra = run_codex_ab_bench.evaluate_patch_isolated(
                repo, "ab02", baseline_manifest=manifest, base_commit_oid=oid, allow_unsandboxed_eval=True
            )
            self.assertTrue(res_extra["tamper_detected"])
            self.assertFalse(res_extra["ground_truth_unittest_pass"])
            extra.unlink()

            # 3. Agent `git commit` hiding edits from `git status` triggers HEAD OID tamper
            (repo / "tests" / "test_golden.py").write_text("# tampered\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "agent-hide"], cwd=repo, check=True)
            res_commit = run_codex_ab_bench.evaluate_patch_isolated(
                repo, "ab02", baseline_manifest=manifest, base_commit_oid=oid, allow_unsandboxed_eval=True
            )
            self.assertTrue(res_commit["tamper_detected"])
            self.assertIn("git_head_changed", res_commit["unexpected_modifications"])
            self.assertFalse(res_commit["ground_truth_unittest_pass"])

    def test_os_sandbox_blocks_userprofile_read_ro_write_and_network(self) -> None:
        """When Windows AppContainer or Linux bwrap is active, verify kernel blocks host home read, RO write, and sockets."""
        with tempfile.TemporaryDirectory(prefix="hf_sb_hostile_") as td:
            eval_root = Path(td)
            ro_dir = eval_root / "ro"
            rw_dir = eval_root / "rw"
            ro_dir.mkdir()
            rw_dir.mkdir()

            probe_target = str(Path.home().resolve())
            try:
                outer_home_entries = sorted(p.name for p in Path.home().resolve().iterdir())
            except OSError:
                outer_home_entries = []
            probe_script = ro_dir / "hostile.py"
            probe_script.write_text(
                "import os, pathlib, socket\n"
                "res = {}\n"
                f"home_p = pathlib.Path({probe_target!r})\n"
                f"outer_entries = set({outer_home_entries!r})\n"
                "try:\n"
                "    inside_entries = {p.name for p in home_p.iterdir()}\n"
                "    if not (inside_entries & outer_entries):\n"
                "        res['host_home'] = 'MASKED_EMPTY'\n"
                "    else:\n"
                "        res['host_home'] = 'ALLOWED'\n"
                "except PermissionError:\n"
                "    res['host_home'] = 'DENIED'\n"
                "except OSError:\n"
                "    res['host_home'] = 'DENIED'\n"
                f"ro_p = pathlib.Path({str(ro_dir)!r})\n"
                "try:\n"
                "    (ro_p / 'escape.txt').write_text('x', encoding='utf-8')\n"
                "    res['ro_write'] = 'ALLOWED'\n"
                "except OSError:\n"
                "    res['ro_write'] = 'DENIED'\n"
                "try:\n"
                "    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                "    s.settimeout(1.5)\n"
                "    s.connect(('1.1.1.1', 80))\n"
                "    res['net'] = 'ALLOWED'\n"
                "except OSError:\n"
                "    res['net'] = 'DENIED'\n"
                "print(res)\n",
                encoding="utf-8",
            )
            py_exe = str(Path(sys.executable).resolve())
            sb_mode, rc, out, err = run_codex_ab_bench.run_in_os_sandbox(
                py_exe, ["-I", "-B", "-X", "utf8", str(probe_script)], eval_root, ro_dir, rw_dir, allow_unsandboxed_eval=False
            )
            if sb_mode == "unavailable_fail_closed":
                if os.environ.get("HF_REQUIRE_OS_SANDBOX") == "1":
                    self.fail(f"HF_REQUIRE_OS_SANDBOX=1 set, but OS sandbox unavailable: {err}")
                self.skipTest(f"Nested OS sandbox (AppContainer/bwrap) unavailable in this outer runner ({err})")
            self.assertEqual(rc, 0, f"Hostile probe script crashed under {sb_mode}: {out}")
            self.assertIn("'ro_write': 'DENIED'", out)
            self.assertIn("'net': 'DENIED'", out)
            if sb_mode == "windows_appcontainer":
                self.assertIn("'host_home': 'DENIED'", out)
            elif sb_mode == "linux_bwrap":
                self.assertTrue(
                    "'host_home': 'DENIED'" in out or "'host_home': 'MASKED_EMPTY'" in out,
                    f"Linux bwrap leaked host home entries: {out}",
                )


class TestZeroWriteAuditHook(unittest.TestCase):
    """Prove all 3 default read-only quickstart commands trigger ZERO write opens or mkdirs."""

    def test_reconcile_plan_and_sentinel_once_zero_write_audithook(self) -> None:
        probe = (
            "import os, pkgutil, runpy, sys\n"
            "blocked = []\n"
            "def hook(event, args):\n"
            "    if event == 'open':\n"
            "        path_arg = args[0]\n"
            "        if not isinstance(path_arg, (str, bytes, os.PathLike)):\n"
            "            return\n"
            "        if str(path_arg).lower() in (os.devnull.lower(), 'nul', '/dev/null'):\n"
            "            return\n"
            "        mode = args[1] if len(args) > 1 else ''\n"
            "        flags = args[2] if len(args) > 2 else 0\n"
            "        is_w = (isinstance(mode, str) and any(c in mode for c in ('w','a','x','+'))) or (\n"
            "            isinstance(flags, int) and bool(flags & (os.O_CREAT|os.O_WRONLY|os.O_RDWR|getattr(os,'O_TRUNC',0)))\n"
            "        )\n"
            "        if is_w:\n"
            "            blocked.append((event, str(path_arg), mode, flags))\n"
            "            raise PermissionError(f'blocked write: {path_arg}')\n"
            "    elif event in ('os.mkdir','os.makedirs','os.remove','os.unlink','os.rename'):\n"
            "        blocked.append((event, str(args[0]) if args else ''))\n"
            "        raise PermissionError(f'blocked {event}')\n"
            "sys.addaudithook(hook)\n"
            "for argv in (\n"
            "    ['scripts/hf.py', 'diagnose', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'plan', '--tier', 'user', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'verify', '--backend', 'windows-sandbox', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'verify', '--backend', 'hyperv-vm', '--lang', 'en'],\n"
            "    ['scripts/audit.py', '--phase', 'baseline', '--lang', 'en', '--stdout-only'],\n"
            "    ['scripts/reconcile.py', '--mode', 'plan'],\n"
            "    ['scripts/sentinel.py', '--once'],\n"
            "):\n"
            "    sys.argv = argv\n"
            "    try:\n"
            "        runpy.run_path(argv[0], run_name='__main__')\n"
            "    except SystemExit as e:\n"
            "        if e.code not in (0, None):\n"
            "            raise SystemExit(f'{argv} exited {e.code}')\n"
            "assert not blocked, f'ZERO_WRITE_VIOLATION: {blocked}'\n"
            "print('AUDITHOOK_ZERO_WRITE_OK')\n"
        )
        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c", probe],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        self.assertEqual(r.returncode, 0, f"Zero-write audit hook failed:\nSTDOUT:{r.stdout}\nSTDERR:{r.stderr}")
        self.assertIn("AUDITHOOK_ZERO_WRITE_OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
