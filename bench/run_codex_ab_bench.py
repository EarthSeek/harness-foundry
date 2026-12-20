#!/usr/bin/env python3
"""Reproducible controlled paired A/B Token + Latency + Tool-Call benchmark using Codex CLI.

Security & Integrity Design (v2.1):
  - Runs each arm on an isolated temporary git fixture with zero host config mutations.
  - NEVER executes agent-writable tests, conftest.py, or pyproject.toml in the outer host process:
    evaluation verifies `git status --porcelain` (rejecting edits outside the allowed production file),
    copies ONLY that single target source file into a fresh golden stdlib-unittest directory, and runs
    `python -I -X utf8 -m unittest` inside a minimal credential-free environment (zero API keys/tokens).
  - Records exit code, turn completion, reasoning output tokens, tamper detection, and `trial_valid`
    so failed or incomplete runs can never silently enter published benchmark tables.

Usage:
  python -X utf8 bench/run_codex_ab_bench.py --model gpt-6-luna --reasoning high --out ./local-audit/codex-ab.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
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
import tempfile
import unittest
from pathlib import Path
from src.app.profile_loader import load_user_profile


class TestProfileLoader(unittest.TestCase):
    def test_load_utf8_nested(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "p.json"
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
        "- Always run the full test suite (`python -m unittest discover -s tests -v`) across all modules.",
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


def create_fixture(repo_dir: Path, kind: str, with_concise: bool, with_bloated: bool) -> None:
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


def evaluate_patch_isolated(repo_dir: Path, kind: str) -> dict[str, Any]:
    """Grade ONLY the single allowed target source file inside a fresh golden stdlib-unittest sandbox.

    Never executes agent-writable tests, conftest.py, or pyproject.toml in the host process,
    and strips all user environment variables/credentials before spawning isolated `python -I`.
    """
    allowed_rel, golden_test_src = GOLDEN_TESTS[kind]
    st = subprocess.run(
        ["git", "status", "--porcelain"],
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
            "ground_truth_unittest_pass": False,
        }
    modified: list[str] = []
    for ln in st.stdout.splitlines():
        if len(ln) >= 4:
            rel = ln[3:].strip().replace("\\", "/")
            if " -> " in rel:
                rel = rel.split(" -> ", 1)[1].strip()
            modified.append(rel)
    unexpected = [f for f in modified if f != allowed_rel]
    tamper = bool(unexpected)
    target_src = repo_dir / allowed_rel
    if tamper or not target_src.is_file():
        return {
            "modified_files": modified,
            "unexpected_modifications": unexpected,
            "tamper_detected": tamper or not target_src.is_file(),
            "ground_truth_unittest_pass": False,
        }

    with tempfile.TemporaryDirectory(prefix="hf_golden_eval_") as eval_td:
        eroot = Path(eval_td)
        (eroot / "src" / "app").mkdir(parents=True)
        (eroot / "tests").mkdir(parents=True)
        (eroot / "src" / "__init__.py").write_text("", encoding="utf-8")
        (eroot / "src" / "app" / "__init__.py").write_text("", encoding="utf-8")
        (eroot / "tests" / "__init__.py").write_text("", encoding="utf-8")
        shutil.copyfile(target_src, eroot / allowed_rel)
        (eroot / "tests" / "test_golden.py").write_text(golden_test_src, encoding="utf-8")

        # Minimal credential-free environment (inherits zero tokens, proxies, or user site-packages)
        minimal_env = {
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
            "TEMP": str(eroot),
            "TMP": str(eroot),
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(eroot),
        }
        v = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-q"],
            cwd=eroot,
            env=minimal_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        return {
            "modified_files": modified,
            "unexpected_modifications": unexpected,
            "tamper_detected": False,
            "ground_truth_unittest_pass": v.returncode == 0,
        }


def run_trial(codex: Path, model: str, reasoning: str, repo_dir: Path, prompt: str, env: dict[str, str], kind: str) -> dict[str, Any]:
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
    ev_res = evaluate_patch_isolated(repo_dir, kind)
    trial_valid = bool(proc.returncode == 0 and turns > 0 and not ev_res["tamper_detected"] and ev_res["ground_truth_unittest_pass"])
    return {
        "codex_exit_code": proc.returncode,
        "trial_valid": trial_valid,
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


def main() -> None:
    ap = argparse.ArgumentParser(description="Run reproducible paired Codex A/B Token benchmark (isolated golden evaluation)")
    ap.add_argument("--model", default="gpt-6-luna")
    ap.add_argument("--reasoning", default="high")
    ap.add_argument("--out", default="./local-audit/codex-ab-results.json")
    args = ap.parse_args()

    codex = find_codex_exe()
    rg_dir = str(Path(shutil.which("rg")).parent) if shutil.which("rg") else ""
    fd_dir = str(Path(shutil.which("fd")).parent) if shutil.which("fd") else ""

    with tempfile.TemporaryDirectory(prefix="hf_codex_ab_") as td:
        root = Path(td)
        rg_cfg = root / "test.ripgreprc"
        rg_cfg.write_text(RIPGREPRC_TEXT, encoding="utf-8")

        base_env = dict(os.environ)
        # Only isolate rg/fd from control PATH — never silently strip pwsh
        clean_path = [p for p in base_env.get("PATH", "").split(os.pathsep) if p and p not in (rg_dir, fd_dir)]
        env_before = dict(base_env, PATH=os.pathsep.join(clean_path), PYTHONUTF8="1")
        env_before.pop("RIPGREP_CONFIG_PATH", None)

        env_after = dict(base_env, PYTHONUTF8="1", RIPGREP_CONFIG_PATH=str(rg_cfg))
        env_after_no_rc = dict(base_env, PYTHONUTF8="1")
        env_after_no_rc.pop("RIPGREP_CONFIG_PATH", None)

        d1b, d1a, d2b, d2a = root / "ab01_b", root / "ab01_a", root / "ab02_b", root / "ab02_a"
        create_fixture(d1b, "ab01", False, False)
        create_fixture(d1a, "ab01", True, False)
        create_fixture(d2b, "ab02", False, True)
        create_fixture(d2a, "ab02", True, False)

        p1 = "Fix the UTF-8 display_name and nested locale_overrides bug in load_user_profile, run tests, and summarize in <=3 lines."
        p2 = "Locate all references to compute_window_quota, fix the sliding-window burst bug, verify with tests, and summarize in <=3 lines."

        out = {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "model": args.model,
            "reasoning_effort": args.reasoning,
            "evaluator": "isolated_golden_stdlib_unittest",
            "experiments": [
                {"id": "AB-01", "before": run_trial(codex, args.model, args.reasoning, d1b, p1, env_before, "ab01"),
                 "after": run_trial(codex, args.model, args.reasoning, d1a, p1, env_after, "ab01")},
                {"id": "AB-02", "before": run_trial(codex, args.model, args.reasoning, d2b, p2, env_after_no_rc, "ab02"),
                 "after": run_trial(codex, args.model, args.reasoning, d2a, p2, env_after, "ab02")},
            ],
        }
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"CODEX_AB_WRITTEN={out_p}")


if __name__ == "__main__":
    main()
