#!/usr/bin/env python3
"""End-to-end adversarial integration tests for B1 zero-write & B2 OS-sandboxed golden evaluator.

Uses only disposable temporary directories (zero host config mutations).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "bench"))

import audit  # noqa: E402
import hf  # noqa: E402
import run_codex_ab_bench  # noqa: E402
import usage_baseline  # noqa: E402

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


class TestPlanConvergenceAndRollback(unittest.TestCase):
    """Execute actual `apply_cmd` and `rollback` strings from `hf.py plan --json` across 4 real scenarios."""

    @staticmethod
    def _find_ps_exe() -> str | None:
        return shutil.which("pwsh") or shutil.which("powershell")

    @staticmethod
    def _make_stub_bin(stub_dir: Path, tools: list[str]) -> None:
        stub_dir.mkdir(parents=True, exist_ok=True)
        is_win = os.name == "nt"
        for t in tools:
            if is_win:
                (stub_dir / f"{t}.cmd").write_text(f"@echo {t} 1.0.0\r\n", encoding="ascii")
            else:
                p = stub_dir / t
                p.write_text(f"#!/bin/sh\necho '{t} 1.0.0'\n", encoding="utf-8")
                p.chmod(0o755)

        # Install a working `winget` stub that installs/uninstalls rg, fd, uv shims into stub_dir
        if is_win:
            winget_cmd = (
                "@echo off\r\n"
                "setlocal enabledelayedexpansion\r\n"
                "set ACTION=%1\r\n"
                "set PKG=\r\n"
                ":loop\r\n"
                "if \"%~1\"==\"\" goto done\r\n"
                "if /I \"%~1\"==\"--id\" (\r\n"
                "  set PKG=%~2\r\n"
                "  shift\r\n"
                ")\r\n"
                "shift\r\n"
                "goto loop\r\n"
                ":done\r\n"
                "set TOOL=\r\n"
                "if /I \"%PKG%\"==\"BurntSushi.ripgrep.MSVC\" set TOOL=rg\r\n"
                "if /I \"%PKG%\"==\"sharkdp.fd\" set TOOL=fd\r\n"
                "if /I \"%PKG%\"==\"astral-sh.uv\" set TOOL=uv\r\n"
                "if \"%TOOL%\"==\"\" exit /b 0\r\n"
                "if /I \"%ACTION%\"==\"install\" (\r\n"
                "  echo @echo %TOOL% 1.0.0>\"%~dp0%TOOL%.cmd\"\r\n"
                "  exit /b 0\r\n"
                ")\r\n"
                "if /I \"%ACTION%\"==\"uninstall\" (\r\n"
                "  if exist \"%~dp0%TOOL%.cmd\" del /q \"%~dp0%TOOL%.cmd\"\r\n"
                "  exit /b 0\r\n"
                ")\r\n"
                "exit /b 0\r\n"
            )
            (stub_dir / "winget.cmd").write_text(winget_cmd, encoding="ascii")
        else:
            winget_sh = (
                "#!/bin/sh\n"
                "ACTION=\"$1\"; shift\n"
                "PKG=\"\"\n"
                "while [ $# -gt 0 ]; do\n"
                "  if [ \"$1\" = \"--id\" ]; then PKG=\"$2\"; shift 2; else shift; fi\n"
                "done\n"
                "TOOL=\"\"\n"
                "case \"$PKG\" in\n"
                "  BurntSushi.ripgrep.MSVC) TOOL=rg ;;\n"
                "  sharkdp.fd) TOOL=fd ;;\n"
                "  astral-sh.uv) TOOL=uv ;;\n"
                "esac\n"
                "[ -z \"$TOOL\" ] && exit 0\n"
                "DIR=\"$(dirname \"$0\")\"\n"
                "if [ \"$ACTION\" = \"install\" ]; then\n"
                "  printf '#!/bin/sh\\necho \"%s 1.0.0\"\\n' \"$TOOL\" > \"$DIR/$TOOL\"\n"
                "  chmod +x \"$DIR/$TOOL\"\n"
                "elif [ \"$ACTION\" = \"uninstall\" ]; then\n"
                "  rm -f \"$DIR/$TOOL\"\n"
                "fi\n"
                "exit 0\n"
            )
            wp = stub_dir / "winget"
            wp.write_text(winget_sh, encoding="utf-8")
            wp.chmod(0o755)

    def _run_plan_apply_rollback_driver(
        self,
        *,
        ps_exe: str,
        root: Path,
        fake_home: Path,
        stub_dir: Path,
        git_cfg: Path,
        target_repo: Path,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, object]:
        """Run hf.py plan --json -> Invoke-Expression apply_cmd -> re-plan -> Invoke-Expression rollback -> re-plan in ONE PS session."""
        # Keep system essentials on PATH (python, git, ps) while ensuring ONLY stub_dir supplies rg/fd/uv/winget
        keep_dirs: list[str] = [str(stub_dir)]
        for exe in (sys.executable, shutil.which("git"), ps_exe):
            if exe:
                d = str(Path(exe).resolve().parent)
                if d not in keep_dirs:
                    keep_dirs.append(d)
        if os.name == "nt":
            sys32 = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
            if sys32 not in keep_dirs:
                keep_dirs.append(sys32)
        else:
            for d in ("/usr/bin", "/bin"):
                if d not in keep_dirs:
                    keep_dirs.append(d)

        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR")
        }
        (fake_home / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
        (fake_home / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
        env["PATH"] = os.pathsep.join(keep_dirs)
        env["HOME"] = str(fake_home)
        env["USERPROFILE"] = str(fake_home)
        env["APPDATA"] = str(fake_home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(fake_home / "AppData" / "Local")
        env["GIT_CONFIG_GLOBAL"] = str(git_cfg)
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["HF_PROCESS_ENV_ONLY"] = "1"  # Never touch host HKCU\Environment during tests
        if extra_env:
            env.update(extra_env)

        py_exe = str(Path(sys.executable).resolve()).replace("'", "''")
        tr_str = str(target_repo).replace("'", "''")
        res_file = root / "driver_result.json"
        res_str = str(res_file).replace("'", "''")
        rg_path_str = str(fake_home / ".ripgreprc").replace("'", "''")

        driver_ps1 = root / "run_driver.ps1"
        driver_ps1.write_text(
            "\n".join([
                "$ErrorActionPreference = 'Stop'",
                f"$py = '{py_exe}'",
                f"$tr = '{tr_str}'",
                f"$rgFile = '{rg_path_str}'",
                "$beforePlan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                "$beforeGit = (git config --global --list 2>$null) -join \"`n\"",
                "foreach ($it in @($beforePlan.items)) {",
                "  Invoke-Expression $it.apply_cmd",
                "}",
                "$afterPlan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                "$midRg = if (Test-Path -LiteralPath $rgFile) { [System.IO.File]::ReadAllText($rgFile, [System.Text.Encoding]::UTF8) } else { $null }",
                "$midGit = (git config --global --list 2>$null) -join \"`n\"",
                "foreach ($it in @($beforePlan.items)) {",
                "  Invoke-Expression $it.rollback",
                "}",
                "$rbPlan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                "$rbGit = (git config --global --list 2>$null) -join \"`n\"",
                "$rbRg = if (Test-Path -LiteralPath $rgFile) { [System.IO.File]::ReadAllText($rgFile, [System.Text.Encoding]::UTF8) } else { $null }",
                "$rbEnv = @{",
                "  PYTHONUTF8 = [Environment]::GetEnvironmentVariable('PYTHONUTF8','Process')",
                "  PYTHONIOENCODING = [Environment]::GetEnvironmentVariable('PYTHONIOENCODING','Process')",
                "  RIPGREP_CONFIG_PATH = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','Process')",
                "  UV_CACHE_DIR = [Environment]::GetEnvironmentVariable('UV_CACHE_DIR','Process')",
                "}",
                "$out = @{",
                "  before_count = $beforePlan.item_count",
                "  before_ids = @($beforePlan.items | ForEach-Object { $_.id })",
                "  after_count = $afterPlan.item_count",
                "  after_ids = @($afterPlan.items | ForEach-Object { $_.id })",
                "  rb_count = $rbPlan.item_count",
                "  rb_ids = @($rbPlan.items | ForEach-Object { $_.id })",
                "  before_git = $beforeGit",
                "  mid_git = $midGit",
                "  rb_git = $rbGit",
                "  mid_rg = $midRg",
                "  rb_rg = $rbRg",
                "  rb_env = $rbEnv",
                "}",
                f"[System.IO.File]::WriteAllText('{res_str}', ($out | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))",
            ]),
            encoding="utf-8",
        )
        p = subprocess.run(
            [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(driver_ps1)],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        self.assertEqual(p.returncode, 0, f"Driver failed (rc={p.returncode}):\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
        return json.loads(res_file.read_text(encoding="utf-8"))

    def test_plan_json_direct_apply_and_rollback_all_four_scenarios(self) -> None:
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available to run PowerShell plan commands")

        # Scenario 1: Clean baseline (no .ripgreprc, empty git config, target_repo missing AGENTS.md + has GEMINI.md)
        with tempfile.TemporaryDirectory(prefix="hf_conv_clean_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            (target_repo / "GEMINI.md").write_text("# Duplicate\n", encoding="utf-8")
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe, root=root, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, target_repo=target_repo
            )
            self.assertTrue({"step2_search", "step3_encoding_git", "step4_uv_rules"}.issubset(set(res["before_ids"])))
            self.assertEqual(res["after_count"], 0, f"Clean scenario failed to converge: {res}")
            self.assertEqual(res["rb_count"], res["before_count"], f"before={res['before_ids']} rb={res['rb_ids']} rb_rg={res['rb_rg']!r} rb_git={res['rb_git']!r} rb_env={res['rb_env']}")
            self.assertEqual(res["rb_git"], res["before_git"])
            self.assertIsNone(res["rb_rg"])
            self.assertFalse((fake_home / ".wslconfig").exists(), "Rollback did not remove newly created .wslconfig")
            self.assertFalse((target_repo / "AGENTS.md").exists())
            self.assertEqual((target_repo / "GEMINI.md").read_text(encoding="utf-8"), "# Duplicate\n")
            for k in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR"):
                self.assertIsNone(res["rb_env"][k], f"Session env {k} was not cleared on rollback")
            self.assertEqual(list(fake_home.glob(".hf-*")), [], "Leftover state files after rollback")

        # Scenario 2: Existing custom .ripgreprc (must back up, append ONLY missing options, and restore byte-for-byte!)
        with tempfile.TemporaryDirectory(prefix="hf_conv_custom_rg_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            (target_repo / "AGENTS.md").write_text("# My rules\n1. Facts first.\n", encoding="utf-8")
            custom_rg = "# User custom ripgrep config\n--hidden\n--glob=!build/*\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(custom_rg.encode("utf-8"))
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe, root=root, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, target_repo=target_repo
            )
            self.assertIn("step2_search", res["before_ids"])
            self.assertEqual(res["after_count"], 0)
            # Mid-state MUST keep user custom lines AND append missing options
            self.assertIn("--hidden", str(res["mid_rg"]))
            self.assertIn("--glob=!build/*", str(res["mid_rg"]))
            self.assertIn("--max-columns=150", str(res["mid_rg"]))
            # Rollback MUST restore byte-for-byte identical original .ripgreprc and clear $env:RIPGREP_CONFIG_PATH
            self.assertEqual(rg_file.read_bytes(), custom_rg.encode("utf-8"))
            self.assertIsNone(res["rb_env"]["RIPGREP_CONFIG_PATH"])
            self.assertFalse((fake_home / ".ripgreprc.hf-bak").exists())

        # Scenario 3: Compliant .ripgreprc (--max-columns=200) already present, ONLY `fd` missing (winget stub installs & uninstalls fd!)
        with tempfile.TemporaryDirectory(prefix="hf_conv_missing_fd_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            (target_repo / "AGENTS.md").write_text("# My rules\n1. Facts first.\n", encoding="utf-8")
            compliant_rg = "--max-columns=200\n--smart-case\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(compliant_rg.encode("utf-8"))
            self._make_stub_bin(stub_dir, ["rg", "uv"])  # fd intentionally missing!

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe, root=root, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, target_repo=target_repo
            )
            self.assertIn("step2_search", res["before_ids"])
            self.assertEqual(res["after_count"], 0, f"winget fd stub did not converge to 0: {res}")
            # Compliant .ripgreprc MUST NEVER have been modified during apply OR deleted during rollback!
            self.assertEqual(res["mid_rg"], compliant_rg)
            self.assertEqual(rg_file.read_bytes(), compliant_rg.encode("utf-8"))
            self.assertEqual(res["rb_count"], res["before_count"], f"before={res['before_ids']} rb={res['rb_ids']} rb_rg={res['rb_rg']!r} rb_git={res['rb_git']!r} rb_env={res['rb_env']}")
            fd_stub = stub_dir / ("fd.cmd" if os.name == "nt" else "fd")
            self.assertFalse(fd_stub.exists(), "Rollback did not uninstall winget-installed fd stub")

        # Scenario 4: Git keys already have pre-existing values + pre-existing PYTHONIOENCODING=gbk
        with tempfile.TemporaryDirectory(prefix="hf_conv_git_vals_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text(
                "[user]\n\tname = Alice\n[core]\n\tlongpaths = true\n\tquotepath = true\n\tuntrackedCache = false\n",
                encoding="utf-8",
            )
            (target_repo / "AGENTS.md").write_text("# My rules\n1. Facts first.\n", encoding="utf-8")
            (fake_home / ".ripgreprc").write_text("--max-columns=150\n", encoding="utf-8")
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe,
                root=root,
                fake_home=fake_home,
                stub_dir=stub_dir,
                git_cfg=git_cfg,
                target_repo=target_repo,
                extra_env={"PYTHONIOENCODING": "gbk"},
            )
            self.assertIn("step3_encoding_git", res["before_ids"])
            self.assertEqual(res["after_count"], 0)
            self.assertIn("core.fscache=true", str(res["mid_git"]))
            self.assertIn("core.quotepath=false", str(res["mid_git"]))
            # Rollback MUST restore exact original git config (keep longpaths=true & user.name=Alice, restore quotepath=true & untrackedCache=false, unset fscache)
            self.assertEqual(sorted(str(res["rb_git"]).splitlines()), sorted(str(res["before_git"]).splitlines()))
            self.assertNotIn("core.fscache=", str(res["rb_git"]))
            self.assertIsNone(res["rb_env"]["PYTHONUTF8"])
            self.assertEqual(res["rb_env"]["PYTHONIOENCODING"], "gbk")

            # Missing baseline in audit.run_step() must fail with clean SystemExit, not unhandled FileNotFoundError
            with self.assertRaises(SystemExit) as cm:
                audit.run_step(REPO_ROOT, "step2_search", root / "does_not_exist.json", "en")
            self.assertIn("Baseline file not found", str(cm.exception))


class TestUsageBaselineE2E(unittest.TestCase):
    """Verify read-only CC Switch telemetry aggregation, WAL zero-side-effect reads, date-split pricing, and Codex image exclusion."""

    @staticmethod
    def _create_sample_db(db_path: Path, *, wal_mode: bool = False, keep_open_wal: bool = False):
        import sqlite3

        con = sqlite3.connect(db_path)
        if wal_mode:
            con.execute("PRAGMA journal_mode=WAL")
        con.execute(
            """
            CREATE TABLE proxy_request_logs (
                request_id TEXT, app_type TEXT, model TEXT, request_model TEXT,
                input_token_semantics INTEGER, data_source TEXT, cost_multiplier REAL,
                session_id TEXT, latency_ms INTEGER,
                input_tokens INTEGER, cache_read_tokens INTEGER, cache_creation_tokens INTEGER, output_tokens INTEGER,
                input_cost_usd REAL, cache_read_cost_usd REAL, cache_creation_cost_usd REAL, output_cost_usd REAL,
                total_cost_usd REAL, created_at INTEGER
            )
            """
        )
        # Pre-2026-12-01 (2026-11-27 UTC = 1795737600) gemini-4-carbon-high retroactively priced at $4/$0.20/$20 instead of $2/$0.10/$10
        # Post-2026-12-01 (2026-12-02 UTC = 1796169600) gemini-4-carbon-high priced at $4/$0.20/$20
        con.execute(
            """
            INSERT INTO proxy_request_logs VALUES
            ('r1','agy','gemini-4-carbon-high','gemini-4-carbon-high',2,'agy_session',1.0,'s1',15000,
             1000000,5000000,0,100000, 4.0,1.0,0.0,2.0,7.0, 1795737600),
            ('r2','agy','gemini-4-carbon-high','gemini-4-carbon-high',2,'agy_session',1.0,'s1',15000,
             500000,3500000,0,100000, 2.0,0.7,0.0,2.0,4.7, 1796169600),
            ('r3','codex','gpt-6.2-astra','gpt-6.2-astra',1,'codex_session',1.0,'s2',9000,
             10000000,9600000,0,100000, 3.2,3.84,0.0,4.0,11.04, 1796170000)
            """
        )
        con.commit()
        if keep_open_wal:
            return con
        con.close()
        return None

    def test_wal_database_readonly_creates_zero_extra_files(self) -> None:
        # 1. Closed WAL-mode DB (no -wal file present): MUST open with mode=ro&immutable=1 and create 0 extra files!
        with tempfile.TemporaryDirectory(prefix="hf_wal_closed_") as td:
            d = Path(td)
            db_path = d / "cc-switch.db"
            self._create_sample_db(db_path, wal_mode=True, keep_open_wal=False)
            self.assertFalse(Path(f"{db_path}-wal").exists(), "Cleanly closed WAL DB should have no -wal file")
            files_before = sorted(p.name for p in d.iterdir())
            uri = usage_baseline._sqlite_readonly_uri(db_path)
            self.assertIn("mode=ro&immutable=1", uri)
            rep = usage_baseline.analyze_cc_switch_db(db_path, days=30, detail_app="agy")
            files_after = sorted(p.name for p in d.iterdir())
            self.assertEqual(files_after, files_before, f"Extra SQLite files created in directory: {files_after} vs {files_before}")
            self.assertEqual(rep["window"]["requests_total"], 3)

        # 2. Active WAL-mode DB (-wal file present): MUST open with mode=ro (without immutable=1), see live WAL rows, and create 0 extra files!
        with tempfile.TemporaryDirectory(prefix="hf_wal_active_") as td:
            d = Path(td)
            db_path = d / "cc-switch.db"
            writer_con = self._create_sample_db(db_path, wal_mode=True, keep_open_wal=True)
            try:
                self.assertTrue(Path(f"{db_path}-wal").exists(), "Active WAL DB must have -wal file")
                files_before = sorted(p.name for p in d.iterdir())
                uri = usage_baseline._sqlite_readonly_uri(db_path)
                self.assertTrue(uri.endswith("?mode=ro"), f"Expected mode=ro without immutable=1 when -wal exists, got {uri}")
                rep = usage_baseline.analyze_cc_switch_db(db_path, days=30, detail_app="agy")
                files_after = sorted(p.name for p in d.iterdir())
                self.assertEqual(files_after, files_before, f"Extra files created while reading active WAL DB: {files_after} vs {files_before}")
                self.assertEqual(rep["window"]["requests_total"], 3)
            finally:
                writer_con.close()

    def test_readonly_sqlite_per_model_ratio_date_split_and_codex_image_exclusion(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_usage_e2e_") as td:
            root = Path(td)
            db_path = root / "cc-switch.db"
            self._create_sample_db(db_path, wal_mode=False, keep_open_wal=False)

            rep = usage_baseline.analyze_cc_switch_db(db_path, days=30, detail_app="agy")
            self.assertFalse(rep["cost_basis"]["is_actual_billed_invoice"])
            self.assertEqual(rep["cost_basis"]["kind"], "public_rate_estimate_from_session_logs")
            by_app = {a["app_type"]: a for a in rep["apps"]}
            self.assertEqual(by_app["codex"]["fresh_tokens"], 400000)  # 10M - 9.6M (inclusive semantics)
            self.assertEqual(by_app["agy"]["fresh_tokens"], 1500000)  # exclusive semantics
            self.assertAlmostEqual(rep["detail_models"][0]["unit_price_ratio_in_over_cr"], 20.0, places=2)
            self.assertAlmostEqual(rep["detail_models"][0]["breakeven_cache_hit_pct"], 95.24, places=2)
            self.assertGreater(rep["detail_explanation"]["fresh_to_cache_cost_ratio"], 3.0)
            # Verify pre-2026-12-01 gemini-4-carbon-high overestimate ($7.00 recorded vs $3.50 expected = +$3.50)
            self.assertIsNotNone(rep["carbon_overestimate_summary"])
            self.assertAlmostEqual(rep["carbon_overestimate_summary"]["overestimate_total_usd"], 3.5, places=2)
            self.assertAlmostEqual(rep["carbon_overestimate_summary"]["adjusted_detail_app_total_usd"], 8.2, places=2)

            # Codex JSONL with both input_image & inline data:image/png;base64 payloads MUST exclude all image bytes
            sess_dir = root / "codex_sessions"
            sess_dir.mkdir()
            img_b64 = "A" * 200000
            records = [
                {
                    "type": "response_item",
                    "payload": {
                        "type": "function_call_output",
                        "output": [
                            {"type": "input_text", "text": "hello"},
                            {"type": "input_image", "image_url": f"data:image/png;base64,{img_b64}"},
                        ],
                    },
                },
                {
                    "type": "response_item",
                    "payload": {
                        "type": "function_call_output",
                        "output": ("x" * 9500) + f"data:image/png;base64,{img_b64}",
                    },
                },
            ]
            (sess_dir / "rollout-test.jsonl").write_text(
                "\n".join(json.dumps(x) for x in records) + "\n", encoding="utf-8"
            )
            cstats = usage_baseline.analyze_codex_text_outputs(sess_dir)
            self.assertEqual(cstats["tool_outputs"], 2)
            self.assertEqual(cstats["images_excluded"], 2)
            self.assertGreater(cstats["image_bytes_excluded"], 390000)
            self.assertEqual(cstats["total_text_chars"], 9505)
            self.assertEqual(cstats["max_chars"], 9500)
            self.assertEqual(cstats["over_8k_chars_count"], 1)


if __name__ == "__main__":
    unittest.main()
