#!/usr/bin/env python3
"""Cross-platform stdlib-only unit test suite for EarthSeek/harness-foundry.

Runs on both Linux and Windows GitHub Actions runners in <1s with zero external deps.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import reconcile  # noqa: E402
import sentinel  # noqa: E402


class TestAclPolicyParser(unittest.TestCase):
    """Ensure the R-01 Windows NTFS additive-ACL trap is always caught."""

    HARDENED_PROGRAM_FILES_ACL = """\
C:\\Tools\\bin\\rg.exe HOST\\CodexSandboxUsers:(I)(RX)
                     APPLICATION PACKAGE AUTHORITY\\ALL RESTRICTED APPLICATION PACKAGES:(I)(RX)
                     APPLICATION PACKAGE AUTHORITY\\ALL APPLICATION PACKAGES:(I)(RX)
                     BUILTIN\\Users:(I)(RX)
                     BUILTIN\\Administrators:(I)(F)
                     NT AUTHORITY\\SYSTEM:(I)(F)
"""

    POROUS_C_ROOT_INHERITED_ACL = """\
C:\\Tools\\bin\\rg.exe HOST\\CodexSandboxUsers:(I)(RX)
                     BUILTIN\\Users:(I)(RX)
                     BUILTIN\\Administrators:(I)(F)
                     NT AUTHORITY\\SYSTEM:(I)(F)
                     NT AUTHORITY\\Authenticated Users:(I)(M)
"""

    POROUS_PROGRAMDATA_DIR_ACL = """\
C:\\ProgramData\\ripgrep NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)
                        BUILTIN\\Administrators:(I)(OI)(CI)(F)
                        BUILTIN\\Users:(I)(OI)(CI)(RX)
                        BUILTIN\\Users:(I)(CI)(WD,AD,WEA,WA)
"""

    POROUS_ORPHAN_SID_ACL = """\
D:\\Python314 S-1-5-21-1088266909-1685686814-3836038707-1011:(I)(OI)(CI)(M)
             NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)
             BUILTIN\\Administrators:(I)(OI)(CI)(F)
             BUILTIN\\Users:(I)(OI)(CI)(RX)
"""

    def test_hardened_template_has_zero_non_admin_writes(self) -> None:
        self.assertEqual(reconcile.has_non_admin_write(self.HARDENED_PROGRAM_FILES_ACL), [])
        self.assertTrue(reconcile.has_rx_ace(self.HARDENED_PROGRAM_FILES_ACL, "BUILTIN\\Users"))
        self.assertTrue(reconcile.has_rx_ace(self.HARDENED_PROGRAM_FILES_ACL, "CodexSandboxUsers"))

    def test_catches_authenticated_users_modify(self) -> None:
        hits = reconcile.has_non_admin_write(self.POROUS_C_ROOT_INHERITED_ACL)
        self.assertEqual(len(hits), 1)
        self.assertIn("Authenticated Users", hits[0])

    def test_catches_programdata_users_write_data(self) -> None:
        hits = reconcile.has_non_admin_write(self.POROUS_PROGRAMDATA_DIR_ACL)
        self.assertEqual(len(hits), 1)
        self.assertIn("WD,AD,WEA,WA", hits[0])

    def test_catches_orphan_sid_modify(self) -> None:
        hits = reconcile.has_non_admin_write(self.POROUS_ORPHAN_SID_ACL)
        self.assertEqual(len(hits), 1)
        self.assertIn("S-1-5-21-", hits[0])


class TestPortabilityAndRedaction(unittest.TestCase):
    """Ensure desired-state spec stays portable with zero personal hardcoding."""

    def test_desired_state_spec_has_zero_hardcoded_drive_letters_or_users(self) -> None:
        raw = (REPO_ROOT / "spec" / "desired-state.json").read_text(encoding="utf-8")
        doc = json.loads(raw)
        self.assertEqual(doc["schema_version"], "2.0")
        # Must not hardcode secondary drives like D:\ or E:\ in the portable public spec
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


class TestSentinelCrossPlatformHelpers(unittest.TestCase):
    """Ensure UTF-16LE wsl.exe decoding & SSH ProxyCommand auto-discovery work cleanly."""

    def test_decode_wsl_output_utf16le_with_bom_and_cjk(self) -> None:
        sample = "wsl: 无法检测嵌套虚拟化支持，错误： ERROR_INVALID_DATA\r\nUbuntu-ZCode\r\n"
        raw = sample.encode("utf-16le")
        decoded = sentinel.decode_wsl_output(raw)
        self.assertIn("ERROR_INVALID_DATA", decoded)
        self.assertIn("Ubuntu-ZCode", decoded)

    def test_decode_wsl_output_utf8(self) -> None:
        raw = b"Ubuntu\nUbuntu-24.04\n"
        self.assertEqual(sentinel.decode_wsl_output(raw), "Ubuntu\nUbuntu-24.04\n")

    def test_detect_ssh_wsl_target_parses_proxycommand(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ssh_dir = Path(td) / ".ssh"
            ssh_dir.mkdir()
            (ssh_dir / "config").write_text(
                "Host wsl-dev\n"
                "  HostName 127.0.0.1\n"
                "  ProxyCommand C:\\Windows\\System32\\wsl.exe -d Ubuntu -u dev -- /usr/local/bin/wsl-ssh-proxy\n",
                encoding="utf-8",
            )
            with mock.patch.object(Path, "home", return_value=Path(td)):
                distro, user = sentinel.detect_ssh_wsl_target()
            self.assertEqual((distro, user), ("Ubuntu", "dev"))

    def test_resolve_wsl_target_zcode_auto(self) -> None:
        d, u = sentinel.resolve_wsl_target("auto", "auto", ["Ubuntu", "Ubuntu-ZCode"], kind="zcode")
        self.assertEqual(d, "Ubuntu-ZCode")
        self.assertEqual(u, "")


class TestRepoStructureInvariants(unittest.TestCase):
    """Verify key public assets parse cleanly and stay synchronized."""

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
        for folder in ("spec", "schemas", "scripts", "data", ".agents", "docs"):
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


if __name__ == "__main__":
    unittest.main()
