import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks"
sys.path.insert(0, str(HOOKS))

from _plugin_common import _local_api_url
from config import is_cloud_mode, load_config
spec = importlib.util.spec_from_file_location(
    "cognee_session_start_hook", HOOKS / "session-start.py"
)
session_start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session_start)
_auto_capture_disabled = session_start._auto_capture_disabled
_idle_watcher_disabled = session_start._idle_watcher_disabled


class LocalApiRoutingTests(unittest.TestCase):
    def test_plugin_specific_cloud_switch_overrides_shared_local_switch(self):
        with patch.dict(
            os.environ,
            {
                "COGNEE_BACKEND": "local",
                "COGNEE_CLAUDE_BACKEND": "cloud",
            },
            clear=True,
        ):
            config = load_config()
        self.assertEqual(config["_forced_backend"], "cloud")
        self.assertTrue(is_cloud_mode(config))
    def test_local_api_url_precedes_shared_base_url(self):
        with patch.dict(
            os.environ,
            {
                "COGNEE_LOCAL_API_URL": "http://127.0.0.1:8002",
                "COGNEE_BASE_URL": "https://cloud.example",
            },
            clear=True,
        ):
            self.assertEqual(_local_api_url(), "http://127.0.0.1:8002")

    def test_session_start_health_checks_use_the_configured_local_api_url(self):
        with patch.dict(
            os.environ,
            {"COGNEE_LOCAL_API_URL": "http://127.0.0.1:8002", "USERPROFILE": str(Path.home()), "HOME": str(Path.home())},
            clear=True,
        ):
            local_spec = importlib.util.spec_from_file_location(
                "cognee_session_start_local_url_test", HOOKS / "session-start.py"
            )
            local_module = importlib.util.module_from_spec(local_spec)
            local_spec.loader.exec_module(local_module)
        self.assertEqual(local_module._LOCAL_SERVICE_URL, "http://127.0.0.1:8002")
        self.assertEqual(local_module._HEALTH_URL, "http://127.0.0.1:8002/health")
    def test_forced_local_backend_wins_over_base_url_and_api_key(self):
        with patch.dict(
            os.environ,
            {
                "COGNEE_BACKEND": "local",
                "COGNEE_BASE_URL": "https://cloud.example",
                "COGNEE_API_KEY": "not-a-real-key",
            },
            clear=True,
        ):
            config = load_config()
        self.assertEqual(config["_forced_backend"], "local")
        self.assertEqual(config["base_url"], "")
        self.assertEqual(config["api_key"], "")
        self.assertFalse(is_cloud_mode(config))

    def test_forced_cloud_backend_remains_cloud_without_credentials(self):
        with patch.dict(os.environ, {"COGNEE_BACKEND": "cloud"}, clear=True):
            config = load_config()
        self.assertEqual(config["_forced_backend"], "cloud")
        self.assertTrue(is_cloud_mode(config))

    def test_capture_disabled_helper_recognizes_false_values(self):
        for value in ("0", "false", "no", "off"):
            with self.subTest(value=value), patch.dict(
                os.environ, {"COGNEE_AUTO_CAPTURE": value}, clear=True
            ):
                self.assertTrue(_auto_capture_disabled())

    def test_idle_watcher_is_disabled_when_capture_is_disabled(self):
        with patch.dict(os.environ, {"COGNEE_AUTO_CAPTURE": "0"}, clear=True):
            self.assertTrue(_idle_watcher_disabled())

    def test_idle_watcher_remains_enabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(_idle_watcher_disabled())
    def test_exit_watcher_is_not_started_when_capture_is_disabled(self):
        with patch.dict(os.environ, {"COGNEE_AUTO_CAPTURE": "0"}):
            with patch.object(session_start, "hook_log") as log:
                with patch.object(
                    session_start.subprocess,
                    "Popen",
                    side_effect=AssertionError("watcher must not be spawned"),
                ):
                    session_start._spawn_exit_watcher("test-session", "test_dataset")
        log.assert_called_once_with(
            "exit_watcher_skipped_capture_disabled",
            {"session_id": "test-session", "dataset": "test_dataset"},
        )


if __name__ == "__main__":
    unittest.main()
