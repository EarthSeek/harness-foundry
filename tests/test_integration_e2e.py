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
    """Prove executing the user-tier plan converges pending items to 0 and rollback restores the initial state."""

    def test_user_plan_converges_to_zero_and_rollback_restores_state(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_plan_conv_") as td:
            root = Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            fake_git_cfg = root / "gitconfig"
            fake_git_cfg.write_text("", encoding="utf-8")
            target_repo = root / "user-project"
            target_repo.mkdir()
            (target_repo / "GEMINI.md").write_text("# Duplicate rule file\n", encoding="utf-8")
            uv_cache = root / ".uv-cache"

            # Isolated environment: zero host mutation, no system gitconfig bleed, clean env vars
            iso_env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("PYTHONUTF8", "PYTHONIOENCODING", "RIPGREP_CONFIG_PATH", "UV_CACHE_DIR")
            }
            iso_env["HOME"] = str(fake_home)
            iso_env["USERPROFILE"] = str(fake_home)
            iso_env["GIT_CONFIG_GLOBAL"] = str(fake_git_cfg)
            iso_env["GIT_CONFIG_NOSYSTEM"] = "1"
            empty_plan = {"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": []}

            real_which = shutil.which

            def fake_which(cmd: str) -> str | None:
                if cmd in ("rg", "fd", "uv"):
                    return str(root / f"{cmd}.exe")
                return real_which(cmd)

            def fake_run(cmd: list[str], timeout: int = 12) -> tuple[int, str, float]:
                if cmd and Path(cmd[0]).name in ("rg.exe", "fd.exe", "uv.exe"):
                    return 0, "stub 1.0.0", 1.0
                p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=iso_env)
                return p.returncode, (p.stdout or "").strip(), 1.0

            with (
                mock.patch.dict(os.environ, iso_env, clear=True),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.object(audit.shutil, "which", side_effect=fake_which),
                mock.patch.object(audit, "_run", side_effect=fake_run),
            ):
                # 1. BEFORE: diagnose + plan --tier user must report pending items across steps 2, 3, 4
                before_snap = audit.collect_snapshot(REPO_ROOT, target_repo=target_repo)
                before_items = hf.build_progressive_plan(before_snap, empty_plan, tier="user", lang="en", target_repo=target_repo)
                before_ids = {it["id"] for it in before_items}
                self.assertEqual(before_ids, {"step2_search", "step3_encoding_git", "step4_uv_rules"})
                self.assertEqual(before_snap["steps"]["step2_search"]["checks_passed"], 2)
                self.assertEqual(before_snap["steps"]["step3_encoding_git"]["checks_passed"], 0)
                self.assertEqual(before_snap["steps"]["step4_uv_rules"]["checks_passed"], 1)

                # 2. APPLY: perform exact user-tier plan actions inside isolated sandbox
                rg_cfg = fake_home / ".ripgreprc"
                rg_cfg.write_text("--max-columns=150\n--max-columns-preview\n--smart-case\n", encoding="utf-8")
                os.environ["RIPGREP_CONFIG_PATH"] = str(rg_cfg)
                iso_env["RIPGREP_CONFIG_PATH"] = str(rg_cfg)

                for key, val in (
                    ("core.fscache", "true"),
                    ("core.untrackedCache", "true"),
                    ("core.longpaths", "true"),
                    ("core.quotepath", "false"),
                ):
                    rc = subprocess.run(["git", "config", "--global", key, val], env=iso_env, check=False).returncode
                    self.assertEqual(rc, 0)
                os.environ["PYTHONUTF8"] = "1"
                os.environ["PYTHONIOENCODING"] = "utf-8"
                os.environ["UV_CACHE_DIR"] = str(uv_cache)
                iso_env["PYTHONUTF8"] = "1"
                iso_env["PYTHONIOENCODING"] = "utf-8"
                iso_env["UV_CACHE_DIR"] = str(uv_cache)

                (target_repo / "AGENTS.md").write_text("# Rules\n1. Verify against source code.\n", encoding="utf-8")
                (target_repo / "GEMINI.md").unlink()

                # 3. AFTER: re-diagnose + plan --tier user MUST converge to 0 pending items!
                after_snap = audit.collect_snapshot(REPO_ROOT, target_repo=target_repo)
                after_items = hf.build_progressive_plan(after_snap, empty_plan, tier="user", lang="en", target_repo=target_repo)
                self.assertEqual(after_items, [], f"Expected 0 pending user items after apply, got: {after_items}")
                self.assertEqual(after_snap["steps"]["step2_search"]["checks_passed"], 3)
                self.assertEqual(after_snap["steps"]["step3_encoding_git"]["checks_passed"], 4)
                self.assertEqual(after_snap["steps"]["step4_uv_rules"]["checks_passed"], 4)

                # 4. ROLLBACK: undo every action and verify exact restoration to initial state
                rg_cfg.unlink()
                for env_k in ("RIPGREP_CONFIG_PATH", "PYTHONUTF8", "PYTHONIOENCODING", "UV_CACHE_DIR"):
                    os.environ.pop(env_k, None)
                    iso_env.pop(env_k, None)
                for key in ("core.fscache", "core.untrackedCache", "core.longpaths", "core.quotepath"):
                    subprocess.run(["git", "config", "--global", "--unset", key], env=iso_env, check=False)
                (target_repo / "AGENTS.md").unlink()
                (target_repo / "GEMINI.md").write_text("# Duplicate rule file\n", encoding="utf-8")

                rb_snap = audit.collect_snapshot(REPO_ROOT, target_repo=target_repo)
                rb_items = hf.build_progressive_plan(rb_snap, empty_plan, tier="user", lang="en", target_repo=target_repo)
                self.assertEqual({it["id"] for it in rb_items}, before_ids)
                self.assertEqual(rb_snap["steps"]["step2_search"]["checks_passed"], before_snap["steps"]["step2_search"]["checks_passed"])
                self.assertEqual(rb_snap["steps"]["step3_encoding_git"]["checks_passed"], before_snap["steps"]["step3_encoding_git"]["checks_passed"])
                self.assertEqual(rb_snap["steps"]["step4_uv_rules"]["checks_passed"], before_snap["steps"]["step4_uv_rules"]["checks_passed"])

                # 5. Missing baseline in audit.run_step() must fail with clean SystemExit, not unhandled FileNotFoundError
                with self.assertRaises(SystemExit) as cm:
                    audit.run_step(REPO_ROOT, "step2_search", root / "does_not_exist.json", "en")
                self.assertIn("Baseline file not found", str(cm.exception))


