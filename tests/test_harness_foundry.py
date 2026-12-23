#!/usr/bin/env python3
"""Cross-platform pure-in-memory stdlib unit tests for EarthSeek/harness-foundry (v2.2).

Zero disk writes, zero subprocess spawns (passes Python `sys.addaudithook` with blocked_events=[]).
Real end-to-end OS-sandboxed & subprocess integration tests live in `tests/test_integration_e2e.py`.
"""

from __future__ import annotations

import copy
import io
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "bench"))

import audit  # noqa: E402
import hf  # noqa: E402
import hf_common  # noqa: E402
import reconcile  # noqa: E402
import run_codex_ab_bench  # noqa: E402
import usage_baseline  # noqa: E402
import validate_repo  # noqa: E402


class TestAclPolicyParser(unittest.TestCase):
    """Ensure additive-ACL write holes, SIDs, DENY, (D), and (IO) ACEs are parsed accurately."""

    def test_catches_authenticated_users_modify(self) -> None:
        sample = (
            "C:\\Tools\\bin BUILTIN\\Administrators:(I)(OI)(CI)(F)\n"
            "               NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)\n"
            "               NT AUTHORITY\\Authenticated Users:(I)(M)\n"
            "               BUILTIN\\Users:(I)(OI)(CI)(RX)\n"
        )
        hits = reconcile.has_non_admin_write(sample)
        self.assertEqual(len(hits), 1)
        self.assertIn("Authenticated Users", hits[0])

    def test_catches_sid_modify_delete_and_wdac(self) -> None:
        sample = (
            "C:\\Tools\\bin S-1-5-11:(M)\n"
            "              S-1-5-11:(D)\n"
            "              S-1-5-11:(WDAC)\n"
            "              S-1-5-32-545:(RX)\n"
        )
        hits = reconcile.has_non_admin_write(sample)
        self.assertEqual(len(hits), 3)
        self.assertTrue(reconcile.has_rx_ace(sample, "BUILTIN\\Users"))

    def test_deny_and_inherit_only_aces_handled_accurately(self) -> None:
        sample = (
            "C:\\Tools\\bin NT AUTHORITY\\Authenticated Users:(DENY)(W)\n"
            "               BUILTIN\\Users:(DENY)(RX)\n"
            "               BUILTIN\\Users:(IO)(RX)\n"
            "               NT AUTHORITY\\SYSTEM:(OI)(CI)(F)\n"
        )
        self.assertEqual(reconcile.has_non_admin_write(sample), [])
        self.assertFalse(reconcile.has_rx_ace(sample, "BUILTIN\\Users"))

    def test_catches_orphan_sid_named_user_and_programdata_wd(self) -> None:
        sample = (
            "D:\\Python314 S-1-5-21-123456-7890-1001:(I)(OI)(CI)(M)\n"
            "C:\\Tools\\bin WORKSTATION\\alice:(OI)(CI)(M)\n"
            "C:\\ProgramData\\ripgrep BUILTIN\\Users:(I)(CI)(WD,AD,WEA,WA)\n"
            "C:\\Program Files\\Tool CREATOR OWNER:(OI)(CI)(IO)(F)\n"
        )
        hits = reconcile.has_non_admin_write(sample)
        self.assertEqual(len(hits), 3)
        self.assertTrue(any("alice" in h for h in hits))

    def test_hardened_template_has_zero_non_admin_writes(self) -> None:
        hardened = (
            "C:\\Tools\\bin NT AUTHORITY\\SYSTEM:(OI)(CI)(F)\n"
            "               BUILTIN\\Administrators:(OI)(CI)(F)\n"
            "               BUILTIN\\Users:(OI)(CI)(RX)\n"
            "               CodexSandboxUsers:(OI)(CI)(RX)\n"
            "               APPLICATION PACKAGE AUTHORITY\\ALL APPLICATION PACKAGES:(OI)(CI)(RX)\n"
            "               APPLICATION PACKAGE AUTHORITY\\ALL RESTRICTED APPLICATION PACKAGES:(OI)(CI)(RX)\n"
        )
        self.assertEqual(reconcile.has_non_admin_write(hardened), [])
        self.assertTrue(reconcile.has_rx_ace(hardened, "BUILTIN\\Users"))
        self.assertTrue(reconcile.has_rx_ace(hardened, "CodexSandboxUsers"))
        self.assertTrue(reconcile.has_rx_ace(hardened, "ALL APPLICATION PACKAGES"))


class TestPortabilityAndRedaction(unittest.TestCase):
    """Ensure the public desired-state spec has zero machine-specific hardcoding and redacts PII."""

    def test_desired_state_spec_has_zero_hardcoded_drive_letters_or_users(self) -> None:
        raw = (REPO_ROOT / "spec" / "desired-state.json").read_text(encoding="utf-8")
        doc = json.loads(raw)
        self.assertEqual(doc["schema_version"], "2.1")
        self.assertIsNone(re.search(r"[D-Zd-z]:\\\\", raw), "Portable spec must not hardcode non-C: drive letters")
        self.assertIsNone(re.search(r"C:\\\\Users\\\\(?!<user>)", raw, re.I))

    def test_redact_scrubs_userprofile_username_and_hostname(self) -> None:
        fake_user = "AliceSmith"
        fake_profile = "\\".join(["C:", "Users", fake_user])
        fake_env = {
            "USERPROFILE": fake_profile,
            "USERNAME": fake_user,
            "COMPUTERNAME": "WORKSTATION-99",
        }
        with mock.patch.dict(os.environ, fake_env, clear=False):
            sample = f"{fake_profile}\\.workbuddy\\settings.json on WORKSTATION-99 by {fake_user}"
            scrubbed = reconcile.redact(sample)
            self.assertNotIn(fake_user, scrubbed)
            self.assertNotIn("WORKSTATION-99", scrubbed)
            self.assertIn("%USERPROFILE%", scrubbed)
            self.assertIn("<HOST>", scrubbed)

    def test_resolve_auto_path_literal_and_unknown_token(self) -> None:
        self.assertEqual(reconcile.resolve_auto_path(r"C:\Tools\bin"), Path(r"C:\Tools\bin"))
        self.assertIsNone(reconcile.resolve_auto_path("auto:nonexistent_token"))


