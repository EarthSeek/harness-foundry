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
import replay_codex_tool_limit  # noqa: E402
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
            "    ['scripts/hf.py', 'check', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'fix', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'fix', 'step3_encoding_git', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'undo', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'diagnose', '--lang', 'en'],\n"
            "    ['scripts/hf.py', 'plan', '--tier', 'user', '--lang', 'en'],\n"
            "    ['extras/hyperv-home/enable_hyperv_home.py', '--lang', 'en'],\n"
            "    ['scripts/audit.py', '--phase', 'baseline', '--lang', 'en', '--stdout-only'],\n"
            "    ['scripts/reconcile.py', '--mode', 'plan'],\n"
            "    ['extras/wsl-agy/sentinel.py', '--once'],\n"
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
                "set \"BIN_DIR=%~dp0\"\r\n"
                "set ACTION=%1\r\n"
                "set PKG=\r\n"
                ":loop\r\n"
                "if \"%~1\"==\"\" goto done\r\n"
                "if /I \"%~1\"==\"--id\" (\r\n"
                "  set PKG=%~2\r\n"
                "  shift /1\r\n"
                ")\r\n"
                "shift /1\r\n"
                "goto loop\r\n"
                ":done\r\n"
                "set TOOL=\r\n"
                "if /I \"%PKG%\"==\"BurntSushi.ripgrep.MSVC\" set TOOL=rg\r\n"
                "if /I \"%PKG%\"==\"sharkdp.fd\" set TOOL=fd\r\n"
                "if /I \"%PKG%\"==\"astral-sh.uv\" set TOOL=uv\r\n"
                "if \"%TOOL%\"==\"\" exit /b 0\r\n"
                "if /I \"%ACTION%\"==\"install\" (\r\n"
                "  echo @echo %TOOL% 1.0.0>\"!BIN_DIR!%TOOL%.cmd\"\r\n"
                "  exit /b 0\r\n"
                ")\r\n"
                "if /I \"%ACTION%\"==\"uninstall\" (\r\n"
                "  if exist \"!BIN_DIR!%TOOL%.cmd\" del /q \"!BIN_DIR!%TOOL%.cmd\"\r\n"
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

        # Scenario 1: Clean baseline (no .ripgreprc, empty git config, clean target_repo with no AGENTS.md and no conflicting GEMINI/CODEBUDDY)
        with tempfile.TemporaryDirectory(prefix="hf_conv_clean_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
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

    def _build_isolated_ps_env(
        self,
        *,
        ps_exe: str,
        fake_home: Path,
        stub_dir: Path,
        git_cfg: Path,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, str]:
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
            if k not in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR", "DSH_PERMISSION_MODE")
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
        env["HF_PROCESS_ENV_ONLY"] = "1"
        if extra_env:
            env.update(extra_env)
        return env

    def test_double_plan_apply_when_fd_installed_off_path_merges_state_and_restores_exact_bytes(self) -> None:
        """PR #1 R2 Item 2: fd installed off-PATH -> run plan+apply TWICE -> rollback restores .ripgreprc byte-for-byte with zero .hf-bak."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        with tempfile.TemporaryDirectory(prefix="hf_double_apply_") as td:
            root = Path(td)
            fake_home, stub_dir, offpath_dir, target_repo = root / "home", root / "bin", root / "offpath_winget", root / "proj"
            fake_home.mkdir()
            offpath_dir.mkdir()
            target_repo.mkdir()
            (fake_home / ".dsh").mkdir()
            wb_dir = fake_home / ".workbuddy"
            wb_dir.mkdir()
            wb_orig = json.dumps({"skillOverrides": {"windows-agent-preflight": {"enabled": False}}}, indent=2) + "\n"
            wb_file = wb_dir / "settings.json"
            wb_file.write_bytes(wb_orig.encode("utf-8"))
            git_cfg = root / "gitconfig"
            git_cfg.write_text("[user]\n\tname = Bob\n[core]\n\tquotepath = true\n", encoding="utf-8")
            (target_repo / "AGENTS.md").write_text("# Rules\n1. Facts first.\n", encoding="utf-8")
            orig_rg = "# Keep my custom flags\n--hidden\n--glob=!dist/*\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(orig_rg.encode("utf-8"))

            # Put rg and uv on PATH, fd missing; custom winget stub installs fd into OFF-PATH dir (simulating unrefreshed PATH!)
            self._make_stub_bin(stub_dir, ["rg", "uv"])
            if os.name == "nt":
                winget_off = (
                    "@echo off\r\n"
                    "set ACTION=%1\r\n"
                    "set PKG=\r\n"
                    ":loop\r\n"
                    "if \"%~1\"==\"\" goto done\r\n"
                    "if /I \"%~1\"==\"--id\" (set PKG=%~2 & shift)\r\n"
                    "shift\r\n"
                    "goto loop\r\n"
                    ":done\r\n"
                    f"set OUTDIR={offpath_dir}\r\n"
                    "if /I \"%PKG: =%\"==\"sharkdp.fd\" (\r\n"
                    "  if /I \"%ACTION%\"==\"install\" echo @echo fd 1.0.0>\"%OUTDIR%\\fd.cmd\"\r\n"
                    "  if /I \"%ACTION%\"==\"uninstall\" if exist \"%OUTDIR%\\fd.cmd\" del /q \"%OUTDIR%\\fd.cmd\"\r\n"
                    ")\r\n"
                    "exit /b 0\r\n"
                )
                (stub_dir / "winget.cmd").write_text(winget_off, encoding="ascii")
                off_fd_file = offpath_dir / "fd.cmd"
            else:
                winget_off = (
                    "#!/bin/sh\n"
                    "ACTION=\"$1\"; shift; PKG=\"\"\n"
                    "while [ $# -gt 0 ]; do\n"
                    "  if [ \"$1\" = \"--id\" ]; then PKG=\"$2\"; shift 2; else shift; fi\n"
                    "done\n"
                    f"OUTDIR=\"{offpath_dir}\"\n"
                    "if [ \"$PKG\" = \"sharkdp.fd\" ]; then\n"
                    "  if [ \"$ACTION\" = \"install\" ]; then printf '#!/bin/sh\\necho fd 1.0.0\\n' > \"$OUTDIR/fd\"; chmod +x \"$OUTDIR/fd\"; fi\n"
                    "  if [ \"$ACTION\" = \"uninstall\" ]; then rm -f \"$OUTDIR/fd\"; fi\n"
                    "fi\n"
                    "exit 0\n"
                )
                wp = stub_dir / "winget"
                wp.write_text(winget_off, encoding="utf-8")
                wp.chmod(0o755)
                off_fd_file = offpath_dir / "fd"

            env = self._build_isolated_ps_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg)
            py_exe = str(Path(sys.executable).resolve()).replace("'", "''")
            tr_str = str(target_repo).replace("'", "''")
            res_file = root / "double_res.json"
            ps1 = root / "double_apply.ps1"
            ps1.write_text(
                "\n".join([
                    "$ErrorActionPreference = 'Stop'",
                    f"$py = '{py_exe}'",
                    f"$tr = '{tr_str}'",
                    "$beforeGit = (git config --global --list 2>$null) -join \"`n\"",
                    "$plan1 = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                    "foreach ($it in @($plan1.items)) { Invoke-Expression $it.apply_cmd }",
                    # Run plan a SECOND time: fd is installed off-PATH so step2_search is STILL pending!
                    "$plan2 = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                    "foreach ($it in @($plan2.items)) { Invoke-Expression $it.apply_cmd }",
                    # Also re-apply step3, step4, dsh, reconcile from plan1 to prove all 5 state files merge without clobbering originals!
                    "foreach ($it in @($plan1.items)) {",
                    "  if ($it.id -in @('step3_encoding_git','step4_uv_rules','harness_dsh','reconcile_user_drifts')) { Invoke-Expression $it.apply_cmd }",
                    "}",
                    # Now rollback using plan1 (and step2 rollback from plan2 reads the exact same merged state file)
                    "foreach ($it in @($plan1.items)) { Invoke-Expression $it.rollback }",
                    "$rbGit = (git config --global --list 2>$null) -join \"`n\"",
                    "$out = @{",
                    "  plan1_ids = @($plan1.items | ForEach-Object { $_.id })",
                    "  plan2_ids = @($plan2.items | ForEach-Object { $_.id })",
                    "  before_git = $beforeGit",
                    "  rb_git = $rbGit",
                    "  rb_env = @{",
                    "    PYTHONUTF8 = [Environment]::GetEnvironmentVariable('PYTHONUTF8','Process')",
                    "    PYTHONIOENCODING = [Environment]::GetEnvironmentVariable('PYTHONIOENCODING','Process')",
                    "    RIPGREP_CONFIG_PATH = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH','Process')",
                    "    UV_CACHE_DIR = [Environment]::GetEnvironmentVariable('UV_CACHE_DIR','Process')",
                    "    DSH_PERMISSION_MODE = [Environment]::GetEnvironmentVariable('DSH_PERMISSION_MODE','Process')",
                    "  }",
                    "}",
                    f"[System.IO.File]::WriteAllText('{str(res_file).replace(chr(39), chr(39)*2)}', ($out | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))",
                ]),
                encoding="utf-8",
            )
            p = subprocess.run(
                [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            self.assertEqual(p.returncode, 0, f"Double-apply driver failed:\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
            res = json.loads(res_file.read_text(encoding="utf-8"))
            self.assertIn("step2_search", res["plan1_ids"])
            self.assertIn("harness_dsh", res["plan1_ids"])
            self.assertIn("reconcile_user_drifts", res["plan1_ids"])
            self.assertIn("step2_search", res["plan2_ids"], "fd off-PATH must keep step2_search pending on 2nd plan")
            self.assertEqual(rg_file.read_bytes(), orig_rg.encode("utf-8"), ".ripgreprc MUST be restored byte-for-byte after double apply")
            self.assertFalse((fake_home / ".ripgreprc.hf-bak").exists(), ".ripgreprc.hf-bak MUST NOT remain after rollback")
            self.assertFalse(off_fd_file.exists(), "Off-PATH fd installed by winget stub was not uninstalled on rollback")
            self.assertEqual(wb_file.read_bytes(), wb_orig.encode("utf-8"), "WorkBuddy settings.json not restored byte-for-byte")
            self.assertFalse((wb_dir / "settings.json.hf-bak").exists())
            self.assertEqual(sorted(str(res["rb_git"]).splitlines()), sorted(str(res["before_git"]).splitlines()))
            for k in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR", "DSH_PERMISSION_MODE"):
                self.assertIsNone(res["rb_env"][k], f"Env {k} was not cleared after double-apply rollback")
            self.assertEqual(list(fake_home.glob(".hf-*")), [], "Leftover .hf-* state/backup files remain")

    def test_gemini_and_codebuddy_rule_files_never_auto_moved_and_remain_manual_pending(self) -> None:
        """PR #1 R2 Item 3: GEMINI.md/CODEBUDDY.md are NEVER auto-moved, NO generic AGENTS.md generated over them, allowed to remain pending."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        # Subcase A: Only GEMINI.md exists, NO AGENTS.md
        with tempfile.TemporaryDirectory(prefix="hf_gemini_only_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            gemini_bytes = b"# Custom Gemini project rules\n- Keep custom workflow\n"
            (target_repo / "GEMINI.md").write_bytes(gemini_bytes)
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe, root=root, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, target_repo=target_repo
            )
            self.assertEqual(res["after_count"], 1, f"GEMINI.md-only repo should keep 1 manual pending item: {res}")
            self.assertEqual(res["after_ids"], ["step4_uv_rules"])
            self.assertEqual((target_repo / "GEMINI.md").read_bytes(), gemini_bytes, "GEMINI.md MUST NOT be auto-moved or altered")
            self.assertFalse((target_repo / "GEMINI.md.hf-bak").exists())
            self.assertFalse((target_repo / "AGENTS.md").exists(), "Generic AGENTS.md MUST NOT be auto-generated when GEMINI.md exists")
            self.assertEqual(res["rb_count"], res["before_count"])

        # Subcase B: Both AGENTS.md (<100 lines) and CODEBUDDY.md exist
        with tempfile.TemporaryDirectory(prefix="hf_both_rules_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            agents_bytes = b"# Existing AGENTS.md\n1. Verify facts.\n"
            cb_bytes = b"# Different CODEBUDDY rules\n- Do extra check.\n"
            (target_repo / "AGENTS.md").write_bytes(agents_bytes)
            (target_repo / "CODEBUDDY.md").write_bytes(cb_bytes)
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            res = self._run_plan_apply_rollback_driver(
                ps_exe=ps_exe, root=root, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, target_repo=target_repo
            )
            self.assertEqual(res["after_count"], 1, f"AGENTS.md + CODEBUDDY.md should keep 1 manual pending item: {res}")
            self.assertEqual(res["after_ids"], ["step4_uv_rules"])
            self.assertEqual((target_repo / "AGENTS.md").read_bytes(), agents_bytes)
            self.assertEqual((target_repo / "CODEBUDDY.md").read_bytes(), cb_bytes, "CODEBUDDY.md MUST NOT be auto-moved without user confirmation")
            self.assertFalse((target_repo / "CODEBUDDY.md.hf-bak").exists())

    def test_rollback_stops_without_overwriting_or_deleting_user_modified_files(self) -> None:
        """PR #1 R2 Item 4: If user edits .ripgreprc or AGENTS.md after apply, rollback MUST halt & warn without overwriting or deleting."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        with tempfile.TemporaryDirectory(prefix="hf_user_edit_guard_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            orig_rg = "# Original\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(orig_rg.encode("utf-8"))
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            env = self._build_isolated_ps_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg)
            py_exe = str(Path(sys.executable).resolve()).replace("'", "''")
            tr_str = str(target_repo).replace("'", "''")
            rg_str = str(rg_file).replace("'", "''")
            ag_str = str(target_repo / "AGENTS.md").replace("'", "''")
            res_file = root / "guard_res.json"
            ps1 = root / "guard.ps1"
            ps1.write_text(
                "\n".join([
                    "$ErrorActionPreference = 'Stop'",
                    f"$py = '{py_exe}'",
                    f"$tr = '{tr_str}'",
                    "$plan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                    "$s2 = $plan.items | Where-Object { $_.id -eq 'step2_search' }",
                    "$s4 = $plan.items | Where-Object { $_.id -eq 'step4_uv_rules' }",
                    "Invoke-Expression $s2.apply_cmd",
                    "Invoke-Expression $s4.apply_cmd",
                    # Simulate user editing BOTH .ripgreprc and newly created AGENTS.md after apply
                    f"[System.IO.File]::AppendAllText('{rg_str}', \"# user post-apply edit`n--follow`n\", (New-Object System.Text.UTF8Encoding($false)))",
                    f"[System.IO.File]::AppendAllText('{ag_str}', \"4. My custom project rule.`n\", (New-Object System.Text.UTF8Encoding($false)))",
                    "$s2Err = ''; $s4Err = ''",
                    "try { Invoke-Expression $s2.rollback } catch { $s2Err = $_.Exception.Message }",
                    "try { Invoke-Expression $s4.rollback } catch { $s4Err = $_.Exception.Message }",
                    "$out = @{ s2_err = $s2Err; s4_err = $s4Err }",
                    f"[System.IO.File]::WriteAllText('{str(res_file).replace(chr(39), chr(39)*2)}', ($out | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
                ]),
                encoding="utf-8",
            )
            p = subprocess.run(
                [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            self.assertEqual(p.returncode, 0, f"Guard driver failed:\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
            res = json.loads(res_file.read_text(encoding="utf-8"))
            self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", res["s2_err"])
            self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", res["s4_err"])
            # User edits MUST survive untouched (neither overwritten nor deleted), and backup/state MUST be preserved
            self.assertIn("--follow", rg_file.read_text(encoding="utf-8"))
            self.assertTrue((fake_home / ".ripgreprc.hf-bak").exists())
            self.assertTrue((fake_home / ".hf-state-step2_search.json").exists())
            self.assertTrue((target_repo / "AGENTS.md").exists())
            self.assertIn("4. My custom project rule.", (target_repo / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertTrue((fake_home / ".hf-state-step4_uv_rules.json").exists())

        # Also check newly created .ripgreprc edited by user is NOT deleted on rollback
        with tempfile.TemporaryDirectory(prefix="hf_new_rg_edit_guard_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            rg_file = fake_home / ".ripgreprc"
            self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            env = self._build_isolated_ps_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg)
            py_exe = str(Path(sys.executable).resolve()).replace("'", "''")
            tr_str = str(target_repo).replace("'", "''")
            rg_str = str(rg_file).replace("'", "''")
            res_file = root / "guard_new_rg.json"
            ps1 = root / "guard_new_rg.ps1"
            ps1.write_text(
                "\n".join([
                    "$ErrorActionPreference = 'Stop'",
                    f"$py = '{py_exe}'",
                    f"$tr = '{tr_str}'",
                    "$plan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                    "$s2 = $plan.items | Where-Object { $_.id -eq 'step2_search' }",
                    "Invoke-Expression $s2.apply_cmd",
                    f"[System.IO.File]::AppendAllText('{rg_str}', \"--no-ignore`n\", (New-Object System.Text.UTF8Encoding($false)))",
                    "$s2Err = ''",
                    "try { Invoke-Expression $s2.rollback } catch { $s2Err = $_.Exception.Message }",
                    f"[System.IO.File]::WriteAllText('{str(res_file).replace(chr(39), chr(39)*2)}', (@{{ s2_err = $s2Err }} | ConvertTo-Json), (New-Object System.Text.UTF8Encoding($false)))",
                ]),
                encoding="utf-8",
            )
            p = subprocess.run(
                [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
            )
            self.assertEqual(p.returncode, 0, f"New-rg guard driver failed:\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
            res = json.loads(res_file.read_text(encoding="utf-8"))
            self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", res["s2_err"])
            self.assertTrue(rg_file.exists(), "Newly created .ripgreprc edited by user MUST NOT be deleted on rollback")
            self.assertIn("--no-ignore", rg_file.read_text(encoding="utf-8"))

    def test_reconcile_user_drifts_per_file_sha256_rollback_guard(self) -> None:
        """Batch B1 Item 5: .wslconfig & WorkBuddy settings.json per-file SHA-256 rollback across all 4 cases:
        (a) neither modified, (b) only 1 modified, (c) both modified, (d) applied twice in a row then rolled back.
        """
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        def run_case(case_name: str, *, edit_wsl: bool, edit_wb: bool, double_apply: bool) -> dict[str, object]:
            with tempfile.TemporaryDirectory(prefix=f"hf_rec_rb_{case_name}_") as td:
                root = Path(td)
                fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
                fake_home.mkdir()
                target_repo.mkdir()
                git_cfg = root / "gitconfig"
                git_cfg.write_text("", encoding="utf-8")
                self._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

                wsl_orig = "[wsl2]\nmemory=6GB\nlocalhostForwarding=true\n"
                wsl_file = fake_home / ".wslconfig"
                wsl_file.write_bytes(wsl_orig.encode("utf-8"))

                wb_dir = fake_home / ".workbuddy"
                wb_dir.mkdir()
                wb_orig = (
                    json.dumps(
                        {"skillOverrides": {"windows-agent-preflight": {"enabled": False}}, "theme": "dark"},
                        indent=2,
                    )
                    + "\n"
                )
                wb_file = wb_dir / "settings.json"
                wb_file.write_bytes(wb_orig.encode("utf-8"))

                env = self._build_isolated_ps_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg)
                py_exe = str(Path(sys.executable).resolve()).replace("'", "''")
                tr_str = str(target_repo).replace("'", "''")
                wsl_str = str(wsl_file).replace("'", "''")
                wb_str = str(wb_file).replace("'", "''")
                res_file = root / "case_res.json"
                ps1 = root / "case_driver.ps1"

                lines = [
                    "$ErrorActionPreference = 'Stop'",
                    f"$py = '{py_exe}'",
                    f"$tr = '{tr_str}'",
                    "$plan = (& $py -B -X utf8 scripts/hf.py plan --tier user --target-repo $tr --lang en --json) | ConvertFrom-Json",
                    "$rec = $plan.items | Where-Object { $_.id -eq 'reconcile_user_drifts' }",
                    "if ($null -eq $rec) { throw 'Expected reconcile_user_drifts item in plan' }",
                    "Invoke-Expression $rec.apply_cmd",
                ]
                if double_apply:
                    lines.append("Invoke-Expression $rec.apply_cmd")
                if edit_wsl:
                    lines.append(
                        f"[System.IO.File]::AppendAllText('{wsl_str}', \"# user post-apply wsl edit`n\", (New-Object System.Text.UTF8Encoding($false)))"
                    )
                if edit_wb:
                    lines.append(
                        f"[System.IO.File]::AppendAllText('{wb_str}', \" \", (New-Object System.Text.UTF8Encoding($false)))"
                    )
                lines.extend([
                    "$rbErr = ''",
                    "try { Invoke-Expression $rec.rollback } catch { $rbErr = $_.Exception.Message }",
                    "$out = @{ rb_err = $rbErr }",
                    f"[System.IO.File]::WriteAllText('{str(res_file).replace(chr(39), chr(39)*2)}', ($out | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))",
                ])
                ps1.write_text("\n".join(lines), encoding="utf-8")

                p = subprocess.run(
                    [ps_exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                    cwd=REPO_ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                )
                self.assertEqual(p.returncode, 0, f"Case {case_name} driver failed:\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
                out = json.loads(res_file.read_text(encoding="utf-8"))
                st_path = fake_home / ".hf-state-reconcile_user_drifts.json"
                st_doc = json.loads(st_path.read_text(encoding="utf-8")) if st_path.is_file() else None
                return {
                    "rb_err": out["rb_err"],
                    "wsl_bytes": wsl_file.read_bytes(),
                    "wb_bytes": wb_file.read_bytes(),
                    "wsl_orig": wsl_orig.encode("utf-8"),
                    "wb_orig": wb_orig.encode("utf-8"),
                    "wsl_bak_exists": (fake_home / ".wslconfig.hf-bak").exists(),
                    "wb_bak_exists": (wb_dir / "settings.json.hf-bak").exists(),
                    "state_exists": st_path.is_file(),
                    "state_doc": st_doc,
                    "leftover_hf": [x.name for x in fake_home.glob(".hf-*")],
                }

        # (a) Neither file modified -> both restored byte-for-byte, zero .hf-* leftovers, zero error
        r_none = run_case("neither", edit_wsl=False, edit_wb=False, double_apply=False)
        self.assertEqual(r_none["rb_err"], "")
        self.assertEqual(r_none["wsl_bytes"], r_none["wsl_orig"])
        self.assertEqual(r_none["wb_bytes"], r_none["wb_orig"])
        self.assertFalse(r_none["wsl_bak_exists"])
        self.assertFalse(r_none["wb_bak_exists"])
        self.assertEqual(r_none["leftover_hf"], [])

        # (b) Only 1 file modified (.wslconfig edited, WorkBuddy settings.json untouched):
        #     WorkBuddy MUST be restored & its .hf-bak removed; .wslconfig MUST stay untouched with .hf-bak & state kept, and error MUST name .wslconfig!
        r_one = run_case("only_wsl", edit_wsl=True, edit_wb=False, double_apply=False)
        self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", str(r_one["rb_err"]))
        self.assertIn(".wslconfig", str(r_one["rb_err"]))
        self.assertNotIn("settings.json", str(r_one["rb_err"]))
        self.assertEqual(r_one["wb_bytes"], r_one["wb_orig"], "Unmodified settings.json MUST still be restored")
        self.assertFalse(r_one["wb_bak_exists"], "Unmodified settings.json .hf-bak MUST be cleaned up")
        self.assertIn(b"# user post-apply wsl edit", r_one["wsl_bytes"])
        self.assertTrue(r_one["wsl_bak_exists"], "Modified .wslconfig .hf-bak MUST be preserved")
        self.assertTrue(r_one["state_exists"], "State file MUST be preserved when a modified file was skipped")
        self.assertEqual(len(r_one["state_doc"]["tracked"]), 1)
        self.assertTrue(str(r_one["state_doc"]["tracked"][0]["path"]).endswith(".wslconfig"))

        # (c) Both files modified -> neither overwritten, both .hf-bak & state kept, error names BOTH files!
        r_both = run_case("both", edit_wsl=True, edit_wb=True, double_apply=False)
        self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", str(r_both["rb_err"]))
        self.assertIn(".wslconfig", str(r_both["rb_err"]))
        self.assertIn("settings.json", str(r_both["rb_err"]))
        self.assertIn(b"# user post-apply wsl edit", r_both["wsl_bytes"])
        self.assertNotEqual(r_both["wb_bytes"], r_both["wb_orig"])
        self.assertTrue(r_both["wsl_bak_exists"])
        self.assertTrue(r_both["wb_bak_exists"])
        self.assertTrue(r_both["state_exists"])
        self.assertEqual(len(r_both["state_doc"]["tracked"]), 2)

        # (d) Applied twice in a row then rolled back -> preserves first original values & restores both cleanly!
        r_twice = run_case("twice", edit_wsl=False, edit_wb=False, double_apply=True)
        self.assertEqual(r_twice["rb_err"], "")
        self.assertEqual(r_twice["wsl_bytes"], r_twice["wsl_orig"])
        self.assertEqual(r_twice["wb_bytes"], r_twice["wb_orig"])
        self.assertFalse(r_twice["wsl_bak_exists"])
        self.assertFalse(r_twice["wb_bak_exists"])
        self.assertEqual(r_twice["leftover_hf"], [])


class TestCheckFixUndoEndToEnd(unittest.TestCase):
    """Real subprocess CLI tests for `check / fix / undo` and Batch B2 rollback edge cases."""

    @staticmethod
    def _find_ps_exe() -> str | None:
        return shutil.which("pwsh") or shutil.which("powershell.exe") or shutil.which("powershell")

    def _build_cli_env(
        self,
        *,
        ps_exe: str,
        fake_home: Path,
        stub_dir: Path,
        git_cfg: Path,
        user_env_file: Path,
        extra_env: dict[str, str] | None = None,
    ) -> dict[str, str]:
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
            if k not in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR", "DSH_PERMISSION_MODE")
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
        env["HF_PROCESS_ENV_ONLY"] = "1"
        env["HF_USER_ENV_FILE"] = str(user_env_file)
        env["HF_POWERSHELL_EXE"] = ps_exe
        if extra_env:
            env.update(extra_env)
        return env

    @staticmethod
    def _run_hf(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "scripts/hf.py", *args],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )

    @staticmethod
    def _git_list(env: dict[str, str]) -> list[str]:
        p = subprocess.run(["git", "config", "--global", "--list"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=15)
        return sorted(ln for ln in p.stdout.splitlines() if ln.strip())

    def test_all_auto_steps_check_fix_apply_check_undo_roundtrip(self) -> None:
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        with tempfile.TemporaryDirectory(prefix="hf_b2_roundtrip_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            (fake_home / ".dsh").mkdir()
            wb_dir = fake_home / ".workbuddy"
            wb_dir.mkdir()
            wb_orig = json.dumps({"skillOverrides": {"windows-agent-preflight": {"enabled": False}}}, indent=2) + "\n"
            wb_file = wb_dir / "settings.json"
            wb_file.write_bytes(wb_orig.encode("utf-8"))
            wsl_orig = "[wsl2]\nmemory=6GB\nlocalhostForwarding=true\n"
            wsl_file = fake_home / ".wslconfig"
            wsl_file.write_bytes(wsl_orig.encode("utf-8"))
            rg_orig = "# custom\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(rg_orig.encode("utf-8"))
            git_cfg = root / "gitconfig"
            git_cfg.write_text("[user]\n\tname = Alice\n[core]\n\tquotepath = true\n", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])  # fd missing -> winget stub installs/uninstalls it!
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            before_git = self._git_list(env)

            # 1. check (zero-write)
            r_chk0 = self._run_hf(["check", "--target-repo", str(target_repo), "--lang", "en", "--json"], env)
            self.assertEqual(r_chk0.returncode, 0, r_chk0.stderr)
            self.assertGreaterEqual(json.loads(r_chk0.stdout)["pending_action_count"], 5)

            # 2. fix list (<3 KB, no script bodies)
            r_list = self._run_hf(["fix", "--target-repo", str(target_repo), "--lang", "en"], env)
            self.assertEqual(r_list.returncode, 0, r_list.stderr)
            self.assertLessEqual(len(r_list.stdout.encode("utf-8")), 3072)
            self.assertNotIn("SetEnvironmentVariable", r_list.stdout)

            auto_steps = ["step3_encoding_git", "step2_search", "step4_uv_rules", "reconcile_user_drifts", "harness_dsh"]
            for sid in auto_steps:
                # Preview without --show
                r_prev = self._run_hf(["fix", sid, "--target-repo", str(target_repo), "--lang", "en"], env)
                self.assertEqual(r_prev.returncode, 0, f"{sid} preview failed: {r_prev.stderr}")
                self.assertNotIn("ConvertFrom-Json", r_prev.stdout)
                # Preview with --show
                r_show = self._run_hf(["fix", sid, "--show", "--target-repo", str(target_repo), "--lang", "en"], env)
                self.assertEqual(r_show.returncode, 0, f"{sid} --show failed: {r_show.stderr}")
                self.assertIn("ConvertFrom-Json", r_show.stdout)
                # Apply
                r_app = self._run_hf(["fix", sid, "--apply", "--target-repo", str(target_repo), "--lang", "en", "--json"], env)
                self.assertEqual(r_app.returncode, hf.EXIT_OK, f"{sid} --apply failed:\nSTDOUT:{r_app.stdout}\nSTDERR:{r_app.stderr}")
                app_doc = json.loads(r_app.stdout)
                self.assertEqual(app_doc["status"], "done")
                self.assertFalse(app_doc["item_still_pending"])

            # Verify check & plan --tier user now report 0 pending user items
            r_plan_after = self._run_hf(["plan", "--tier", "user", "--target-repo", str(target_repo), "--lang", "en", "--json"], env)
            self.assertEqual(json.loads(r_plan_after.stdout)["item_count"], 0)

            # Verify `undo` lists ALL 5 items WITHOUT `--target-repo` even though `plan --tier user` is empty!
            r_ulist = self._run_hf(["undo", "--lang", "en", "--json"], env)
            self.assertEqual(r_ulist.returncode, 0, r_ulist.stderr)
            undo_ids = {it["id"] for it in json.loads(r_ulist.stdout)["items"]}
            self.assertTrue(set(auto_steps).issubset(undo_ids), f"Missing undo states: {set(auto_steps) - undo_ids}")

            # Undo every step (NO --target-repo passed!)
            for sid in reversed(auto_steps):
                r_uprev = self._run_hf(["undo", sid, "--lang", "en"], env)
                self.assertEqual(r_uprev.returncode, 0, r_uprev.stderr)
                r_uapp = self._run_hf(["undo", sid, "--apply", "--lang", "en", "--json"], env)
                self.assertEqual(r_uapp.returncode, hf.EXIT_OK, f"undo {sid} failed:\nSTDOUT:{r_uapp.stdout}\nSTDERR:{r_uapp.stderr}")

            # Verify files, git config, env vars, and winget-installed fd all restored cleanly!
            self.assertEqual(rg_file.read_bytes(), rg_orig.encode("utf-8"))
            self.assertEqual(wsl_file.read_bytes(), wsl_orig.encode("utf-8"))
            self.assertEqual(wb_file.read_bytes(), wb_orig.encode("utf-8"))
            self.assertFalse((target_repo / "AGENTS.md").exists())
            fd_stub = stub_dir / ("fd.cmd" if os.name == "nt" else "fd")
            self.assertFalse(fd_stub.exists())
            self.assertEqual(self._git_list(env), before_git)
            dumped_env = json.loads(env_file.read_text(encoding="utf-8"))
            for k in hf.TRACKED_USER_ENV_VARS:
                self.assertIsNone(dumped_env.get(k), f"Env var {k} not restored to null: {dumped_env}")
            self.assertEqual(list(fake_home.glob(".hf-*")), [])

    def test_double_apply_user_edit_winget_failure_offpath_pending_and_legacy_state(self) -> None:
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        # (a) Double apply + rollback + (b) user edit guard + (c) legacy state file recognized by undo
        with tempfile.TemporaryDirectory(prefix="hf_b2_edge_") as td:
            root = Path(td)
            fake_home, stub_dir, target_repo = root / "home", root / "bin", root / "proj"
            fake_home.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            rg_orig = "# orig\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(rg_orig.encode("utf-8"))
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            # Run apply twice (remove --max-columns check? First apply makes it compliant; run plan apply_cmd twice to verify double apply, OR run fix step2_search --apply when fd missing off-path)
            r1 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r1.returncode, hf.EXIT_OK, r1.stderr)
            # Re-running fix step2_search --apply when already compliant returns 0 without clobbering state
            r2 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r2.returncode, hf.EXIT_OK, r2.stderr)
            # Now user edits .ripgreprc -> undo MUST refuse (exit 1) and keep user edit & backup
            rg_file.write_text(rg_file.read_text(encoding="utf-8") + "--follow\n", encoding="utf-8")
            r_u_fail = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u_fail.returncode, hf.EXIT_FAILED)
            self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", r_u_fail.stderr)
            self.assertIn("--follow", rg_file.read_text(encoding="utf-8"))

            # Legacy step4 state file (scalar agents_created only, no agents_created_list)
            leg_agents = target_repo / "AGENTS.md"
            leg_agents.write_text("# legacy agents\n", encoding="utf-8")
            import hashlib
            leg_sha = hashlib.sha256(leg_agents.read_bytes()).hexdigest().upper()
            (fake_home / ".hf-state-step4_uv_rules.json").write_text(
                json.dumps({
                    "installed_pkgs": [],
                    "uv_env_user_mod": False,
                    "uv_env_proc_mod": False,
                    "orig_user_uv": None,
                    "orig_proc_uv": None,
                    "agents_created": str(leg_agents),
                    "agents_post_sha256": leg_sha,
                }),
                encoding="utf-8",
            )
            r_leg_list = self._run_hf(["undo", "--lang", "en", "--json"], env)
            self.assertIn("step4_uv_rules", [i["id"] for i in json.loads(r_leg_list.stdout)["items"]])
            r_leg_undo = self._run_hf(["undo", "step4_uv_rules", "--apply", "--lang", "en"], env)
            self.assertEqual(r_leg_undo.returncode, hf.EXIT_OK, r_leg_undo.stderr)
            self.assertFalse(leg_agents.exists())
            self.assertFalse((fake_home / ".hf-state-step4_uv_rules.json").exists())

        # (d) Failing winget stub MUST make `fix --apply` return EXIT_FAILED (1), NEVER 0
        with tempfile.TemporaryDirectory(prefix="hf_b2_winget_fail_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])  # fd missing
            if os.name == "nt":
                (stub_dir / "winget.cmd").write_text("@echo winget simulated error 1>&2\r\n@exit /b 17\r\n", encoding="ascii")
            else:
                wp = stub_dir / "winget"
                wp.write_text("#!/bin/sh\necho 'winget simulated error' >&2\nexit 17\n", encoding="utf-8")
                wp.chmod(0o755)
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            r_wf = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en", "--json"], env)
            self.assertEqual(r_wf.returncode, hf.EXIT_FAILED, f"winget failure must return EXIT_FAILED (1), got {r_wf.returncode}: {r_wf.stdout} {r_wf.stderr}")

        # (e) Off-PATH winget install (rc=0, but fd still not on PATH) -> `fix --apply` returns EXIT_APPLIED_PENDING (2); double apply + undo restores cleanly
        with tempfile.TemporaryDirectory(prefix="hf_b2_offpath_") as td:
            root = Path(td)
            fake_home, stub_dir, offpath = root / "home", root / "bin", root / "offpath"
            fake_home.mkdir()
            offpath.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            rg_orig = "# keep me\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(rg_orig.encode("utf-8"))
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])
            if os.name == "nt":
                (stub_dir / "winget.cmd").write_text(
                    f"@echo off\r\nif /I \"%1\"==\"install\" echo @echo fd 1.0>\"{offpath}\\fd.cmd\"\r\n"
                    f"if /I \"%1\"==\"uninstall\" if exist \"{offpath}\\fd.cmd\" del /q \"{offpath}\\fd.cmd\"\r\nexit /b 0\r\n",
                    encoding="ascii",
                )
            else:
                wp = stub_dir / "winget"
                wp.write_text(
                    f"#!/bin/sh\nif [ \"$1\" = \"install\" ]; then echo ok > \"{offpath}/fd\"; fi\n"
                    f"if [ \"$1\" = \"uninstall\" ]; then rm -f \"{offpath}/fd\"; fi\nexit 0\n",
                    encoding="utf-8",
                )
                wp.chmod(0o755)
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            r_p1 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_p1.returncode, hf.EXIT_APPLIED_PENDING, f"Expected EXIT_APPLIED_PENDING (2): {r_p1.stdout} {r_p1.stderr}")
            r_p2 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_p2.returncode, hf.EXIT_APPLIED_PENDING, f"Expected EXIT_APPLIED_PENDING (2) on 2nd apply: {r_p2.stdout} {r_p2.stderr}")
            r_u = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u.returncode, hf.EXIT_OK, r_u.stderr)
            self.assertEqual(rg_file.read_bytes(), rg_orig.encode("utf-8"))
            self.assertEqual(list(fake_home.glob(".hf-*")), [])

    def test_requirement4_preexisting_bak_untouched_file_and_two_project_step4(self) -> None:
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        # 4.1: Pre-existing .hf-bak without state file for .ripgreprc, .wslconfig, WorkBuddy settings.json
        with tempfile.TemporaryDirectory(prefix="hf_b2_r41_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            wb_dir = fake_home / ".workbuddy"
            wb_dir.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            rg_orig = b"# real current rg\n--hidden\n"
            wsl_orig = b"[wsl2]\nlocalhostForwarding=true\n"
            wb_orig = (json.dumps({"skillOverrides": {"windows-agent-preflight": {"enabled": False}}}, indent=2) + "\n").encode("utf-8")
            old_rg_bak = b"UNRELATED_OLD_RG_BAK\n"
            old_wsl_bak = b"UNRELATED_OLD_WSL_BAK\n"
            old_wb_bak = b"UNRELATED_OLD_WB_BAK\n"

            (fake_home / ".ripgreprc").write_bytes(rg_orig)
            (fake_home / ".ripgreprc.hf-bak").write_bytes(old_rg_bak)
            (fake_home / ".wslconfig").write_bytes(wsl_orig)
            (fake_home / ".wslconfig.hf-bak").write_bytes(old_wsl_bak)
            (wb_dir / "settings.json").write_bytes(wb_orig)
            (wb_dir / "settings.json.hf-bak").write_bytes(old_wb_bak)

            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            self.assertEqual(self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertEqual(self._run_hf(["fix", "reconcile_user_drifts", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)

            # Verify new distinct backup paths recorded in state files & old .hf-bak untouched
            st2 = json.loads((fake_home / ".hf-state-step2_search.json").read_text(encoding="utf-8"))
            self.assertNotEqual(Path(st2["rg_cfg_bak"]).name, ".ripgreprc.hf-bak")
            self.assertTrue(Path(st2["rg_cfg_bak"]).is_file())
            st_rec = json.loads((fake_home / ".hf-state-reconcile_user_drifts.json").read_text(encoding="utf-8"))
            for t in st_rec["tracked"]:
                self.assertTrue(t["modified"])
                self.assertFalse(str(t["bak"]).endswith(".hf-bak"), f"Must not reuse pre-existing .hf-bak: {t}")
                self.assertTrue(Path(t["bak"]).is_file())

            # Undo both: must restore current originals, delete NEW backups, and leave all 3 pre-existing .hf-bak UNTOUCHED!
            self.assertEqual(self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertEqual(self._run_hf(["undo", "reconcile_user_drifts", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertEqual((fake_home / ".ripgreprc").read_bytes(), rg_orig)
            self.assertEqual((fake_home / ".wslconfig").read_bytes(), wsl_orig)
            self.assertEqual((wb_dir / "settings.json").read_bytes(), wb_orig)
            self.assertEqual((fake_home / ".ripgreprc.hf-bak").read_bytes(), old_rg_bak)
            self.assertEqual((fake_home / ".wslconfig.hf-bak").read_bytes(), old_wsl_bak)
            self.assertEqual((wb_dir / "settings.json.hf-bak").read_bytes(), old_wb_bak)
            self.assertFalse(Path(st2["rg_cfg_bak"]).exists())
            for t in st_rec["tracked"]:
                self.assertFalse(Path(t["bak"]).exists())

        # 4.2: Tool-untouched file (.wslconfig already compliant) edited later by user -> undo skips without error
        with tempfile.TemporaryDirectory(prefix="hf_b2_r42_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            wb_dir = fake_home / ".workbuddy"
            wb_dir.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])  # fd missing

            # Compliant .wslconfig + drifted WorkBuddy; compliant .ripgreprc + missing fd
            (fake_home / ".wslconfig").write_text("[wsl2]\nlocalhostForwarding=false\n", encoding="utf-8")
            wb_orig = (json.dumps({"skillOverrides": {"windows-agent-preflight": {"enabled": False}}}, indent=2) + "\n").encode("utf-8")
            (wb_dir / "settings.json").write_bytes(wb_orig)
            (fake_home / ".ripgreprc").write_text("--max-columns=200\n--smart-case\n", encoding="utf-8")

            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            self.assertEqual(self._run_hf(["fix", "reconcile_user_drifts", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertEqual(self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)

            # User edits BOTH untouched files after apply
            (fake_home / ".wslconfig").write_text("[wsl2]\nlocalhostForwarding=false\nmemory=10GB\n", encoding="utf-8")
            (fake_home / ".ripgreprc").write_text("--max-columns=200\n--smart-case\n--follow\n", encoding="utf-8")

            # Undo MUST succeed (exit 0), skip untouched files without error, and restore only modified targets!
            r_u1 = self._run_hf(["undo", "reconcile_user_drifts", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u1.returncode, hf.EXIT_OK, f"Untouched .wslconfig should be skipped without error: {r_u1.stderr}")
            r_u2 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u2.returncode, hf.EXIT_OK, f"Untouched .ripgreprc should be skipped without error: {r_u2.stderr}")
            self.assertIn("memory=10GB", (fake_home / ".wslconfig").read_text(encoding="utf-8"))
            self.assertIn("--follow", (fake_home / ".ripgreprc").read_text(encoding="utf-8"))
            self.assertEqual((wb_dir / "settings.json").read_bytes(), wb_orig)

        # 4.3: step4_uv_rules applied to TWO projects sequentially -> records BOTH and undo removes BOTH!
        with tempfile.TemporaryDirectory(prefix="hf_b2_r43_") as td:
            root = Path(td)
            fake_home, stub_dir, proj_a, proj_b = root / "home", root / "bin", root / "projA", root / "projB"
            for d in (fake_home, proj_a, proj_b):
                d.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            self.assertEqual(self._run_hf(["fix", "step4_uv_rules", "--apply", "--target-repo", str(proj_a), "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertEqual(self._run_hf(["fix", "step4_uv_rules", "--apply", "--target-repo", str(proj_b), "--lang", "en"], env).returncode, hf.EXIT_OK)
            self.assertTrue((proj_a / "AGENTS.md").is_file())
            self.assertTrue((proj_b / "AGENTS.md").is_file())
            st4 = json.loads((fake_home / ".hf-state-step4_uv_rules.json").read_text(encoding="utf-8"))
            self.assertEqual(len(st4["agents_created_list"]), 2)

            # Undo WITHOUT --target-repo MUST remove BOTH AGENTS.md files and restore UV_CACHE_DIR!
            r_u4 = self._run_hf(["undo", "step4_uv_rules", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u4.returncode, hf.EXIT_OK, r_u4.stderr)
            self.assertFalse((proj_a / "AGENTS.md").exists(), "projA/AGENTS.md was not removed by undo")
            self.assertFalse((proj_b / "AGENTS.md").exists(), "projB/AGENTS.md was not removed by undo")
            self.assertFalse((fake_home / ".hf-state-step4_uv_rules.json").exists())

    def test_chinese_and_spaces_home_and_target_repo_across_shells(self) -> None:
        shells: list[str] = []
        if os.name == "nt":
            for cand in ("powershell.exe", "pwsh"):
                hit = shutil.which(cand)
                if hit and hit not in shells:
                    shells.append(hit)
        else:
            hit = shutil.which("pwsh")
            if hit:
                shells.append(hit)
        if not shells:
            self.skipTest("No PowerShell executable available")

        for ps_exe in shells:
            with self.subTest(shell=Path(ps_exe).name), tempfile.TemporaryDirectory(prefix="hf_cjk_") as td:
                root = Path(td)
                fake_home = root / "测试 用户 Home"
                target_repo = root / "中文 项目 目录"
                stub_dir = root / "bin dir"
                fake_home.mkdir()
                target_repo.mkdir()
                wb_dir = fake_home / ".workbuddy"
                wb_dir.mkdir()
                wb_orig = (json.dumps({"skillOverrides": {"windows-agent-preflight": {"enabled": False}}}, indent=2) + "\n").encode("utf-8")
                (wb_dir / "settings.json").write_bytes(wb_orig)
                wsl_orig = b"[wsl2]\nlocalhostForwarding=true\n"
                (fake_home / ".wslconfig").write_bytes(wsl_orig)
                rg_orig = "# 中文注释\n--hidden\n".encode("utf-8")
                (fake_home / ".ripgreprc").write_bytes(rg_orig)
                git_cfg = root / "git config file"
                git_cfg.write_text("", encoding="utf-8")
                env_file = root / "env store.json"
                TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
                env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

                for sid in ("step3_encoding_git", "step2_search", "step4_uv_rules", "reconcile_user_drifts"):
                    r_a = self._run_hf(["fix", sid, "--apply", "--target-repo", str(target_repo), "--lang", "zh"], env)
                    self.assertEqual(r_a.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] {sid} apply failed:\n{r_a.stdout}\n{r_a.stderr}")
                self.assertTrue((target_repo / "AGENTS.md").is_file())
                for sid in ("reconcile_user_drifts", "step4_uv_rules", "step2_search", "step3_encoding_git"):
                    r_u = self._run_hf(["undo", sid, "--apply", "--lang", "zh"], env)
                    self.assertEqual(r_u.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] {sid} undo failed:\n{r_u.stdout}\n{r_u.stderr}")
                self.assertEqual((fake_home / ".ripgreprc").read_bytes(), rg_orig)
                self.assertEqual((fake_home / ".wslconfig").read_bytes(), wsl_orig)
                self.assertEqual((wb_dir / "settings.json").read_bytes(), wb_orig)
                self.assertFalse((target_repo / "AGENTS.md").exists())
                self.assertEqual(list(fake_home.glob(".hf-*")), [])

    @staticmethod
    def _write_winget_ps1(stub_dir: Path, body: str) -> Path:
        """Install a cross-platform `winget.ps1` stub (preserves full 32-bit signed exit codes on Windows & Linux pwsh)."""
        for old in ("winget.cmd", "winget", "winget.ps1"):
            p = stub_dir / old
            if p.exists():
                p.unlink()
        wp = stub_dir / "winget.ps1"
        wp.write_text(body, encoding="utf-8-sig")
        return wp

    def test_undo_retry_partial_failure_idempotent_unset_and_already_uninstalled(self) -> None:
        """PR 5 Item 1: retryable undo after uninstall failure; user-uninstalled fd (-1978335212); user-deleted git key (exit 5); continue other parts on user-edited file."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        # (1a) Uninstall fails 1st time, succeeds 2nd time -> 1st undo already restores .ripgreprc & env and updates state; 2nd undo finishes uninstall cleanly
        with tempfile.TemporaryDirectory(prefix="hf_pr5_undo_retry_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            rg_orig = "# orig\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(rg_orig.encode("utf-8"))
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])  # fd missing
            marker = root / "uninstall_fail_once.flag"
            marker.write_text("1", encoding="utf-8")
            bin_ps = str(stub_dir).replace("'", "''")
            mk_ps = str(marker).replace("'", "''")
            is_win_ps = "$true" if os.name == "nt" else "$false"
            self._write_winget_ps1(
                stub_dir,
                "\n".join([
                    "$action = if ($args.Count -gt 0) { [string]$args[0] } else { '' }",
                    "$pkg = ''",
                    "for ($i = 0; $i -lt $args.Count; $i++) { if ($args[$i] -eq '--id' -and $i + 1 -lt $args.Count) { $pkg = [string]$args[$i + 1] } }",
                    "$tool = switch ($pkg) { 'sharkdp.fd' { 'fd' } 'BurntSushi.ripgrep.MSVC' { 'rg' } 'astral-sh.uv' { 'uv' } default { '' } }",
                    f"$fdTarget = if ({is_win_ps}) {{ Join-Path '{bin_ps}' ($tool + '.cmd') }} else {{ Join-Path '{bin_ps}' $tool }}",
                    "if ($action -eq 'install' -and $tool) {",
                    f"  if ({is_win_ps}) {{ [System.IO.File]::WriteAllText($fdTarget, ('@echo ' + $tool + ' 1.0.0' + \"`r`n\"), [System.Text.Encoding]::ASCII) }}",
                    "  else { [System.IO.File]::WriteAllText($fdTarget, (\"#!/bin/sh`necho '\" + $tool + \" 1.0.0'`n\"), (New-Object System.Text.UTF8Encoding($false))); chmod +x $fdTarget }",
                    "  exit 0",
                    "}",
                    "if ($action -eq 'uninstall' -and $tool) {",
                    f"  if (Test-Path -LiteralPath '{mk_ps}') {{ Remove-Item -LiteralPath '{mk_ps}' -Force; exit 17 }}",
                    "  if (Test-Path -LiteralPath $fdTarget) { Remove-Item -LiteralPath $fdTarget -Force }",
                    "  exit 0",
                    "}",
                    "exit 0",
                ]),
            )
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            r_app = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_app.returncode, hf.EXIT_OK, f"{r_app.stdout}\n{r_app.stderr}")

            # 1st undo: .ripgreprc + env restored & saved in state; uninstall fails with exit 17 -> overall EXIT_FAILED
            r_u1 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u1.returncode, hf.EXIT_FAILED, f"1st undo must fail: {r_u1.stdout}\n{r_u1.stderr}")
            self.assertEqual(rg_file.read_bytes(), rg_orig.encode("utf-8"), ".ripgreprc must already be restored on 1st undo")
            st_mid = json.loads((fake_home / ".hf-state-step2_search.json").read_text(encoding="utf-8"))
            self.assertFalse(st_mid["rg_cfg_mod"], "State must mark rg_cfg_mod=False after restoring .ripgreprc")
            self.assertEqual(st_mid["installed_pkgs"], ["sharkdp.fd"])

            # 2nd undo retry: skips already-done .ripgreprc, uninstalls fd, deletes state -> EXIT_OK!
            r_u2 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u2.returncode, hf.EXIT_OK, f"2nd undo retry must succeed: {r_u2.stdout}\n{r_u2.stderr}")
            self.assertFalse((fake_home / ".hf-state-step2_search.json").exists())
            self.assertFalse((stub_dir / ("fd.cmd" if os.name == "nt" else "fd")).exists())

        # (1b) User already manually uninstalled fd (winget uninstall exits -1978335212 / 0x8A150014) -> undo succeeds!
        #      AND when .ripgreprc IS user-edited, undo STILL restores RIPGREP_CONFIG_PATH & uninstalls fd before failing!
        with tempfile.TemporaryDirectory(prefix="hf_pr5_already_uninst_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            rg_orig = "# user orig\n--hidden\n"
            rg_file = fake_home / ".ripgreprc"
            rg_file.write_bytes(rg_orig.encode("utf-8"))
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])
            bin_ps = str(stub_dir).replace("'", "''")
            is_win_ps = "$true" if os.name == "nt" else "$false"
            self._write_winget_ps1(
                stub_dir,
                "\n".join([
                    "$action = if ($args.Count -gt 0) { [string]$args[0] } else { '' }",
                    f"$fdTarget = if ({is_win_ps}) {{ Join-Path '{bin_ps}' 'fd.cmd' }} else {{ Join-Path '{bin_ps}' 'fd' }}",
                    "if ($action -eq 'install') {",
                    f"  if ({is_win_ps}) {{ [System.IO.File]::WriteAllText($fdTarget, \"@echo fd 1.0.0`r`n\", [System.Text.Encoding]::ASCII) }}",
                    "  else { [System.IO.File]::WriteAllText($fdTarget, \"#!/bin/sh`necho 'fd 1.0.0'`n\", (New-Object System.Text.UTF8Encoding($false))); chmod +x $fdTarget }",
                    "  exit 0",
                    "}",
                    "if ($action -eq 'uninstall') { exit -1978335212 }",
                    "exit 0",
                ]),
            )
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            self.assertEqual(self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            # Simulate user manually editing .ripgreprc AND manually uninstalling fd
            rg_file.write_text(rg_file.read_text(encoding="utf-8") + "--follow\n", encoding="utf-8")
            r_part = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_part.returncode, hf.EXIT_FAILED)
            self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", r_part.stderr)
            # Even though .ripgreprc was skipped, env & already-uninstalled fd (-1978335212) MUST already be completed in state!
            st_rem = json.loads((fake_home / ".hf-state-step2_search.json").read_text(encoding="utf-8"))
            self.assertTrue(st_rem["rg_cfg_mod"])
            self.assertFalse(st_rem["rg_env_proc_mod"])
            self.assertEqual(st_rem["installed_pkgs"], [], "winget exit -1978335212 must clear installed_pkgs")
            self.assertIsNone(json.loads(env_file.read_text(encoding="utf-8")).get("RIPGREP_CONFIG_PATH"))

        # (1c) User already manually deleted a git key -> git config --unset returns 5 -> undo succeeds!
        with tempfile.TemporaryDirectory(prefix="hf_pr5_git_unset5_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            self.assertEqual(self._run_hf(["fix", "step3_encoding_git", "--apply", "--lang", "en"], env).returncode, hf.EXIT_OK)
            # User manually unsets core.quotepath before undo
            p_un = subprocess.run(["git", "config", "--global", "--unset", "core.quotepath"], env=env, capture_output=True)
            self.assertEqual(p_un.returncode, 0)
            r_u = self._run_hf(["undo", "step3_encoding_git", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u.returncode, hf.EXIT_OK, f"undo with already-unset git key failed:\n{r_u.stdout}\n{r_u.stderr}")
            self.assertEqual(self._git_list(env), [])
            self.assertFalse((fake_home / ".hf-state-step3_encoding_git.json").exists())

    def test_winget_already_installed_codes_reg_path_lookup_and_env_expansion(self) -> None:
        """PR 5 Item 2: winget -1978335189 / -1978335135 continue without adding installed_pkgs; %VAR% expansion; fresh registry PATH lookup in fix ONLY (check unchanged); >=15m timeout."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")
        self.assertGreaterEqual(hf.INSTALL_TIMEOUT_SEC, 900)

        with tempfile.TemporaryDirectory(prefix="hf_pr5_winget_installed_") as td:
            root = Path(td)
            fake_home, stub_dir, reg_bin, target_repo = root / "home", root / "bin", root / "home" / "reg_only_bin", root / "proj"
            fake_home.mkdir()
            reg_bin.mkdir()
            target_repo.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg"])  # fd & uv missing from process PATH
            # Put fd ONLY inside %USERPROFILE%\reg_only_bin (NOT in process PATH)
            if os.name == "nt":
                (reg_bin / "fd.cmd").write_text("@echo fd 1.0.0\r\n", encoding="ascii")
            else:
                fp = reg_bin / "fd"
                fp.write_text("#!/bin/sh\necho 'fd 1.0.0'\n", encoding="utf-8")
                fp.chmod(0o755)
            # winget.ps1 returns -1978335189 for fd and -1978335135 for uv (full 32-bit signed int on Windows & Linux pwsh!)
            self._write_winget_ps1(
                stub_dir,
                "\n".join([
                    "$action = if ($args.Count -gt 0) { [string]$args[0] } else { '' }",
                    "$pkg = ''",
                    "for ($i = 0; $i -lt $args.Count; $i++) { if ($args[$i] -eq '--id' -and $i + 1 -lt $args.Count) { $pkg = [string]$args[$i + 1] } }",
                    "if ($action -eq 'install') {",
                    "  if ($pkg -eq 'sharkdp.fd') { exit -1978335189 }",
                    "  if ($pkg -eq 'astral-sh.uv') { exit -1978335135 }",
                    "}",
                    "if ($action -eq 'uninstall') { exit 99 }",
                    "exit 0",
                ]),
            )
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            # (2a) Apply step2_search when winget returns -1978335189 -> must NOT fail, must write .ripgreprc, must NOT add fd to installed_pkgs!
            r_s2 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en", "--json"], env)
            self.assertIn(r_s2.returncode, (hf.EXIT_OK, hf.EXIT_APPLIED_PENDING), f"step2 failed on -1978335189:\n{r_s2.stdout}\n{r_s2.stderr}")
            self.assertTrue((fake_home / ".ripgreprc").is_file(), ".ripgreprc must still be created when winget returns -1978335189")
            st2 = json.loads((fake_home / ".hf-state-step2_search.json").read_text(encoding="utf-8"))
            self.assertEqual(st2["installed_pkgs"], [], "-1978335189 must NOT record fd in installed_pkgs")
            # Undo must NOT call winget uninstall (which would exit 99!)
            r_u2 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u2.returncode, hf.EXIT_OK, f"undo must not uninstall pre-existing fd:\n{r_u2.stdout}\n{r_u2.stderr}")

            # (2b) Apply step4_uv_rules when winget returns -1978335135 -> must NOT fail, must create AGENTS.md & UV_CACHE_DIR, installed_pkgs=[]
            r_s4 = self._run_hf(["fix", "step4_uv_rules", "--apply", "--target-repo", str(target_repo), "--lang", "en", "--json"], env)
            self.assertIn(r_s4.returncode, (hf.EXIT_OK, hf.EXIT_APPLIED_PENDING), f"step4 failed on -1978335135:\n{r_s4.stdout}\n{r_s4.stderr}")
            self.assertTrue((target_repo / "AGENTS.md").is_file())
            st4 = json.loads((fake_home / ".hf-state-step4_uv_rules.json").read_text(encoding="utf-8"))
            self.assertEqual(st4["installed_pkgs"], [], "-1978335135 must NOT record uv in installed_pkgs")
            r_u4 = self._run_hf(["undo", "step4_uv_rules", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u4.returncode, hf.EXIT_OK, f"undo must not uninstall pre-existing uv:\n{r_u4.stdout}\n{r_u4.stderr}")

            # (2c) %USERPROFILE% expansion + fresh registry PATH lookup in `fix` ONLY (`check` stays False!)
            (fake_home / ".ripgreprc").write_text("--max-columns=150\n", encoding="utf-8")
            env_file.write_text(
                json.dumps({
                    "Path": "%USERPROFILE%/reg_only_bin" if os.name != "nt" else "%USERPROFILE%\\reg_only_bin",
                    "RIPGREP_CONFIG_PATH": "%USERPROFILE%/.ripgreprc" if os.name != "nt" else "%USERPROFILE%\\.ripgreprc",
                }),
                encoding="utf-8",
            )
            r_chk = self._run_hf(["check", "--lang", "en", "--json"], env)
            self.assertEqual(r_chk.returncode, 0, r_chk.stderr)
            chk_s2 = json.loads(r_chk.stdout)["audit_snapshot"]["steps"]["step2_search"]
            self.assertFalse(chk_s2["fd_found"], "`check` must NOT alter process-PATH fd_found result")
            self.assertTrue(chk_s2["ripgreprc_max_columns"], "%USERPROFILE% in RIPGREP_CONFIG_PATH must expand cleanly")

            r_fix = self._run_hf(["fix", "--lang", "en", "--json"], env)
            self.assertEqual(r_fix.returncode, 0, r_fix.stderr)
            fix_doc = json.loads(r_fix.stdout)
            self.assertNotIn("step2_search", [it["id"] for it in fix_doc["items"]], "`fix` must treat fd found in fresh registry PATH as installed")
            self.assertIn("fd", fix_doc.get("reopen_required_tools", []))
            self.assertTrue(fix_doc.get("reopen_notice"))

    def test_preview_exact_changes_tier_independent_id_target_repo_and_part2_ux(self) -> None:
        """PR 5 Items 3, 4 & Part II (exit code 4, check --strict/--live --out warnings, pwsh fallback, step4 GEMINI split hint)."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")
        self.assertEqual(hf.EXIT_APPLIED_PENDING, 4)

        with tempfile.TemporaryDirectory(prefix="hf_pr5_ux_") as td:
            root = Path(td)
            fake_home, stub_dir, proj_empty, proj_gemini = root / "home", root / "bin", root / "proj_empty", root / "proj_gemini"
            fake_home.mkdir()
            proj_empty.mkdir()
            proj_gemini.mkdir()
            (proj_gemini / "GEMINI.md").write_text("# existing gemini rules\n", encoding="utf-8")
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            env_file.write_text(json.dumps({"UV_CACHE_DIR": str(root / "uvc")}), encoding="utf-8")
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            # Item 3: preview lists exact full path of new AGENTS.md and OMITS already-compliant uv & UV_CACHE_DIR
            r_prev = self._run_hf(["fix", "step4_uv_rules", "--target-repo", str(proj_empty), "--lang", "en", "--json"], env)
            self.assertEqual(r_prev.returncode, 0, r_prev.stderr)
            prev_doc = json.loads(r_prev.stdout)
            self.assertIn(str((proj_empty / "AGENTS.md").resolve()), prev_doc["changes"])
            self.assertNotIn("install uv", prev_doc["changes"].lower())
            self.assertNotIn("UV_CACHE_DIR", prev_doc["changes"])

            # Item 4a: `fix <id> --tier <other>` MUST NOT falsely report already_compliant
            r_tier = self._run_hf(["fix", "step3_encoding_git", "--tier", "admin", "--lang", "en", "--json"], env)
            self.assertEqual(r_tier.returncode, 0, r_tier.stderr)
            tier_doc = json.loads(r_tier.stdout)
            self.assertEqual(tier_doc.get("mode"), "preview")
            self.assertNotEqual(tier_doc.get("status"), "already_compliant")

            # Item 4b: `fix --target-repo X` list table includes `--target-repo` in Next Command column;
            #          `fix step4_uv_rules` WITHOUT `--target-repo` explicitly notes project rules were not checked
            r_list_tr = self._run_hf(["fix", "--target-repo", str(proj_empty), "--lang", "en"], env)
            self.assertEqual(r_list_tr.returncode, 0, r_list_tr.stderr)
            self.assertIn("--target-repo", r_list_tr.stdout)
            r_s4_no_tr = self._run_hf(["fix", "step4_uv_rules", "--lang", "en"], env)
            self.assertEqual(r_s4_no_tr.returncode, 0, r_s4_no_tr.stderr)
            self.assertIn("--target-repo", r_s4_no_tr.stdout)
            self.assertIn("not checked", r_s4_no_tr.stdout.lower())

            # Part II-2: check --strict without --live warns; check --live --out warns and does NOT write file
            r_cs = self._run_hf(["check", "--strict", "--lang", "en"], env)
            self.assertEqual(r_cs.returncode, 0)
            self.assertIn("--strict", r_cs.stderr)
            out_file = root / "should_not_exist.json"
            r_clo = self._run_hf(["check", "--live", "--out", str(out_file), "--lang", "en"], env)
            self.assertIn("--out", r_clo.stderr)
            self.assertFalse(out_file.exists(), "check --live --out must not write file")

            # Part II-4: GEMINI.md refusal prints concise split hint (<1500 B), NOT ~4 KB script dump
            r_gem = self._run_hf(["fix", "step4_uv_rules", "--apply", "--target-repo", str(proj_gemini), "--lang", "en"], env)
            self.assertEqual(r_gem.returncode, hf.EXIT_REFUSED)
            self.assertIn("--target-repo", r_gem.stderr)
            self.assertLess(len(r_gem.stderr.encode("utf-8")), 1500, "Refusal must NOT dump ~4 KB script body")

            # Part II-3: broken `pwsh` launcher falls back automatically to `powershell.exe` on Windows
            if os.name == "nt" and shutil.which("powershell.exe"):
                broken_dir = root / "broken_pwsh"
                broken_dir.mkdir()
                (broken_dir / "pwsh.cmd").write_text("@echo broken pwsh launch 1>&2\r\n@exit /b 127\r\n", encoding="ascii")
                ps5_dir = str(Path(shutil.which("powershell.exe")).resolve().parent)
                fb_env = dict(env)
                fb_env.pop("HF_POWERSHELL_EXE", None)
                fb_env["PATH"] = os.pathsep.join([str(broken_dir), ps5_dir, env["PATH"]])
                p_fb = subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", "-c", "import sys; sys.path.insert(0,'scripts'); import hf; rc,o,e = hf._run_ps_script(\"Write-Output 'FALLBACK_OK'\"); print(f'RC={rc} OUT={o}'); sys.exit(rc)"],
                    cwd=REPO_ROOT, env=fb_env, capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(p_fb.returncode, 0, f"pwsh->powershell.exe fallback failed: {p_fb.stdout}\n{p_fb.stderr}")
                self.assertIn("FALLBACK_OK", p_fb.stdout)

    def test_legacy_reconcile_state_without_post_hashes_saves_pre_undo_copy(self) -> None:
        """PR 5 Item 5: legacy reconcile state lacking post_* hashes MUST copy current file to .hf-pre-undo and tell user before restoring."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        with tempfile.TemporaryDirectory(prefix="hf_pr5_legacy_rec_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            wsl_file = fake_home / ".wslconfig"
            wsl_bak = fake_home / ".wslconfig.hf-bak"
            wsl_bak_bytes = b"[wsl2]\nmemory=4GB\nlocalhostForwarding=true\n"
            wsl_user_edited = b"[wsl2]\nmemory=12GB\n# user custom after apply\nlocalhostForwarding=false\n"
            wsl_bak.write_bytes(wsl_bak_bytes)
            wsl_file.write_bytes(wsl_user_edited)
            # Legacy state file WITHOUT post_existed or post_sha256
            (fake_home / ".hf-state-reconcile_user_drifts.json").write_text(
                json.dumps({"tracked": [{"path": str(wsl_file), "existed": True, "bak": str(wsl_bak)}], "bak_dir": ""}),
                encoding="utf-8",
            )
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            r_u = self._run_hf(["undo", "reconcile_user_drifts", "--apply", "--lang", "en"], env)
            self.assertEqual(r_u.returncode, hf.EXIT_OK, f"{r_u.stdout}\n{r_u.stderr}")
            self.assertEqual(wsl_file.read_bytes(), wsl_bak_bytes, ".wslconfig must be restored from backup")
            pre_undo_file = fake_home / ".wslconfig.hf-pre-undo"
            self.assertTrue(pre_undo_file.is_file(), "Current user-edited .wslconfig must be saved to .hf-pre-undo before restoring")
            self.assertEqual(pre_undo_file.read_bytes(), wsl_user_edited)
            self.assertIn(".wslconfig.hf-pre-undo", r_u.stdout, "Undo output must tell user where current file was saved")

    def test_fix_midway_failure_persists_rollback_state_for_undo(self) -> None:
        """PR 5 Item 6: when step3 fails on the 3rd git key, try/finally still saves the first 2 modified keys so undo reverts them cleanly."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")
        real_git = shutil.which("git")
        if not real_git:
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory(prefix="hf_pr5_midfail_") as td:
            root = Path(td)
            fake_home, stub_dir, fail_bin = root / "home", root / "bin", root / "fail_bin"
            fake_home.mkdir()
            fail_bin.mkdir()
            git_cfg = root / "gitconfig"
            git_cfg.write_text("[user]\n\tname = Bob\n", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])

            # Wrapper `git` that fails with exit 19 when writing `core.longpaths` (the 3rd key in step3_encoding_git)
            if os.name == "nt":
                (fail_bin / "git.cmd").write_text(
                    f"@echo off\r\nif /I \"%3\"==\"core.longpaths\" (\r\n  echo simulated git write failure 1>&2\r\n  exit /b 19\r\n)\r\n\"{real_git}\" %*\r\n",
                    encoding="ascii",
                )
            else:
                gp = fail_bin / "git"
                gp.write_text(
                    f"#!/bin/sh\nif [ \"$3\" = \"core.longpaths\" ]; then echo 'simulated git write failure' >&2; exit 19; fi\nexec \"{real_git}\" \"$@\"\n",
                    encoding="utf-8",
                )
                gp.chmod(0o755)

            env_real = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)
            before_git = self._git_list(env_real)
            env_fail = dict(env_real)
            env_fail["PATH"] = str(fail_bin) + os.pathsep + env_real["PATH"]

            r_fail = self._run_hf(["fix", "step3_encoding_git", "--apply", "--lang", "en"], env_fail)
            self.assertEqual(r_fail.returncode, hf.EXIT_FAILED, f"step3 must fail on 3rd git key: {r_fail.stdout}\n{r_fail.stderr}")
            st_file = fake_home / ".hf-state-step3_encoding_git.json"
            self.assertTrue(st_file.is_file(), "Mid-way failure MUST persist .hf-state-step3_encoding_git.json via finally")
            st_doc = json.loads(st_file.read_text(encoding="utf-8"))
            saved_keys = {g["key"] for g in st_doc.get("changed_git", [])}
            self.assertEqual(saved_keys, {"core.fscache", "core.untrackedCache"}, f"Expected first 2 keys saved, got {saved_keys}")

            # `undo` must list step3_encoding_git and cleanly revert the 2 keys written before failure!
            r_ulist = self._run_hf(["undo", "--lang", "en", "--json"], env_real)
            self.assertIn("step3_encoding_git", [i["id"] for i in json.loads(r_ulist.stdout)["items"]])
            r_u = self._run_hf(["undo", "step3_encoding_git", "--apply", "--lang", "en"], env_real)
            self.assertEqual(r_u.returncode, hf.EXIT_OK, f"{r_u.stdout}\n{r_u.stderr}")
            self.assertEqual(self._git_list(env_real), before_git)
            self.assertFalse(st_file.exists())

    @staticmethod
    def _available_shells() -> list[str]:
        shells: list[str] = []
        if os.name == "nt":
            for cand in ("powershell.exe", "pwsh"):
                hit = shutil.which(cand)
                if hit and hit not in shells:
                    shells.append(hit)
        else:
            hit = shutil.which("pwsh")
            if hit:
                shells.append(hit)
        return shells

    def test_step2_undo_reverted_user_edit_recovers_across_shells(self) -> None:
        """PR #5 R2 Must-Fix 1: after user reverts their own edit to .ripgreprc, undo must succeed (PS 5.1 & pwsh)."""
        shells = self._available_shells()
        if not shells:
            self.skipTest("No PowerShell executable available")

        for ps_exe in shells:
            with self.subTest(shell=Path(ps_exe).name), tempfile.TemporaryDirectory(prefix="hf_r2_mf1_") as td:
                root = Path(td)
                fake_home, stub_dir = root / "home", root / "bin"
                fake_home.mkdir()
                git_cfg = root / "gitconfig"
                git_cfg.write_text("", encoding="utf-8")
                env_file = root / "user_env.json"
                rg_orig = b"# user orig\n--hidden\n"
                rg_file = fake_home / ".ripgreprc"
                rg_file.write_bytes(rg_orig)
                TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd", "uv"])
                env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

                # 1) fix step2_search --apply
                r_app = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_app.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] apply failed:\n{r_app.stdout}\n{r_app.stderr}")
                post_apply_bytes = rg_file.read_bytes()

                # 2) User modifies .ripgreprc -> undo exits 1, file stays untouched
                user_edit_bytes = post_apply_bytes + b"--follow\n"
                rg_file.write_bytes(user_edit_bytes)
                r_u1 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_u1.returncode, hf.EXIT_FAILED, f"[{Path(ps_exe).name}] undo must exit 1 on user edit")
                self.assertEqual(rg_file.read_bytes(), user_edit_bytes, "User-modified .ripgreprc must stay untouched")

                # 3) User reverts their edit back to post-apply content -> undo exits 0, original file restored, state removed!
                rg_file.write_bytes(post_apply_bytes)
                r_u2 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_u2.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] undo after revert must succeed:\n{r_u2.stdout}\n{r_u2.stderr}")
                self.assertEqual(rg_file.read_bytes(), rg_orig, "Original .ripgreprc must be restored byte-for-byte")
                self.assertFalse((fake_home / ".hf-state-step2_search.json").exists(), "State file must be deleted")

    def test_step2_undo_uninstall_fail_then_user_creates_ripgreprc_across_shells(self) -> None:
        """PR #5 R2 Must-Fix 2: after undo fails on uninstall, user-created .ripgreprc must be backed up & preserved across next fix+undo (PS 5.1 & pwsh)."""
        shells = self._available_shells()
        if not shells:
            self.skipTest("No PowerShell executable available")

        for ps_exe in shells:
            with self.subTest(shell=Path(ps_exe).name), tempfile.TemporaryDirectory(prefix="hf_r2_mf2_") as td:
                root = Path(td)
                fake_home, stub_dir = root / "home", root / "bin"
                fake_home.mkdir()
                git_cfg = root / "gitconfig"
                git_cfg.write_text("", encoding="utf-8")
                env_file = root / "user_env.json"
                rg_file = fake_home / ".ripgreprc"
                self.assertFalse(rg_file.exists())

                TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "uv"])  # fd missing
                fail_flag = root / "uninstall_fail.flag"
                fail_flag.write_text("1", encoding="utf-8")
                bin_ps = str(stub_dir).replace("'", "''")
                flag_ps = str(fail_flag).replace("'", "''")
                is_win_ps = "$true" if os.name == "nt" else "$false"
                self._write_winget_ps1(
                    stub_dir,
                    "\n".join([
                        "$action = if ($args.Count -gt 0) { [string]$args[0] } else { '' }",
                        f"$fdTarget = if ({is_win_ps}) {{ Join-Path '{bin_ps}' 'fd.cmd' }} else {{ Join-Path '{bin_ps}' 'fd' }}",
                        "if ($action -eq 'install') {",
                        f"  if ({is_win_ps}) {{ [System.IO.File]::WriteAllText($fdTarget, \"@echo fd 1.0.0`r`n\", [System.Text.Encoding]::ASCII) }}",
                        "  else { [System.IO.File]::WriteAllText($fdTarget, \"#!/bin/sh`necho 'fd 1.0.0'`n\", (New-Object System.Text.UTF8Encoding($false))); chmod +x $fdTarget }",
                        "  exit 0",
                        "}",
                        "if ($action -eq 'uninstall') {",
                        f"  if (Test-Path -LiteralPath '{flag_ps}') {{ exit 17 }}",
                        "  if (Test-Path -LiteralPath $fdTarget) { Remove-Item -LiteralPath $fdTarget -Force }",
                        "  exit 0",
                        "}",
                        "exit 0",
                    ]),
                )
                env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

                # 1) No .ripgreprc initially -> fix step2_search --apply
                r_app1 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_app1.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] 1st fix failed:\n{r_app1.stdout}\n{r_app1.stderr}")
                self.assertTrue(rg_file.is_file())

                # 2) Simulate fd uninstall failure -> undo exits 1 (.ripgreprc removed, rg_cfg_path & rg_cfg_existed reset)
                r_u1 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_u1.returncode, hf.EXIT_FAILED, f"[{Path(ps_exe).name}] 1st undo must exit 1")
                self.assertFalse(rg_file.exists())
                st_mid = json.loads((fake_home / ".hf-state-step2_search.json").read_text(encoding="utf-8"))
                self.assertEqual(st_mid["rg_cfg_path"], "")
                self.assertFalse(st_mid["rg_cfg_existed"])

                # 3) User creates their own .ripgreprc, then runs fix again
                user_new_rg = b"# my brand new config\n--glob=!dist/*\n"
                rg_file.write_bytes(user_new_rg)
                r_app2 = self._run_hf(["fix", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_app2.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] 2nd fix failed:\n{r_app2.stdout}\n{r_app2.stderr}")

                # 4) Uninstall now succeeds -> undo exits 0 AND user's .ripgreprc is preserved byte-for-byte!
                fail_flag.unlink()
                r_u2 = self._run_hf(["undo", "step2_search", "--apply", "--lang", "en"], env)
                self.assertEqual(r_u2.returncode, hf.EXIT_OK, f"[{Path(ps_exe).name}] 2nd undo failed:\n{r_u2.stdout}\n{r_u2.stderr}")
                self.assertTrue(rg_file.is_file(), "User-created .ripgreprc must NOT be deleted")
                self.assertEqual(rg_file.read_bytes(), user_new_rg, "User-created .ripgreprc must match byte-for-byte")
                self.assertFalse((fake_home / ".hf-state-step2_search.json").exists())

    def test_round2_optional_step3_global_preview_home_redaction_and_invalid_target_repo(self) -> None:
        """PR #5 R2 Optional a/b/c/d: docstring exit 4; step3 preview uses --global; %USERPROFILE% redaction in fix; nonexistent --target-repo fails fast before uv install."""
        ps_exe = self._find_ps_exe()
        if not ps_exe:
            self.skipTest("No pwsh/powershell executable available")

        # (a) hf.py top docstring documents exit code 4 (not stale 2)
        hf_head = (REPO_ROOT / "scripts" / "hf.py").read_text(encoding="utf-8")[:1200]
        self.assertIn("4 — Applied cleanly", hf_head)
        self.assertNotIn("2 — Applied cleanly", hf_head)

        with tempfile.TemporaryDirectory(prefix="hf_r2_opt_") as td:
            root = Path(td)
            fake_home, stub_dir = root / "home", root / "bin"
            fake_home.mkdir()
            in_home_repo = fake_home / "my_proj"
            in_home_repo.mkdir()
            (fake_home / ".wslconfig").write_text("[wsl2]\nlocalhostForwarding=true\n", encoding="utf-8")
            git_cfg = root / "gitconfig"
            git_cfg.write_text("", encoding="utf-8")
            env_file = root / "user_env.json"
            TestPlanConvergenceAndRollback._make_stub_bin(stub_dir, ["rg", "fd"])  # uv missing
            winget_called_flag = root / "winget_was_called.flag"
            flag_ps = str(winget_called_flag).replace("'", "''")
            self._write_winget_ps1(
                stub_dir,
                f"[System.IO.File]::WriteAllText('{flag_ps}', 'called')\nexit 0\n",
            )
            env = self._build_cli_env(ps_exe=ps_exe, fake_home=fake_home, stub_dir=stub_dir, git_cfg=git_cfg, user_env_file=env_file)

            # (b) step3 preview uses --global git values (matches apply_cmd even when effective/system core.fscache=true)
            snap_mock = {
                "steps": {
                    "step1_shell": {"checks_passed": 2, "checks_total": 2},
                    "step2_search": {"checks_passed": 3, "checks_total": 3},
                    "step3_encoding_git": {
                        "checks_passed": 1,
                        "checks_total": 4,
                        "pythonutf8": False,
                        "git_fscache_true": True,  # effective value true (e.g. from --system)
                        "git_untracked_cache_true": False,
                        "git_longpaths_true": False,
                        "git_quotepath_false": False,
                        "git_global_vals": {"core.fscache": "", "core.untrackedCache": "", "core.longpaths": "", "core.quotepath": ""},
                    },
                    "step4_uv_rules": {"checks_passed": 2, "checks_total": 2},
                    "step5_wsl2": {"installed": False, "probed": False, "checks_passed": 0, "checks_total": 0},
                    "step6_harnesses": {"detected": [], "checks_passed": 0, "checks_total": 0},
                }
            }
            p_items = hf.build_progressive_plan(snap_mock, {"drifts": []}, tier="all", lang="en")
            s3_it = next(it for it in p_items if it["id"] == "step3_encoding_git")
            self.assertIn("core.fscache=true", s3_it["changes"])

            # (c) fix list, preview, and JSON use %USERPROFILE%\... for home paths (zero raw fake_home leak!)
            home_str = str(fake_home.resolve())
            for cmd in (
                ["fix", "--target-repo", str(in_home_repo), "--lang", "en"],
                ["fix", "--target-repo", str(in_home_repo), "--lang", "en", "--json"],
                ["fix", "step2_search", "--lang", "en"],
                ["fix", "step4_uv_rules", "--target-repo", str(in_home_repo), "--lang", "en", "--json"],
            ):
                r_c = self._run_hf(cmd, env)
                self.assertEqual(r_c.returncode, 0, f"{cmd} failed: {r_c.stderr}")
                self.assertNotIn(home_str, r_c.stdout, f"Raw home path leaked in {cmd}: {r_c.stdout}")
                self.assertIn("%USERPROFILE%", r_c.stdout)

            # (d) Non-existent --target-repo MUST fail fast BEFORE calling winget install uv!
            missing_repo = root / "does_not_exist_repo"
            r_bad = self._run_hf(["fix", "step4_uv_rules", "--apply", "--target-repo", str(missing_repo), "--lang", "en"], env)
            self.assertEqual(r_bad.returncode, hf.EXIT_FAILED)
            self.assertFalse(winget_called_flag.exists(), "winget must NOT be called when --target-repo does not exist")
            self.assertIn("--target-repo", r_bad.stderr)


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


class TestExp02CodexToolLimitReplay(unittest.TestCase):
    """Synthetic dataset tests for EXP-02 Step 1 offline replay: real Codex event order (pos anchor + cached=0 miss),
    dedup, compaction, images, Chinese UTF-8, archived_sessions/.jsonl.zst dedup & failure reporting, and 3 B/tok sensitivity.
    """

    @staticmethod
    def _token_ev(inp: int, cr: int, outp: int, tot_inp: int, tot_cr: int, tot_out: int, cw: int = 0, tot_cw: int = 0) -> dict:
        return {
            "timestamp": "2026-12-22T01:00:00Z",
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "last_token_usage": {
                        "input_tokens": inp,
                        "cached_input_tokens": cr,
                        "cache_write_input_tokens": cw,
                        "output_tokens": outp,
                        "reasoning_output_tokens": 0,
                        "total_tokens": inp + outp,
                    },
                    "total_token_usage": {
                        "input_tokens": tot_inp,
                        "cached_input_tokens": tot_cr,
                        "cache_write_input_tokens": tot_cw,
                        "output_tokens": tot_out,
                        "reasoning_output_tokens": 0,
                        "total_tokens": tot_inp + tot_out,
                    },
                },
            },
        }

    def test_real_event_order_pos_anchor_cached_zero_miss_dedup_compaction_images_chinese_and_3b(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_exp02_synth_") as td:
            sdir = Path(td)
            cjk_mid_err = ("中" * 2000) + "\nTraceback: secret_prompt_xyz\n" + ("中" * 2000)
            cjk_bytes = len(cjk_mid_err.encode("utf-8"))
            self.assertEqual(cjk_bytes, 12030)
            head_cjk, mid_cjk, tail_cjk = replay_codex_tool_limit.split_head_middle_tail_utf8(cjk_mid_err, 9600)
            self.assertNotIn("\ufffd", head_cjk + mid_cjk + tail_cjk)
            self.assertIn("Traceback", mid_cjk)
            self.assertNotIn("Traceback", head_cjk + tail_cjk)

            ascii_13600 = "a" * 13600  # saves 4,000 B = 1,000 tok (4 B/tok) under 2000; 0 under 4000
            head_and_mid_err = "FAILED early\n" + ("x" * 6000) + "\nFAILED middle\n" + ("y" * 6000)

            events_s1 = [
                {"timestamp": "2026-12-22T01:00:00Z", "type": "session_meta", "payload": {"id": "sess-synth-01"}},
                {"timestamp": "2026-12-22T01:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
                {"timestamp": "2026-12-22T01:00:00Z", "type": "event_msg", "payload": {"type": "token_count", "info": None}},
                # Images (list input_image + inline data URI) MUST be stripped before byte count
                {
                    "timestamp": "2026-12-22T01:00:01Z",
                    "type": "response_item",
                    "payload": {
                        "type": "function_call_output",
                        "output": [
                            {"type": "input_text", "text": "ok"},
                            {"type": "input_image", "image_url": "data:image/png;base64," + ("A" * 200000)},
                        ],
                    },
                },
                {
                    "timestamp": "2026-12-22T01:00:02Z",
                    "type": "response_item",
                    "payload": {
                        "type": "custom_tool_call_output",
                        "output": "done " + "data:image/jpeg;base64," + ("B" * 200000),
                    },
                },
                # Codex 0.174.0 real order: tool output BEFORE same-request token_count #1!
                {
                    "timestamp": "2026-12-22T01:00:03Z",
                    "type": "response_item",
                    "payload": {"type": "custom_tool_call_output", "output": ascii_13600},
                },
                # Req 1 (inp=10000): anchors Output 1 at pos=10000; MUST NOT price Output 1 yet!
                self._token_ev(10000, 5000, 100, 10000, 5000, 100),
                # Duplicate token_count (unchanged total_token_usage) -> MUST be skipped!
                self._token_ev(10000, 5000, 100, 10000, 5000, 100),
                # Req 2 (cached=9984 <= pos=10000): first request seeing Output 1 -> fresh input ($8/1M)!
                self._token_ev(13000, 9984, 100, 23000, 14984, 200),
                # Req 3 (cached=12928 > pos=10000): cache hit -> cache_read ($0.40/1M)!
                self._token_ev(14000, 12928, 100, 37000, 27912, 300),
                # Req 4 (cached=0 <= pos=10000): cache MISS in the middle of session -> MUST price at fresh input ($8/1M)!
                self._token_ev(14500, 0, 100, 51500, 27912, 400),
                # Compaction clears anchored outputs
                {"timestamp": "2026-12-22T01:00:10Z", "type": "compacted", "payload": {}},
                {"timestamp": "2026-12-22T01:00:10Z", "type": "response_item", "payload": {"type": "compaction"}},
                # Req 5 after compaction -> saves 0 from Output 1!
                self._token_ev(15000, 14000, 100, 66500, 41912, 500),
                # Post-compaction Chinese output + head_and_mid_err BEFORE Req 6 (anchors at pos=20000)
                {
                    "timestamp": "2026-12-22T01:00:11Z",
                    "type": "response_item",
                    "payload": {"type": "function_call_output", "output": [{"type": "input_text", "text": cjk_mid_err}]},
                },
                {
                    "timestamp": "2026-12-22T01:00:12Z",
                    "type": "response_item",
                    "payload": {"type": "function_call_output", "output": head_and_mid_err},
                },
                # Req 6 (inp=20000): anchors both outputs at pos=20000, prices 0 on Req 6
                self._token_ev(20000, 15000, 100, 86500, 56912, 600),
                # Req 7 (cached=19000 <= pos=20000, cw=5000 > 0): prices both outputs at cache_write ($10/1M)!
                self._token_ev(26000, 19000, 100, 112500, 75912, 700, cw=5000, tot_cw=5000),
            ]
            (sdir / "secret_session_name_01.jsonl").write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in events_s1) + "\n", encoding="utf-8"
            )

            rep = replay_codex_tool_limit.replay_codex_sessions(sdir)
            sem = rep["token_semantics"]
            self.assertEqual(sem["dedup_requests"], 7)
            self.assertEqual(sem["duplicate_token_count_skipped"], 1)
            self.assertEqual(sem["null_info_token_count_skipped"], 1)
            self.assertEqual(sem["nonzero_cache_write_requests"], 1)
            self.assertTrue(sem["input_includes_cache_read_confirmed"])

            to = rep["tool_outputs"]
            self.assertEqual(to["total_tool_outputs"], 5)
            self.assertEqual(to["images_excluded"], 2)
            self.assertEqual(to["by_limit"]["2000"]["outputs_truncated"], 3)
            self.assertEqual(to["by_limit"]["2000"]["middle_only_error_word_boundary"], 1)
            self.assertEqual(to["by_limit"]["2000"]["middle_only_error_word_boundary_newly_hidden"], 1)

            # Verify exact math under real order:
            # Output 1 (1000 tok):
            #   Req 1: 0 (anchored at pos=10000)
            #   Req 2 (cr=9984 <= 10000): +1000 fresh_input
            #   Req 3 (cr=12928 > 10000): +1000 cache_read
            #   Req 4 (cr=0 <= 10000):    +1000 fresh_input (cached=0 miss MUST bill at fresh input!)
            #   Compaction -> Req 5: 0
            # Post-compaction outputs (cjk_bytes + len(head_and_mid_err)):
            #   Req 6: 0 (anchored at pos=20000)
            #   Req 7 (cr=19000 <= 20000, cw=5000): priced at cache_write ($10/1M)
            post_cw_toks = (cjk_bytes - 9600) / 4.0 + (len(head_and_mid_err.encode("utf-8")) - 9600) / 4.0
            t2 = rep["totals_by_limit"]["2000"]
            self.assertAlmostEqual(t2["saved_fresh_input_tokens_4b"], 2000.0, places=2)
            self.assertAlmostEqual(t2["saved_cache_read_tokens_4b"], 1000.0, places=2)
            self.assertAlmostEqual(t2["saved_cache_write_tokens_4b"], round(post_cw_toks, 2), places=2)
            expected_4b = (2000.0 * 8.0 + 1000.0 * 0.40 + post_cw_toks * 10.0) / 1e6
            self.assertAlmostEqual(t2["saved_cost_usd_upper_bound"], round(expected_4b, 4), places=4)
            # 3 B/tok same-cap sensitivity MUST equal exactly (4/3) * 4 B/tok savings
            self.assertAlmostEqual(t2["sensitivity_3b_same_cap_usd"], round(expected_4b * (4.0 / 3.0), 4), places=4)

            md_zh = replay_codex_tool_limit.render_markdown(rep, lang="zh")
            md_en = replay_codex_tool_limit.render_markdown(rep, lang="en")
            blob = md_zh + md_en + json.dumps(rep)
            self.assertNotIn("secret_session_name", blob)
            self.assertNotIn("secret_prompt_xyz", blob)
            self.assertNotIn(str(sdir), blob)

    def test_archived_sessions_dedup_and_zst_failure_reporting(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_exp02_arch_") as td:
            root = Path(td)
            sdir = root / "sessions"
            adir = root / "archived_sessions"
            sdir.mkdir()
            adir.mkdir()

            sess_lines = "\n".join(json.dumps(x) for x in [
                {"timestamp": "2026-12-22T01:00:00Z", "type": "session_meta", "payload": {"id": "dup-sess-1"}},
                {"timestamp": "2026-12-22T01:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
                self._token_ev(10000, 0, 100, 10000, 0, 100),
            ]) + "\n"
            # Same session ID present in BOTH sessions/ and archived_sessions/ -> MUST count once!
            (sdir / "s1.jsonl").write_text(sess_lines, encoding="utf-8")
            (adir / "s1_copy.jsonl").write_text(sess_lines, encoding="utf-8")
            # Corrupt .jsonl.zst -> MUST increment zst_decompress_failed_files (never silently skip!)
            (adir / "corrupt.jsonl.zst").write_bytes(b"not-a-valid-zstd-frame-12345")

            # If Python 3.14 stdlib compression.zstd is available, also test real .jsonl.zst decoding!
            zst_valid_added = False
            try:
                from compression import zstd as stdlib_zstd  # type: ignore[import-not-found]

                s2_lines = "\n".join(json.dumps(x) for x in [
                    {"timestamp": "2026-12-22T01:05:00Z", "type": "session_meta", "payload": {"id": "zst-sess-2"}},
                    {"timestamp": "2026-12-22T01:05:00Z", "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
                    self._token_ev(12000, 0, 100, 12000, 0, 100),
                ]) + "\n"
                with stdlib_zstd.open(adir / "s2.jsonl.zst", "wt", encoding="utf-8") as fh:
                    fh.write(s2_lines)
                zst_valid_added = True
            except ImportError:
                pass

            rep = replay_codex_tool_limit.replay_codex_sessions(sdir, archived_sessions_dir=adir)
            sc = rep["scan_summary"]
            self.assertEqual(sc["duplicate_sessions_skipped"], 1)
            self.assertEqual(sc["zst_decompress_failed_files"], 1)
            if zst_valid_added:
                self.assertEqual(sc["zst_files_decompressed"], 1)
                self.assertEqual(sc["unique_sessions_scanned"], 2)
                self.assertEqual(rep["token_semantics"]["dedup_requests"], 2)
            else:
                self.assertEqual(sc["unique_sessions_scanned"], 1)
                self.assertEqual(rep["token_semantics"]["dedup_requests"], 1)

    def test_gate_verdict_checks_both_4b_and_3b_against_10_percent_threshold(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_exp02_gate_") as td:
            # Case A: Both 4 B/tok and 3 B/tok < 10% -> STOP_NOT_WORTH_TUNING
            d_low = Path(td) / "low"
            d_low.mkdir()
            (d_low / "s.jsonl").write_text(
                "\n".join(json.dumps(x) for x in [
                    {"timestamp": "2026-12-22T01:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
                    {"timestamp": "2026-12-22T01:00:01Z", "type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "x" * 10000}},
                    self._token_ev(50000, 0, 500, 50000, 0, 500),
                    self._token_ev(52000, 0, 500, 102000, 0, 1000),
                ]) + "\n",
                encoding="utf-8",
            )
            r_low = replay_codex_tool_limit.replay_codex_sessions(d_low)
            self.assertEqual(r_low["gate_decision"]["verdict"], "STOP_NOT_WORTH_TUNING")

            # Case B: 4 B/tok ~8.4% (<10%) BUT 3 B/tok ~11.2% (>=10%) -> GATE_REACHED_STOP_AND_REPORT
            d_mid = Path(td) / "mid"
            d_mid.mkdir()
            # Req1 (10000 in, 100 out) + Req2 (13000 in, 0 cr, 100 out) -> total fresh=23000 ($0.184), out=200 ($0.008) -> cost=$0.192
            # Output 17,600 B -> saves 8,000 B = 2,000 tok (4B -> $0.016 = 8.33% < 10%) vs 2,666.67 tok (3B -> $0.0213 = 11.11% >= 10%)!
            (d_mid / "s.jsonl").write_text(
                "\n".join(json.dumps(x) for x in [
                    {"timestamp": "2026-12-22T01:00:00Z", "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
                    {"timestamp": "2026-12-22T01:00:01Z", "type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "x" * 17600}},
                    self._token_ev(10000, 0, 100, 10000, 0, 100),
                    self._token_ev(13000, 0, 100, 23000, 0, 200),
                ]) + "\n",
                encoding="utf-8",
            )
            r_mid = replay_codex_tool_limit.replay_codex_sessions(d_mid)
            self.assertLess(r_mid["gate_decision"]["limit_2000_4b_pct"], 10.0)
            self.assertGreaterEqual(r_mid["gate_decision"]["limit_2000_3b_same_cap_pct"], 10.0)
            self.assertEqual(r_mid["gate_decision"]["verdict"], "GATE_REACHED_STOP_AND_REPORT")


if __name__ == "__main__":
    unittest.main()
