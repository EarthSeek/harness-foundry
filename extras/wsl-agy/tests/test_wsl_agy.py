#!/usr/bin/env python3
"""Unit tests for moved extras/wsl-agy/{sentinel,wsl_agy_prewarm}.py and scripts/sentinel.py forwarder."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

EXTRA_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXTRA_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))


def _load_extra_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import reconcile  # noqa: E402

sentinel = _load_extra_module("hf_extras_sentinel", EXTRA_DIR / "sentinel.py")
wsl_agy_prewarm = _load_extra_module("hf_extras_wsl_agy_prewarm", EXTRA_DIR / "wsl_agy_prewarm.py")


class TestSentinelAndPrewarmer(unittest.TestCase):
    """Regression tests for B1, M4, and scripts/sentinel.py compatibility forwarder."""

    def test_decode_wsl_output_utf16le_with_bom_and_cjk(self) -> None:
        sample = "wsl: 无法检测嵌套虚拟化支持，错误： ERROR_INVALID_DATA\r\nUbuntu-ZCode\r\n"
        raw = sample.encode("utf-16le")
        decoded = sentinel.decode_wsl_output(raw)
        self.assertIn("ERROR_INVALID_DATA", decoded)
        self.assertIn("Ubuntu-ZCode", decoded)

    def test_decode_wsl_output_utf8(self) -> None:
        raw = b"Ubuntu\nUbuntu-24.04\n"
        self.assertEqual(sentinel.decode_wsl_output(raw), "Ubuntu\nUbuntu-24.04\n")

    def test_detect_ssh_wsl_target_handles_tab_comments_and_host_priority(self) -> None:
        ssh_txt = (
            "# ProxyCommand C:\\Windows\\System32\\wsl.exe -d CommentedDistro -u ghost\n"
            "Host unrelated-box\n"
            "  ProxyCommand C:\\Windows\\System32\\wsl.exe -d OtherDistro -u bob\t# -d FakeDistro -u fake\n"
            "Host wsl-dev\n"
            "  HostName 127.0.0.1\n"
            "  ProxyCommand C:\\Windows\\System32\\wsl.exe -d Ubuntu -u dev -- /usr/local/bin/wsl-ssh-proxy\t# inline\n"
        )
        with (
            mock.patch.object(Path, "is_file", return_value=True),
            mock.patch.object(Path, "read_text", return_value=ssh_txt),
        ):
            self.assertEqual(sentinel.detect_ssh_wsl_target(), ("Ubuntu", "dev"))
            self.assertEqual(sentinel.detect_ssh_wsl_target(preferred_host="unrelated-box"), ("OtherDistro", "bob"))

    def test_list_running_wsl_distros_nonzero_returns_false_empty(self) -> None:
        fake = mock.MagicMock(returncode=4294967295, stdout="error line 1\nerror line 2\n".encode("utf-16le"))
        with mock.patch("subprocess.run", return_value=fake):
            ok, distros, err = sentinel.list_running_wsl_distros()
        self.assertFalse(ok)
        self.assertEqual(distros, [])
        self.assertIn("wsl_rc_", err)

    def test_sentinel_default_once_is_strictly_readonly_redacts_distros_and_never_wakes(self) -> None:
        with (
            mock.patch.object(sentinel, "STATE_FILE", Path(r"Z:\nonexistent\sentinel-state.json")),
            mock.patch.object(sentinel, "STATE_DIR", Path(r"Z:\nonexistent")),
            mock.patch.object(sentinel, "list_running_wsl_distros", return_value=(True, [], "")),
            mock.patch.object(sentinel, "detect_ssh_wsl_target", return_value=("MySecretUbuntu", "dev")),
            mock.patch.object(reconcile, "detect_local_agy_version", return_value="2.42.0"),
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "drifts": [], "checks": {}}),
            mock.patch("subprocess.run") as mock_sub,
        ):
            res = sentinel.run_once(reconcile.DEFAULT_SPEC)
            res_stopped = sentinel.run_once(
                reconcile.DEFAULT_SPEC,
                allow_prewarm=True,
                allow_first_run_prewarm=True,
            )
        self.assertEqual(res["mode"], "dry_run_readonly")
        self.assertFalse(res["state_written"])
        self.assertIn("antigravity_baseline_unrecorded:2.42.0", res["events"])
        self.assertIn("antigravity_prewarm_skipped_distro_stopped:<agy-wsl-distro>", res_stopped["events"])
        self.assertNotIn("MySecretUbuntu", json.dumps(res_stopped))
        mock_sub.assert_not_called()

    def test_sentinel_first_run_write_state_does_not_falsely_record_prewarmed_version(self) -> None:
        written_states: list[dict] = []

        def fake_write(self_p, text, encoding="utf-8"):
            if self_p.name == "sentinel-state.json":
                written_states.append(json.loads(text))
            return len(text)

        with (
            mock.patch.object(sentinel, "STATE_FILE", Path("/nonexistent/sentinel-state.json")),
            mock.patch.object(sentinel, "STATUS_FILE", Path("/nonexistent/last-sentinel.json")),
            mock.patch.object(sentinel, "STATE_DIR", Path("/nonexistent")),
            mock.patch.object(Path, "mkdir", return_value=None),
            mock.patch.object(Path, "write_text", fake_write),
            mock.patch.object(sentinel, "list_running_wsl_distros", return_value=(True, ["Ubuntu"], "")),
            mock.patch.object(sentinel, "detect_ssh_wsl_target", return_value=("Ubuntu", "dev")),
            mock.patch.object(reconcile, "detect_local_agy_version", return_value="2.42.0"),
            mock.patch.object(reconcile, "evaluate_plan", return_value={"drift_count": 0, "drifts": [], "checks": {}}),
        ):
            sentinel.run_once(reconcile.DEFAULT_SPEC, write_state=True)
        self.assertEqual(len(written_states), 1)
        self.assertEqual(written_states[0].get("last_observed_agy_version"), "2.42.0")
        self.assertNotIn("last_prewarmed_agy_version", written_states[0])

    def test_sentinel_install_task_dry_run_redacts_user_paths_and_points_to_extras(self) -> None:
        fake_user = "AliceSecret"
        fake_profile = f"C:\\Users\\{fake_user}"
        buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"USERPROFILE": fake_profile, "USERNAME": fake_user, "COMPUTERNAME": "BOX-77"}, clear=False),
            mock.patch.object(sys, "executable", f"{fake_profile}\\py\\python.exe"),
            mock.patch("sys.stdout", buf),
        ):
            rc = sentinel.install_task(False, Path(f"{fake_profile}\\backups"))
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertNotIn(fake_user, out)
        self.assertIn("%USERPROFILE%", out)
        self.assertIn("extras", out)

    def test_prewarm_server_checks_remote_sha_on_same_size_and_backs_up_before_pkill(self) -> None:
        class FakeHeaders(dict):
            def get_all(self, key):
                return []

        class FakeResp:
            headers = FakeHeaders({"Content-Length": "100"})
            def __enter__(self): return self
            def __exit__(self, *a): return False

        wsl_calls: list[tuple] = []

        def fake_run_wsl(distro, user, argv, **kwargs):
            wsl_calls.append((argv, kwargs))
            cmd_str = " ".join(argv)
            if "stat -c %s" in cmd_str:
                return 0, "100\n", ""
            if "sha256sum" in cmd_str:
                return 0, "deadbeef  language_server\n", ""
            return 0, "ok\n", ""

        class DummyTmp:
            def __enter__(self): return r"Z:\fake_tmp"
            def __exit__(self, *a): return False

        with (
            mock.patch("urllib.request.urlopen", return_value=FakeResp()),
            mock.patch.object(wsl_agy_prewarm, "_run_wsl", side_effect=fake_run_wsl),
            mock.patch("tempfile.TemporaryDirectory", return_value=DummyTmp()),
            mock.patch.object(wsl_agy_prewarm, "parallel_download", return_value="a" * 64),
            mock.patch.object(Path, "open", mock.mock_open(read_data=b"\x7fELF\x02\x01")),
        ):
            wsl_agy_prewarm.prewarm_server("Ubuntu", "dev", "2.42.0", "https://example.invalid/bin", 4, expected_sha256="a" * 64)

        self.assertTrue(any("sha256sum" in " ".join(c[0]) for c in wsl_calls))
        prep_scripts = [c[1]["input_bytes"].decode() for c in wsl_calls if c[1].get("input_bytes")]
        self.assertTrue(prep_scripts)
        prep = prep_scripts[0]
        self.assertIn("language_server.prev.", prep)
        self.assertLess(prep.index("language_server.prev."), prep.index("pkill"))

    def test_prewarm_server_never_skips_when_no_digest_available(self) -> None:
        class FakeHeaders(dict):
            def get_all(self, key):
                return []

        class FakeResp:
            headers = FakeHeaders({"Content-Length": "100"})
            def __enter__(self): return self
            def __exit__(self, *a): return False

        dl_called = False

        def fake_dl(*args, **kwargs):
            nonlocal dl_called
            dl_called = True
            return "b" * 64

        class DummyTmp:
            def __enter__(self): return r"Z:\fake_tmp"
            def __exit__(self, *a): return False

        with (
            mock.patch("urllib.request.urlopen", return_value=FakeResp()),
            mock.patch.object(wsl_agy_prewarm, "_run_wsl", return_value=(0, "100\n", "")),
            mock.patch("tempfile.TemporaryDirectory", return_value=DummyTmp()),
            mock.patch.object(wsl_agy_prewarm, "parallel_download", side_effect=fake_dl),
            mock.patch.object(Path, "open", mock.mock_open(read_data=b"\x7fELF\x02\x01")),
        ):
            wsl_agy_prewarm.prewarm_server("Ubuntu", "dev", "2.42.0", "https://example.invalid/bin", 4, expected_sha256="")

        self.assertTrue(dl_called, "Must NOT skip on file size alone when neither SHA-256 nor MD5 is available")

    def test_scripts_sentinel_forwarder_delegates_zero_write(self) -> None:
        r = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(REPO_ROOT / "scripts" / "sentinel.py"), "--once"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, f"Forwarder failed:\nSTDOUT:{r.stdout}\nSTDERR:{r.stderr}")
        doc = json.loads(r.stdout)
        self.assertEqual(doc["schema"], "harness-foundry-sentinel/v2.2")
        self.assertEqual(doc["mode"], "dry_run_readonly")
        self.assertFalse(doc["state_written"])


if __name__ == "__main__":
    unittest.main()