class TestReconcilerInvariants(unittest.TestCase):
    """Regression tests for Codex H1, H3, H4, H5, M5 counterexamples."""

    def test_ini_section_aware_parse_and_in_place_upsert(self) -> None:
        original = (
            "[wsl2]\n"
            "memory=8GB\n"
            "localhostForwarding=true\n\n"
            "[general]\n"
            "instanceIdleTimeout=60000\n"
        )
        updated = reconcile.upsert_ini_sections(
            original,
            {
                "wsl2": {"localhostForwarding": "false"},
                "experimental": {"autoMemoryReclaim": "gradual", "sparseVhd": "true"},
            },
        )
        parsed = reconcile.parse_ini_sections(updated)
        self.assertEqual(parsed["wsl2"]["localhostforwarding"], "false")
        self.assertEqual(parsed["wsl2"]["memory"], "8GB")
        self.assertNotIn("automemoryreclaim", parsed["general"])
        self.assertEqual(parsed["experimental"]["automemoryreclaim"], "gradual")
        self.assertEqual(parsed["experimental"]["sparsevhd"], "true")

    def test_write_probe_disk_full_write_protect_and_sharing_violation_not_acl_refusal(self) -> None:
        # On Windows, WinError 19 (WRITE_PROTECT) & 32 (SHARING_VIOLATION) map to PermissionError!
        for cls, code in ((OSError, 112), (PermissionError, 19), (PermissionError, 32)):
            err = cls(f"Err {code}")
            err.winerror = code
            with mock.patch("os.open", side_effect=err):
                refused, reason = reconcile._exclusive_write_probe(Path("."))
            self.assertFalse(refused, f"{cls.__name__} WinError {code} must NOT count as ACL refusal")
            self.assertIn(f"Unexpected_OSError_{code}", reason)

        # True Windows WinError 5 (Access Denied) counts as refusal
        err5 = PermissionError("Access denied")
        err5.winerror = 5
        with mock.patch("os.open", side_effect=err5):
            refused5, reason5 = reconcile._exclusive_write_probe(Path("."))
        self.assertTrue(refused5)
        self.assertEqual(reason5, "AccessDenied_WinError_5")

    def test_write_probe_posix_permission_error_is_refusal(self) -> None:
        with mock.patch("os.open", side_effect=PermissionError("Access denied")):
            refused, reason = reconcile._exclusive_write_probe(Path("."))
        self.assertTrue(refused)
        self.assertEqual(reason, "PermissionError_AccessDenied")

    def test_run_verify_fails_closed_when_write_dac_unknown_on_non_elevated_windows(self) -> None:
        mini_spec = {
            "protected_readonly_dirs": [{"id": "tools_bin", "path": r"C:\Tools\bin", "negative_write_refusal": True}],
            "private_user_cache_dirs": [],
            "path_hygiene": {"forbid_machine_drive_root": True, "forbid_user_drive_root": True, "required_machine_entries": []},
            "winget_mirror_sync": {"tools_dir": r"C:\Tools\bin", "tools": [], "require_sha256_match": True, "preserve_winget_originals": True},
            "ripgrep_config": {"machine_path": r"C:\ProgramData\ripgrep\ripgreprc", "required_flags": []},
            "workbuddy_hygiene": {"optional_if_not_installed": True, "forbid_skill_overrides": []},
            "dsh_hygiene": {"optional_if_not_installed": True},
            "opencode_hygiene": {"optional_if_not_installed": True},
            "wsl_and_antigravity": {"optional_if_no_wsl": True, "wslconfig_required": {}},
        }
        fake_tools_dir = Path(r"C:\Tools\bin")
        with (
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": [], "checks": {"verification_gaps": {"unverified_mirrors": [], "unknown_groups": [], "unknown_write_dac": []}}}),
            mock.patch.object(reconcile.os, "name", "nt"),
            mock.patch.object(reconcile, "is_windows_process_elevated", return_value=False),
            mock.patch.object(reconcile, "is_windows_appcontainer_token", return_value=False),
            mock.patch.object(reconcile, "resolve_auto_path", return_value=fake_tools_dir),
            mock.patch.object(Path, "is_dir", return_value=True),
            mock.patch.object(reconcile, "is_per_user_profile_dir", return_value=False),
            mock.patch.object(reconcile, "_exclusive_write_probe", return_value=(True, "AccessDenied_WinError_5")),
            mock.patch.object(reconcile, "check_windows_write_dac", return_value=None),
            mock.patch.object(reconcile, "get_fresh_path_string", return_value=""),
            mock.patch.object(reconcile, "read_reg_env", return_value=""),
            mock.patch("shutil.which", return_value=None),
        ):
            res = reconcile.run_verify(mini_spec)
        self.assertFalse(res["verify"]["all_write_refusals_passed"])
        self.assertIn("tools_bin", res["checks"]["verification_gaps"]["unknown_write_dac"])

    def test_run_verify_detects_same_sid_appcontainer_isolated_uv_cache(self) -> None:
        mini_spec = {
            "protected_readonly_dirs": [],
            "private_user_cache_dirs": [{"id": "uv_cache", "path": r"C:\fake-uv-cache", "forbid_other_users": True}],
            "path_hygiene": {"forbid_machine_drive_root": True, "forbid_user_drive_root": True, "required_machine_entries": []},
            "winget_mirror_sync": {"tools_dir": r"C:\Tools\bin", "tools": [], "require_sha256_match": True, "preserve_winget_originals": True},
            "ripgrep_config": {"machine_path": r"C:\ProgramData\ripgrep\ripgreprc", "required_flags": []},
            "workbuddy_hygiene": {"optional_if_not_installed": True, "forbid_skill_overrides": []},
            "dsh_hygiene": {"optional_if_not_installed": True},
            "opencode_hygiene": {"optional_if_not_installed": True},
            "wsl_and_antigravity": {"optional_if_no_wsl": True, "wslconfig_required": {}},
        }
        with (
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": [], "checks": {"verification_gaps": {"unverified_mirrors": [], "unknown_groups": [], "unknown_write_dac": []}}}),
            mock.patch.object(reconcile, "is_windows_process_elevated", return_value=False),
            mock.patch.object(reconcile, "is_windows_appcontainer_token", return_value=True),
            mock.patch.object(reconcile, "get_current_process_user_sid", return_value="S-1-5-21-999-1001"),
            mock.patch.object(reconcile, "get_windows_path_owner_sid", return_value="S-1-5-21-999-1001"),
            mock.patch.object(Path, "is_dir", return_value=True),
            mock.patch.object(reconcile, "_exclusive_write_probe", return_value=(True, "AccessDenied_WinError_5")),
            mock.patch.object(reconcile, "get_fresh_path_string", return_value=""),
            mock.patch.object(reconcile, "read_reg_env", return_value=""),
            mock.patch("shutil.which", return_value=None),
        ):
            res = reconcile.run_verify(mini_spec)
        self.assertEqual(res["verify"]["user_uv_cache_status"], "isolated_inside_appcontainer")

    def test_write_probe_closes_and_unlinks_when_write_fails_after_open(self) -> None:
        with (
            mock.patch("os.open", return_value=42),
            mock.patch("os.write", side_effect=PermissionError("post-open write fail")),
            mock.patch("os.close") as m_close,
            mock.patch.object(Path, "unlink") as m_unlink,
        ):
            refused, reason = reconcile._exclusive_write_probe(Path("."))
        self.assertFalse(refused)
        self.assertIn("WRITE_UNEXPECTEDLY_SUCCEEDED", reason)
        m_close.assert_called_once_with(42)
        m_unlink.assert_called_once()

    def test_run_verify_invokes_absolute_path_and_handles_missing_uv_cache(self) -> None:
        mini_spec = {
            "protected_readonly_dirs": [],
            "private_user_cache_dirs": [{"id": "uv_cache", "path": "auto:uv_cache", "forbid_other_users": True}],
            "path_hygiene": {"forbid_machine_drive_root": True, "forbid_user_drive_root": True, "required_machine_entries": []},
            "winget_mirror_sync": {"tools_dir": r"C:\Tools\bin", "tools": [], "require_sha256_match": True, "preserve_winget_originals": True},
            "ripgrep_config": {"machine_path": r"C:\ProgramData\ripgrep\ripgreprc", "required_flags": []},
            "workbuddy_hygiene": {"optional_if_not_installed": True, "forbid_skill_overrides": []},
            "dsh_hygiene": {"optional_if_not_installed": True},
            "opencode_hygiene": {"optional_if_not_installed": True},
            "wsl_and_antigravity": {"optional_if_no_wsl": True, "wslconfig_required": {}},
        }
        invoked_cmds: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            invoked_cmds.append(list(cmd))
            m = mock.MagicMock()
            m.returncode = 0
            m.stdout = "1.0.0\n"
            m.stderr = ""
            return m

        with (
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": [], "checks": {"verification_gaps": {"unverified_mirrors": [], "unknown_groups": []}}}),
            mock.patch.object(reconcile, "get_fresh_path_string", return_value=r"C:\Tools\bin"),
            mock.patch.object(reconcile, "read_reg_env", return_value=""),
            mock.patch.object(reconcile, "resolve_auto_path", return_value=None),
            mock.patch("shutil.which", side_effect=lambda c, path=None: rf"C:\Tools\bin\{c}.exe" if c == "rg" else None),
            mock.patch("subprocess.run", side_effect=fake_run),
        ):
            res = reconcile.run_verify(mini_spec)

        self.assertIsNone(res["verify"]["all_write_refusals_passed"])
        self.assertEqual(res["verify"]["user_uv_cache_status"], "skipped_missing")
        self.assertEqual(invoked_cmds[0][0], r"C:\Tools\bin\rg.exe")

    def test_run_verify_detects_non_owner_isolated_uv_cache(self) -> None:
        mini_spec = {
            "protected_readonly_dirs": [],
            "private_user_cache_dirs": [{"id": "uv_cache", "path": r"C:\fake-uv-cache", "forbid_other_users": True}],
            "path_hygiene": {"forbid_machine_drive_root": True, "forbid_user_drive_root": True, "required_machine_entries": []},
            "winget_mirror_sync": {"tools_dir": r"C:\Tools\bin", "tools": [], "require_sha256_match": True, "preserve_winget_originals": True},
            "ripgrep_config": {"machine_path": r"C:\ProgramData\ripgrep\ripgreprc", "required_flags": []},
            "workbuddy_hygiene": {"optional_if_not_installed": True, "forbid_skill_overrides": []},
            "dsh_hygiene": {"optional_if_not_installed": True},
            "opencode_hygiene": {"optional_if_not_installed": True},
            "wsl_and_antigravity": {"optional_if_no_wsl": True, "wslconfig_required": {}},
        }
        with (
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": [], "checks": {"verification_gaps": {"unverified_mirrors": [], "unknown_groups": []}}}),
            mock.patch.object(reconcile, "is_windows_process_elevated", return_value=False),
            mock.patch.object(reconcile, "get_current_process_user_sid", return_value="S-1-5-21-999-1002"),
            mock.patch.object(reconcile, "get_windows_path_owner_sid", return_value="S-1-5-21-999-1001"),
            mock.patch.object(Path, "is_dir", return_value=True),
            mock.patch.object(reconcile, "_exclusive_write_probe", return_value=(True, "PermissionError_AccessDenied")),
            mock.patch.object(reconcile, "get_fresh_path_string", return_value=""),
            mock.patch.object(reconcile, "read_reg_env", return_value=""),
            mock.patch("shutil.which", return_value=None),
        ):
            res = reconcile.run_verify(mini_spec)
        self.assertEqual(res["verify"]["user_uv_cache_status"], "isolated_from_non_owner")

    def test_strip_jsonc_comments_and_trailing_commas_ignores_nested_shell(self) -> None:
        jsonc = (
            '{\n'
            '  // "shell": "pwsh"\n'
            '  /* "shell": "pwsh" */\n'
            '  "url": "https://example.invalid/api,}",\n'
            '  "nested": { "shell": "pwsh", },\n'
            '  "shell": "cmd",\n'
            '}\n'
        )
        c1 = hf_common.strip_jsonc_comments(jsonc)
        c2 = reconcile.strip_jsonc_comments(jsonc)
        c3 = audit._strip_jsonc_simple(jsonc)
        self.assertEqual(c1, c2)
        self.assertEqual(c1, c3)
        parsed = hf_common.loads_jsonc(jsonc)
        assert isinstance(parsed, dict)
        self.assertEqual(parsed["url"], "https://example.invalid/api,}")
        self.assertEqual(parsed["shell"], "cmd")
        self.assertEqual(parsed["nested"]["shell"], "pwsh")