class TestUsageBaselineE2E(unittest.TestCase):
    """Verify read-only CC Switch telemetry aggregation, Antigravity ratio math, and Codex image exclusion."""

    def test_readonly_sqlite_per_model_ratio_and_codex_image_exclusion(self) -> None:
        import sqlite3

        with tempfile.TemporaryDirectory(prefix="hf_usage_e2e_") as td:
            root = Path(td)
            db_path = root / "cc-switch.db"
            con = sqlite3.connect(db_path)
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
            # Antigravity (sem=2 exclusive): $4/M fresh vs $0.20/M cache_read (20x ratio), hit=85% -> fresh cost > cr cost
            con.execute(
                """
                INSERT INTO proxy_request_logs VALUES
                ('r1','agy','gemini-4-carbon-high','gemini-4-carbon-high',2,'agy_session',1.0,'s1',15000,
                 1500000,8500000,0,200000, 6.0,1.7,0.0,4.0,11.7, 1797000000),
                ('r2','codex','gpt-6.2-astra','gpt-6.2-astra',1,'codex_session',1.0,'s2',9000,
                 10000000,9600000,0,100000, 3.2,3.84,0.0,4.0,11.04, 1797000100)
                """
            )
            con.commit()
            con.close()

            rep = usage_baseline.analyze_cc_switch_db(db_path, days=30, detail_app="agy")
            self.assertFalse(rep["cost_basis"]["is_actual_billed_invoice"])
            self.assertEqual(rep["cost_basis"]["kind"], "public_rate_estimate_from_session_logs")
            by_app = {a["app_type"]: a for a in rep["apps"]}
            self.assertEqual(by_app["codex"]["fresh_tokens"], 400000)  # 10M - 9.6M (inclusive semantics)
            self.assertEqual(by_app["agy"]["fresh_tokens"], 1500000)  # exclusive semantics
            self.assertAlmostEqual(rep["detail_models"][0]["unit_price_ratio_in_over_cr"], 20.0, places=2)
            self.assertAlmostEqual(rep["detail_models"][0]["breakeven_cache_hit_pct"], 95.24, places=2)
            self.assertGreater(rep["detail_explanation"]["fresh_to_cache_cost_ratio"], 3.0)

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
