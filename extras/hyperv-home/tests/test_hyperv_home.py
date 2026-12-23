#!/usr/bin/env python3
"""Unit tests for standalone extras/hyperv-home/enable_hyperv_home.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

EXTRA_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EXTRA_DIR))

import enable_hyperv_home  # noqa: E402


class TestHyperVHomeExtra(unittest.TestCase):
    def test_pick_best_mum_prefers_exact_build_and_numeric_highest_version(self) -> None:
        cands = [
            "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~~10.0.26100.1742.mum",
            "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~~10.0.26100.9711.mum",
            "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~~10.0.26100.10002.mum",
        ]
        self.assertTrue(enable_hyperv_home._pick_best_mum(cands, "26100.9711").endswith("10.0.26100.9711.mum"))
        # Numeric comparison: 10002 > 9711 (lexicographic sort would wrongly pick 9711!)
        self.assertTrue(enable_hyperv_home._pick_best_mum(cands, "").endswith("10.0.26100.10002.mum"))

    def test_render_home_hyperv_bat_is_crlf_and_free_of_cmd_if_block_traps(self) -> None:
        pkg_info = {
            "main_pkg": "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~~10.0.26100.9711.mum",
            "lang_pkg": "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~zh-CN~10.0.26100.9711.mum",
            "wow_pkg": "Microsoft-Hyper-V-ClientEdition-WOW64-Package~31bf3856ad364e35~amd64~~10.0.26100.9549.mum",
            "wow_lang_pkg": "Microsoft-Hyper-V-ClientEdition-WOW64-Package~31bf3856ad364e35~amd64~zh-CN~10.0.26100.1.mum",
        }
        bat = enable_hyperv_home.render_home_hyperv_enabler_bat(pkg_info, build_label="26100.9711")
        self.assertIn("\r\n", bat)
        self.assertEqual(bat.replace("\r\n", "").count("\n"), 0, "Generated .bat MUST use strict CRLF line endings")
        # Must NEVER contain parenthesized `if (...)` blocks (prevents unescaped `)` and parse-time %ERRORLEVEL% bugs!)
        for ln in bat.splitlines():
            self.assertIsNone(re.match(r"^\s*if\b.*\(", ln, re.I), f"Parenthesized if-block forbidden in .bat: {ln}")
        self.assertIn("/NoRestart", bat)
        self.assertIn('if not "%RC%"=="0" if not "%RC%"=="3010" goto :fail', bat)
        self.assertIn("FeatureName:Microsoft-Hyper-V-All", bat)
        self.assertIn("FeatureName:VirtualMachinePlatform", bat)
        self.assertIn("extras/hyperv-home/enable_hyperv_home.py", bat)
        self.assertNotIn("shutdown /r", bat.lower())

    def test_recommend_vm_fixed_ram_scales_with_host_memory(self) -> None:
        r16 = enable_hyperv_home.recommend_vm_fixed_ram_mb(15.8)
        r32 = enable_hyperv_home.recommend_vm_fixed_ram_mb(32.0)
        self.assertEqual(r16["linux_desktop_mb"], 4096)
        self.assertEqual(r16["windows_test_mb"], 4096)
        self.assertEqual(r16["windows_test_max_mb"], 6144)
        self.assertEqual(r32["windows_test_mb"], 8192)

    def test_find_servicing_packages_and_cli_json_smoke(self) -> None:
        with tempfile.TemporaryDirectory(prefix="hf_hv_extra_") as td:
            sdir = Path(td)
            main_mum = "Microsoft-Hyper-V-ClientEdition-Package~31bf3856ad364e35~amd64~~10.0.26100.9711.mum"
            sub_mum = "Microsoft-Hyper-V-Common-Drivers-Package~31bf3856ad364e35~amd64~~10.0.26100.9711.mum"
            (sdir / main_mum).write_text(
                '<assembly><package contained="false"><assemblyIdentity name="Microsoft-Hyper-V-Common-Drivers-Package" '
                'version="10.0.26100.9711" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35"/></package></assembly>',
                encoding="utf-8",
            )
            (sdir / sub_mum).write_text("<assembly/>", encoding="utf-8")
            info = enable_hyperv_home.find_hyperv_servicing_packages(sdir, build_ubr="26100.9711")
            self.assertTrue(info["ready"])
            self.assertEqual(info["verified_sub_pkgs"], 1)
            self.assertEqual(info["missing_sub_pkgs"], [])

        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(EXTRA_DIR / "enable_hyperv_home.py"), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, f"CLI smoke failed:\nSTDOUT:{r.stdout}\nSTDERR:{r.stderr}")
        doc = json.loads(r.stdout)
        self.assertEqual(doc["schema"], "harness-foundry-hyperv-home/v1.0")
        self.assertEqual(len(doc["rollback_commands"]), 2)
        self.assertEqual(doc["emitted_enabler_bat"], "")


if __name__ == "__main__":
    unittest.main()