class TestAuditAndBenchmarkSafety(unittest.TestCase):
    """Regression tests for Codex B2, H7, H8 counterexamples."""

    def test_step6_regression_and_scope_change_badges(self) -> None:
        # True regression on same denominator
        before = {"checks_passed": 1, "verifiable_count": 1, "detected_count": 1}
        after_reg = {"checks_passed": 0, "verifiable_count": 1, "detected_count": 1}
        rows_zh, badge_zh = audit.build_step_rows("step6_harnesses", before, after_reg, "zh")
        rows_en, badge_en = audit.build_step_rows("step6_harnesses", before, after_reg, "en")
        self.assertEqual(badge_zh, "已回退")
        self.assertEqual(badge_en, "Regressed")
        self.assertEqual(rows_zh[0]["tone"], "warn")

        # Denominator change (1/1 -> 2/4 and 1/1 -> 0/0) MUST report Scope Changed, never Improved/Regressed
        after_grow = {"checks_passed": 2, "verifiable_count": 4, "detected_count": 4}
        _, badge_grow_en = audit.build_step_rows("step6_harnesses", before, after_grow, "en")
        _, badge_grow_zh = audit.build_step_rows("step6_harnesses", before, after_grow, "zh")
        self.assertEqual(badge_grow_en, "Scope Changed")
        self.assertEqual(badge_grow_zh, "范围变更")

        after_zero = {"checks_passed": 0, "verifiable_count": 0, "detected_count": 0}
        _, badge_zero_en = audit.build_step_rows("step6_harnesses", before, after_zero, "en")
        self.assertEqual(badge_zero_en, "Scope Changed")

    def test_step5_wsl_query_failure_and_malformed_output(self) -> None:
        with (
            mock.patch("platform.system", return_value="Windows"),
            mock.patch("shutil.which", return_value=r"C:\Windows\System32\wsl.exe"),
            mock.patch.object(audit, "_list_wsl_distros", return_value=(False, [])),
        ):
            res = audit.probe_step5_wsl2()
        self.assertFalse(res["query_ok"])
        self.assertIsNone(res["installed"])

        # Malformed 2-field, non-numeric, and out-of-range boolean (>1) probe output MUST NOT inflate checks_passed
        for bad_out in (b"0|1\n", b"0|bad|1|1\n", b"0|2|1|1\n"):
            fake_p = mock.MagicMock(returncode=0, stdout=bad_out)
            with (
                mock.patch("platform.system", return_value="Windows"),
                mock.patch("shutil.which", return_value=r"C:\Windows\System32\wsl.exe"),
                mock.patch.object(audit, "_list_wsl_distros", return_value=(True, ["SecretCorpDistro"])),
                mock.patch("subprocess.run", return_value=fake_p),
            ):
                res_bad = audit.probe_step5_wsl2("SecretCorpDistro")
            self.assertFalse(res_bad["query_ok"])
            self.assertFalse(res_bad["probed"])
            self.assertNotIn("SecretCorpDistro", json.dumps(res_bad))

        # Valid probe output redacts custom distro name in saved baseline JSON
        ok_p = mock.MagicMock(returncode=0, stdout=b"0|1|1|1\n")
        with (
            mock.patch("platform.system", return_value="Windows"),
            mock.patch("shutil.which", return_value=r"C:\Windows\System32\wsl.exe"),
            mock.patch.object(audit, "_list_wsl_distros", return_value=(True, ["SecretCorpDistro"])),
            mock.patch("subprocess.run", return_value=ok_p),
        ):
            res_ok = audit.probe_step5_wsl2("SecretCorpDistro")
        self.assertTrue(res_ok["query_ok"])
        self.assertEqual(res_ok["checks_passed"], 4)
        self.assertEqual(res_ok["checks_total"], 4)
        self.assertNotIn("SecretCorpDistro", json.dumps(res_ok))

    def test_isolated_evaluator_rejects_agent_test_tampering_and_head_commit(self) -> None:
        fake_status = mock.MagicMock(returncode=0, stdout=" M src/app/rate_limiter.py\n M tests/test_rate_limiter.py\n")
        with mock.patch("subprocess.run", return_value=fake_status):
            ev = run_codex_ab_bench.evaluate_patch_isolated(Path("."), "ab02")
        self.assertTrue(ev["tamper_detected"])
        self.assertFalse(ev["ground_truth_unittest_pass"])
        self.assertIn("tests/test_rate_limiter.py", ev["unexpected_modifications"])

        fake_head = mock.MagicMock(returncode=0, stdout="new_commit_oid_abc\n")
        with mock.patch("subprocess.run", return_value=fake_head):
            ev_head = run_codex_ab_bench.evaluate_patch_isolated(Path("."), "ab02", base_commit_oid="orig_oid_123")
        self.assertTrue(ev_head["tamper_detected"])
        self.assertIn("git_head_changed", ev_head["unexpected_modifications"])

    def test_validate_repo_ab_gate_rejects_conflicts_and_invalid_flags(self) -> None:
        base_doc = json.loads((REPO_ROOT / "data" / "comparisons" / "codex-ab-token-runs.json").read_text(encoding="utf-8"))
        cases = [
            {"ground_truth_pytest_pass": True, "ground_truth_unittest_pass": False},
            {"ground_truth_unittest_pass": True, "trial_valid": False},
            {"ground_truth_unittest_pass": True, "tamper_detected": True},
            {"ground_truth_unittest_pass": True, "codex_exit_code": 1},
            {"ground_truth_unittest_pass": True, "turns": 0},
            {"ground_truth_unittest_pass": True, "eval_sandbox": "unavailable_fail_closed"},
            {"ground_truth_unittest_pass": True, "eval_sandbox": "unsandboxed_opt_in"},
        ]
        for patch_arm in cases:
            doc = copy.deepcopy(base_doc)
            doc["experiments"][0]["after"].update(patch_arm)
            errs: list[str] = []
            validate_repo.check_ab_runs(doc, errs)
            self.assertTrue(errs, f"Validator failed to reject invalid arm payload: {patch_arm}")

        # v2 schema MUST also reject missing eval_sandbox
        doc_v2 = copy.deepcopy(base_doc)
        doc_v2["schema_version"] = "2.1.0"
        for ex in doc_v2["experiments"]:
            for arm_k in ("before", "after"):
                ex[arm_k]["ground_truth_unittest_pass"] = True
                ex[arm_k]["trial_valid"] = True
                ex[arm_k]["tamper_detected"] = False
                ex[arm_k]["codex_exit_code"] = 0
                ex[arm_k].pop("eval_sandbox", None)
        errs_v2: list[str] = []
        validate_repo.check_ab_runs(doc_v2, errs_v2)
        self.assertTrue(errs_v2, "v2 validator MUST reject missing eval_sandbox")

    def test_run_trial_marks_unsandboxed_opt_in_not_certified_valid(self) -> None:
        fake_proc = mock.MagicMock(
            returncode=0,
            stdout='{"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":20,"output_tokens":10}}\n',
        )
        fake_ev = {
            "modified_files": ["src/app/profile.py"],
            "unexpected_modifications": [],
            "tamper_detected": False,
            "eval_sandbox": "unsandboxed_opt_in",
            "ground_truth_unittest_pass": True,
        }
        with (
            mock.patch("subprocess.run", return_value=fake_proc),
            mock.patch.object(run_codex_ab_bench, "evaluate_patch_isolated", return_value=fake_ev),
        ):
            res = run_codex_ab_bench.run_trial(
                Path("codex.exe"), "m", "high", Path("."), "prompt", {}, "ab01", allow_unsandboxed_eval=True
            )
        self.assertFalse(res["trial_valid"])
        self.assertFalse(res["os_sandbox_verified"])
        self.assertTrue(res["unsandboxed_debug_pass"])

    def test_validate_repo_provenance_rejects_tampered_step_values(self) -> None:
        step_doc = json.loads((REPO_ROOT / "data" / "comparisons" / "step-before-after.json").read_text(encoding="utf-8"))
        t0_doc = json.loads(
            (REPO_ROOT / "data" / "benchmarks" / "tier0" / "2026-12-07_win11-26100-4652_historical-audit.json").read_text(encoding="utf-8")
        )
        t0_map = {t0_doc["run_id"]: t0_doc}

        # Clean doc passes
        clean_errs: list[str] = []
        validate_repo.check_step_comparisons_provenance(step_doc, t0_map, REPO_ROOT, clean_errs)
        self.assertEqual(clean_errs, [])

        # Mutate Step 2 after_val -> 999 (report-backed provenance must fail!)
        bad_s2 = copy.deepcopy(step_doc)
        bad_s2["steps"][1]["rows"][0]["after_val"] = 999.0
        errs2: list[str] = []
        validate_repo.check_step_comparisons_provenance(bad_s2, t0_map, REPO_ROOT, errs2)
        self.assertTrue(errs2)

        # Mutate Step 5 after_val -> 999 (tier0_json provenance must fail!)
        bad_s5 = copy.deepcopy(step_doc)
        bad_s5["steps"][3]["rows"][0]["after_val"] = 999.0
        errs5: list[str] = []
        validate_repo.check_step_comparisons_provenance(bad_s5, t0_map, REPO_ROOT, errs5)
        self.assertTrue(errs5)


