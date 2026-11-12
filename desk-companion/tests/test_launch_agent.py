from __future__ import annotations

import importlib.util
import plistlib
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("install_launch_agent", PROJECT / "scripts" / "install_launch_agent.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class LaunchAgentTests(unittest.TestCase):
    def test_configuration_uses_absolute_paths_and_production(self) -> None:
        home = Path("/Users/Test Owner")
        config = installer.agent_configuration(PROJECT, home)
        self.assertEqual(config["Label"], "com.vidur.server")
        self.assertEqual(config["EnvironmentVariables"]["VIDUR_ENV"], "prod")
        self.assertEqual(config["ProgramArguments"][-1], str(PROJECT / "scripts" / "run.sh"))
        self.assertEqual(config["StandardOutPath"], str(home / "Library" / "Logs" / "vidur.log"))
        self.assertTrue(config["RunAtLoad"] and config["KeepAlive"])
        encoded = plistlib.dumps(config)
        self.assertNotIn(b"__HOME_DIR__", encoded)
        self.assertNotIn(b"__PROJECT_DIR__", encoded)
        self.assertNotIn(b"ANTHROPIC_API_KEY", encoded)


if __name__ == "__main__":
    unittest.main()