class TestRepoStructureInvariants(unittest.TestCase):
    """Verify key public assets parse cleanly, stay synchronized, and leak zero private configs."""

    def test_all_json_datasets_and_schemas_parse(self) -> None:
        for folder in ("schemas", "spec", "data"):
            for p in (REPO_ROOT / folder).rglob("*.json"):
                with self.subTest(file=str(p.relative_to(REPO_ROOT))):
                    json.loads(p.read_text(encoding="utf-8"))

    def test_skills_count_and_frontmatter(self) -> None:
        skills_root = REPO_ROOT / ".agents" / "skills"
        skills = sorted(d.name for d in skills_root.iterdir() if d.is_dir())
        self.assertGreaterEqual(len(skills), 4)
        for s in skills:
            txt = (skills_root / s / "SKILL.md").read_text(encoding="utf-8")
            self.assertRegex(txt, re.compile(rf"^name:\s*{re.escape(s)}$", re.M), msg=f"name mismatch in {s}")
            self.assertLess(len(txt.splitlines()), 300)

    def test_seven_harnesses_covered_including_opencode(self) -> None:
        expected = {"antigravity", "codex", "deepseek-harness", "workbuddy", "opencode", "zcode", "claude-code"}
        matrix = json.loads((REPO_ROOT / "data" / "compatibility" / "harnesses-matrix.json").read_text(encoding="utf-8"))
        matrix_ids = {e["harness_id"] for e in matrix["entries"]}
        self.assertTrue(expected.issubset(matrix_ids), f"Missing harnesses in matrix: {expected - matrix_ids}")
        for entry in matrix["entries"]:
            doc_path = entry.get("doc_path")
            if doc_path:
                self.assertTrue((REPO_ROOT / doc_path).is_file(), f"Missing harness guide: {doc_path}")
        playbooks = json.loads((REPO_ROOT / "data" / "playbooks" / "optimization-playbooks.json").read_text(encoding="utf-8"))
        pb_scopes = {item["scope"] for item in playbooks["items"]}
        self.assertTrue(expected.issubset(pb_scopes), f"Missing harness playbooks: {expected - pb_scopes}")

    def test_public_files_have_no_private_plugins_or_workstation_bans(self) -> None:
        forbidden = [
            "dsh-purge",
            "dsh-hooks-bridge",
            "dsh_isolation",
            "redteamOnly",
            "红队",
            "ghidra/ENABLE",
            "ledger.jsonl",
            "prompt-inject.md",
            "excluded_harnesses",
            "启动密码",
            "禁启",
            "零启动禁令",
            "WorkBuddyAutoSignin",
            "WorkBuddyClaimPoll",
            "WorkBuddyGrowthPoll",
            "dsh-asar-swap",
        ]
        scan_targets = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "README.en.md",
            REPO_ROOT / "llms.txt",
            REPO_ROOT / "STATUS.md",
            REPO_ROOT / "CHANGELOG.md",
            REPO_ROOT / "ROADMAP.md",
        ]
        for folder in ("spec", "schemas", "scripts", "extras", "data", ".agents", "docs"):
            base = REPO_ROOT / folder
            if base.is_dir():
                for p in base.rglob("*"):
                    if p.is_file() and p.suffix.lower() in {".md", ".json", ".py", ".ps1", ".sh"}:
                        scan_targets.append(p)
        hits: list[str] = []
        for p in scan_targets:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for term in forbidden:
                if term in txt:
                    hits.append(f"{p.relative_to(REPO_ROOT)}:{term}")
        self.assertEqual(hits, [], f"Private workstation/plugin details leaked into public repo: {hits}")


class TestUnifiedThreeStageCli(unittest.TestCase):
    """Pure in-memory regression tests for scripts/hf.py (Diagnose -> Plan -> Local Verify)."""

    def test_verify_rejects_removed_backends_with_migration_guidance(self) -> None:
        import argparse

        cases = [
            ("hyperv-vm", "extras/hyperv-home/enable_hyperv_home.py"),
            ("windows-sandbox", "ADR-011"),
            ("wsl2-clone", "ADR-011"),
            ("unknown-backend", "--backend local"),
        ]
        for backend, expected_hint in cases:
            err_buf = io.StringIO()
            args = argparse.Namespace(
                spec=reconcile.DEFAULT_SPEC,
                backend=backend,
                strict=False,
                lang="en",
                as_json=False,
            )
            with mock.patch("sys.stderr", err_buf):
                rc = hf.cmd_verify(args)
            self.assertEqual(rc, 2, f"Expected exit 2 for removed/unknown backend '{backend}'")
            self.assertIn(expected_hint, err_buf.getvalue())

    def test_build_progressive_plan_user_tier_has_zero_admin_items(self) -> None:
        fake_snap = {
            "steps": {
                "step1_shell": {"checks_passed": 0, "checks_total": 2, "blocker": True, "pwsh_install_type": "MSIX", "version": "7.7.0"},
                "step2_search": {"checks_passed": 0, "checks_total": 3},
                "step3_encoding_git": {"checks_passed": 0, "checks_total": 4},
                "step4_uv_rules": {"checks_passed": 0, "checks_total": 3},
                "step5_wsl2": {"installed": True, "probed": False, "distros": 1, "checks_passed": 0, "checks_total": 4},
                "step6_harnesses": {"detected": [{"id": "codex", "name": "OpenAI Codex", "status": "needs_fix", "ready": False}], "checks_passed": 0, "checks_total": 1},
            }
        }
        fake_plan = {
            "drift_count": 2,
            "host_defect_count": 1,
            "layout_not_adopted_count": 1,
            "drifts": [
                {"domain": "workbuddy", "id": "skill_overrides", "scope": "user", "category": "host_defect", "detail": "x"},
                {"domain": "acl", "id": "tools_bin", "scope": "admin", "category": "layout_not_adopted", "detail": "y"},
            ],
        }
        user_items = hf.build_progressive_plan(fake_snap, fake_plan, tier="user", lang="en")
        self.assertTrue(user_items)
        self.assertTrue(all(not it["requires_admin"] for it in user_items), "User tier MUST remain 100% Zero-UAC")
        p0_items = hf.build_progressive_plan(fake_snap, fake_plan, tier="p0", lang="en")
        self.assertTrue(any(it["id"] == "step1_shell" for it in p0_items))

    def test_preflight_ps1_handles_execution_policy_security_exception_and_hubs_exist(self) -> None:
        pf = (REPO_ROOT / ".agents" / "skills" / "windows-agent-preflight" / "scripts" / "preflight.ps1").read_text(encoding="utf-8")
        self.assertIn("System.Security.SecurityException", pf)
        self.assertIn("unavailable_access_denied", pf)
        for hub in (
            "docs/TROUBLESHOOTING.md",
            "docs/AGENT_RULES_AND_CONSTRAINTS.md",
            "docs/AUTOMATION_AND_STANDARDS.md",
        ):
            self.assertTrue((REPO_ROOT / hub).is_file(), f"Missing layered hub: {hub}")

    def test_plan_locks_powershell_wix_sets_fscache_omits_global_fsmonitor_and_self_verifies(self) -> None:
        fake_snap = {
            "steps": {
                "step1_shell": {"checks_passed": 0, "checks_total": 2, "blocker": True, "pwsh_install_type": "MSIX", "version": "7.7.1"},
                "step2_search": {"checks_passed": 0, "checks_total": 3, "rg_found": False, "fd_found": False, "ripgreprc_max_columns": False},
                "step3_encoding_git": {"checks_passed": 0, "checks_total": 4, "pythonutf8": False, "git_quotepath_false": False, "git_longpaths_true": False, "git_fscache_true": False},
                "step4_uv_rules": {"checks_passed": 0, "checks_total": 2, "uv_found": False, "uv_cache_dir_set": False, "target_repo_checked": False},
                "step5_wsl2": {"installed": False, "probed": False, "distros": 0, "checks_passed": 0, "checks_total": 4},
                "step6_harnesses": {"detected": [{"id": "codex", "name": "OpenAI Codex", "status": "needs_fix", "ready": False}], "checks_passed": 0, "checks_total": 1},
            }
        }
        empty_plan = {"drift_count": 0, "host_defect_count": 0, "layout_not_adopted_count": 0, "drifts": []}
        all_items = hf.build_progressive_plan(fake_snap, empty_plan, tier="all", lang="en")
        by_id = {it["id"]: it for it in all_items}

        # 1. PowerShell install MUST lock 7.6.10.0 and WinGet wix installer-type
        self.assertIn("--version 7.6.10.0", by_id["step1_shell"]["apply_cmd"])
        self.assertIn("--installer-type wix", by_id["step1_shell"]["apply_cmd"])
        self.assertIn("--scope machine", by_id["step1_shell"]["apply_cmd"])

        # 2. Step 2 MUST actually write .ripgreprc and set RIPGREP_CONFIG_PATH, and warn when Codex is detected
        self.assertIn(".ripgreprc", by_id["step2_search"]["apply_cmd"])
        self.assertIn("--max-columns=150", by_id["step2_search"]["apply_cmd"])
        self.assertIn("RIPGREP_CONFIG_PATH", by_id["step2_search"]["apply_cmd"])
        self.assertIn("Codex", by_id["step2_search"]["why"])

        # 3. Step 3 MUST set core.fscache true (state-preserving) and MUST NOT globally enable core.fsmonitor (EV-CX01)
        self.assertIn("k='core.fscache';v='true'", by_id["step3_encoding_git"]["apply_cmd"])
        self.assertIn("git config --global $p.k $p.v", by_id["step3_encoding_git"]["apply_cmd"])
        self.assertNotIn("core.fsmonitor", by_id["step3_encoding_git"]["apply_cmd"])
        self.assertIn("Remove-Item ('Env:' + $e.key)", by_id["step3_encoding_git"]["rollback"])

        # 2b. Step 2 MUST back up & append to existing .ripgreprc without overwriting, and clear session $env: on rollback
        self.assertIn(".hf-bak", by_id["step2_search"]["apply_cmd"])
        self.assertIn("Remove-Item Env:RIPGREP_CONFIG_PATH", by_id["step2_search"]["rollback"])

        # 4. Step 4 MUST set UV_CACHE_DIR and install uv when missing
        self.assertIn("astral-sh.uv", by_id["step4_uv_rules"]["apply_cmd"])
        self.assertIn("UV_CACHE_DIR", by_id["step4_uv_rules"]["apply_cmd"])

        # 5. NO verify_cmd may depend on an uncreated ./local-audit/baseline.json
        for it in all_items:
            self.assertNotIn("local-audit/baseline.json", it["verify_cmd"], f"Broken baseline verify_cmd in {it['id']}")

        # 6. Omitting --target-repo MUST NOT silently audit harness-foundry's own AGENTS.md
        with mock.patch.object(audit.shutil, "which", return_value=None), mock.patch.dict(os.environ, {}, clear=True):
            s4 = audit.probe_step4_uv_rules(None)
        self.assertFalse(s4["target_repo_checked"])
        self.assertIsNone(s4["agents_md_concise"])
        self.assertEqual(s4["checks_total"], 2)

        # 7. All User env restorations (step2/step3/step4/dsh) MUST pass [NullString]::Value when original is null
        dsh_snap = copy.deepcopy(fake_snap)
        dsh_snap["steps"]["step6_harnesses"]["detected"] = [
            {"id": "dsh", "name": "DeepSeek Harness (DSH)", "status": "needs_fix", "ready": False}
        ]
        dsh_plan = {
            "drift_count": 1,
            "host_defect_count": 1,
            "layout_not_adopted_count": 0,
            "drifts": [{"domain": "workbuddy", "id": "skill_overrides", "scope": "user", "category": "host_defect", "detail": "x"}],
        }
        dsh_items = {it["id"]: it for it in hf.build_progressive_plan(dsh_snap, dsh_plan, tier="all", lang="en")}
        for sid in ("step2_search", "step3_encoding_git", "step4_uv_rules", "harness_dsh"):
            self.assertIn("[NullString]::Value", dsh_items[sid]["rollback"], f"{sid} rollback missing [NullString]::Value")
            self.assertIn("$prev =", dsh_items[sid]["apply_cmd"], f"{sid} apply_cmd missing state-file merge")
        self.assertIn("$prev =", dsh_items["reconcile_user_drifts"]["apply_cmd"])
        self.assertIn("post_sha256", dsh_items["reconcile_user_drifts"]["apply_cmd"])
        self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", dsh_items["reconcile_user_drifts"]["rollback"])
        self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", dsh_items["step2_search"]["rollback"])
        self.assertIn("ROLLBACK_ABORTED_MODIFIED_FILE", dsh_items["step4_uv_rules"]["rollback"])

        # 8. Target repo with GEMINI.md/CODEBUDDY.md MUST NOT auto-move or generate generic AGENTS.md
        gemini_only_snap = copy.deepcopy(fake_snap)
        gemini_only_snap["steps"]["step4_uv_rules"] = {
            "uv_found": True,
            "uv_cache_dir_set": True,
            "target_repo_checked": True,
            "agents_md_lines": 0,
            "agents_md_concise": False,
            "no_duplicate_rule_files": False,
            "duplicate_rule_files": ["GEMINI.md"],
            "checks_passed": 2,
            "checks_total": 4,
        }
        g_items = {
            it["id"]: it
            for it in hf.build_progressive_plan(gemini_only_snap, empty_plan, tier="user", lang="en", target_repo=Path("demo"))
        }
        self.assertTrue(g_items["step4_uv_rules"]["manual_confirmation_required"])
        self.assertNotIn("Move-Item", g_items["step4_uv_rules"]["apply_cmd"])
        self.assertNotIn("WriteAllText($agentsFile", g_items["step4_uv_rules"]["apply_cmd"])
        self.assertIn("Write-Warning", g_items["step4_uv_rules"]["apply_cmd"])

        both_rules_snap = copy.deepcopy(gemini_only_snap)
        both_rules_snap["steps"]["step4_uv_rules"]["agents_md_lines"] = 12
        both_rules_snap["steps"]["step4_uv_rules"]["agents_md_concise"] = True
        both_rules_snap["steps"]["step4_uv_rules"]["duplicate_rule_files"] = ["CODEBUDDY.md"]
        both_rules_snap["steps"]["step4_uv_rules"]["checks_passed"] = 3
        b_items = {
            it["id"]: it
            for it in hf.build_progressive_plan(both_rules_snap, empty_plan, tier="user", lang="en", target_repo=Path("demo"))
        }
        self.assertTrue(b_items["step4_uv_rules"]["manual_confirmation_required"])
        self.assertNotIn("Move-Item", b_items["step4_uv_rules"]["apply_cmd"])
        self.assertIn("Contents may differ", b_items["step4_uv_rules"]["apply_cmd"])

    def test_usage_baseline_fresh_token_semantics_math(self) -> None:
        self.assertEqual(usage_baseline._fresh_tokens(1000, 900, 1), 100)  # inclusive (OpenAI/Codex)
        self.assertEqual(usage_baseline._fresh_tokens(1000, 900, 2), 1000)  # exclusive (Antigravity/Gemini)
        self.assertEqual(usage_baseline._fresh_tokens(1000, 900, 0), 1000)  # exclusive (Anthropic)
        self.assertEqual(usage_baseline._fresh_tokens(500, 900, 1), 0)  # clamped non-negative

    def test_fix_list_under_3kb_preview_show_refusals_and_shared_rollback(self) -> None:
        import argparse

        fake_snap = {
            "steps": {
                "step1_shell": {"checks_passed": 0, "checks_total": 2, "blocker": True, "pwsh_install_type": "MSIX", "version": "7.7.1"},
                "step2_search": {"checks_passed": 0, "checks_total": 3, "rg_found": False, "fd_found": False, "ripgreprc_max_columns": False},
                "step3_encoding_git": {"checks_passed": 0, "checks_total": 4, "pythonutf8": False, "git_quotepath_false": False, "git_longpaths_true": False, "git_fscache_true": False},
                "step4_uv_rules": {"checks_passed": 0, "checks_total": 2, "uv_found": False, "uv_cache_dir_set": False, "target_repo_checked": False},
                "step5_wsl2": {"installed": True, "probed": False, "distros": 1, "checks_passed": 0, "checks_total": 4},
                "step6_harnesses": {
                    "detected": [
                        {"id": "dsh", "name": "DeepSeek Harness (DSH)", "status": "needs_fix", "ready": False},
                        {"id": "codex", "name": "OpenAI Codex", "status": "needs_fix", "ready": False},
                    ],
                    "checks_passed": 0,
                    "checks_total": 2,
                },
            }
        }
        fake_plan = {
            "drift_count": 2,
            "host_defect_count": 1,
            "layout_not_adopted_count": 1,
            "drifts": [
                {"domain": "workbuddy", "id": "skill_overrides", "scope": "user", "category": "host_defect", "detail": "x"},
                {"domain": "acl", "id": "tools_bin", "scope": "admin", "category": "layout_not_adopted", "detail": "y"},
            ],
        }
        all_items = hf.build_progressive_plan(fake_snap, fake_plan, tier="all", lang="en")
        by_id = {it["id"]: it for it in all_items}

        # Shared rollback builder: plan and undo share the exact same script for all 5 state-backed steps
        for sid in ("step2_search", "step3_encoding_git", "step4_uv_rules", "reconcile_user_drifts", "harness_dsh"):
            self.assertEqual(by_id[sid]["rollback"], hf.build_rollback_script(sid))

        def run_fix_capture(step_id: str = "", *, apply: bool = False, show: bool = False, lang: str = "zh") -> tuple[int, str, str]:
            out_buf, err_buf = io.StringIO(), io.StringIO()
            ns = argparse.Namespace(
                step_id=step_id,
                apply=apply,
                show=show,
                spec=reconcile.DEFAULT_SPEC,
                tier="all",
                lang=lang,
                as_json=False,
                target_repo=None,
                wsl_distro="",
                allow_wsl_wakeup=False,
            )
            with (
                mock.patch.object(hf, "_collect_state", return_value=({}, fake_snap, fake_plan, None)),
                mock.patch("sys.stdout", out_buf),
                mock.patch("sys.stderr", err_buf),
            ):
                rc = hf.cmd_fix(ns)
            return rc, out_buf.getvalue(), err_buf.getvalue()

        # 1. `fix` list (zh & en): <= 3 KB and zero script body even with ALL items pending
        for lang in ("zh", "en"):
            rc, out, _ = run_fix_capture(lang=lang)
            self.assertEqual(rc, hf.EXIT_OK)
            self.assertLessEqual(len(out.encode("utf-8")), 3072, f"fix list ({lang}) exceeded 3 KB: {len(out.encode('utf-8'))} B")
            for forbidden_body in ("$stFile", "ConvertFrom-Json", "SetEnvironmentVariable"):
                self.assertNotIn(forbidden_body, out)
            for sid in ("step1_shell", "step2_search", "step3_encoding_git", "step4_uv_rules", "reconcile_user_drifts"):
                self.assertIn(sid, out)

        # 2. `fix <id>` hides script unless `--show`
        rc_p, out_p, _ = run_fix_capture("step3_encoding_git", show=False)
        self.assertEqual(rc_p, hf.EXIT_OK)
        self.assertNotIn("SetEnvironmentVariable", out_p)
        rc_s, out_s, _ = run_fix_capture("step3_encoding_git", show=True)
        self.assertEqual(rc_s, hf.EXIT_OK)
        self.assertIn("SetEnvironmentVariable", out_s)

        # 3. `fix --apply` without <id>, unknown <id>, admin items, and manual items MUST return EXIT_REFUSED (3)
        rc_noid, _, _ = run_fix_capture("", apply=True)
        self.assertEqual(rc_noid, hf.EXIT_REFUSED)
        rc_unk, _, _ = run_fix_capture("no_such_step", apply=True)
        self.assertEqual(rc_unk, hf.EXIT_REFUSED)
        for refused_id in ("step1_shell", "admin_sandbox_acl_hardening", "step5_wsl2", "harness_codex"):
            rc_r, _, err_r = run_fix_capture(refused_id, apply=True)
            self.assertEqual(rc_r, hf.EXIT_REFUSED, f"Expected EXIT_REFUSED for {refused_id}")
            self.assertTrue(err_r, f"Expected refusal explanation on stderr for {refused_id}")

    def test_readme_llms_size_budgets_and_extracted_guide_integrity(self) -> None:
        self.assertLessEqual(len((REPO_ROOT / "README.md").read_bytes()), 6144)
        self.assertLessEqual(len((REPO_ROOT / "README.en.md").read_bytes()), 6144)
        self.assertLessEqual(len((REPO_ROOT / "llms.txt").read_bytes()), 3584)
        llms_txt = (REPO_ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("--apply", llms_txt)
        self.assertIn("check", llms_txt)
        self.assertIn("undo", llms_txt)
        for guide, svg_ref in (
            (REPO_ROOT / "docs" / "OPTIMIZATION_GUIDE.md", "../assets/charts/zh/step5_wsl2.svg"),
            (REPO_ROOT / "docs" / "OPTIMIZATION_GUIDE.en.md", "../assets/charts/en/step5_wsl2.svg"),
        ):
            txt = guide.read_text(encoding="utf-8")
            for must_have in ("758.9 KB", "10,000", "RTK-ML", "+6.8%", "+48.4%", "-2.7%", svg_ref):
                self.assertIn(must_have, txt, f"Missing preserved data/caveat '{must_have}' in {guide.name}")


if __name__ == "__main__":
    unittest.main()
