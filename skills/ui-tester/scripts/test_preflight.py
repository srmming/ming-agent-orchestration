from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().with_name("preflight.sh")


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        self.output = self.root / "report with spaces.json"
        self.stub("uname", "echo Darwin")
        self.stub("xcode-select", 'echo "$PREFLIGHT_TEST_DEVELOPER_DIR"')
        self.stub("open", "exit 0")
        self.stub("swift", 'echo "accessibility=false"; echo "screen_recording=false"')
        self.stub("automationmodetool", 'echo "This device requires user authentication"')
        self.stub("chromium", "exit 0")

    def stub(self, command, body):
        path = self.bin / command
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def simctl(self, body):
        self.stub("xcrun", f"""
case "$*" in
    "--find xcodebuild") exit 0 ;;
    "simctl list devices booted --json"|"simctl list devices booted -j")
        {body}
        ;;
    *) exit 2 ;;
esac
""")

    def run_preflight(self, *args):
        return subprocess.run(
            ["/bin/bash", str(SCRIPT), *args],
            env=dict(os.environ, PATH=str(self.bin), PREFLIGHT_TEST_DEVELOPER_DIR=str(self.root)),
            capture_output=True, text=True, check=False, timeout=25,
        )

    def check_platforms(self, expected):
        result = self.run_preflight("--json", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        line = result.stdout.splitlines()[0]
        levels = " ".join(f"{platform}={level}" for platform, level in expected.items())
        self.assertTrue(line.startswith(f"ACCESS: {levels} - "), line)
        data = json.loads(self.output.read_text(encoding="utf-8"))
        datetime.fromisoformat(data["checked_at"].replace("Z", "+00:00"))
        self.assertEqual({name: value["level"] for name, value in data["platforms"].items()}, expected)
        for value in data["platforms"].values():
            self.assertIsInstance(value["missing"], list)
            self.assertTrue(all(isinstance(item, str) for item in value["missing"]))
        return result.stdout, data["platforms"]

    def test_booted_ios_is_scripted_access_for_ios_only(self):
        self.simctl("""/bin/cat <<'EOF'
{"devices": {
    "com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
        {"name": "iPhone", "state": "Booted", "isAvailable": true},
        {"name": "iPad", "state": "Shutdown", "isAvailable": true}
    ],
    "com.apple.CoreSimulator.SimRuntime.tvOS-26-0": [
        {"name": "Apple TV", "state": "Booted", "isAvailable": true}
    ],
    "com.apple.CoreSimulator.SimRuntime.watchOS-26-0": [
        {"name": "Apple Watch", "state": "Booted", "isAvailable": true}
    ]
}}
EOF""")
        output, platforms = self.check_platforms({"macos": 3, "ios": 2, "web": 2})
        self.assertIn("iOS Simulator: 1 booted", output)
        self.assertIn("Accessibility", platforms["macos"]["missing"])
        self.assertEqual(platforms["ios"]["missing"], [])

    def test_other_simulator_runtimes_do_not_enable_ios_access(self):
        self.simctl("""echo '{"devices":{"com.apple.CoreSimulator.SimRuntime.tvOS-26-0":[
            {"name":"Apple TV","state":"Booted","isAvailable":true}
        ]}}'""")
        output, _ = self.check_platforms({"macos": 3, "ios": 3, "web": 2})
        self.assertIn("no booted iOS devices", output)

    def test_simulator_probe_timeout_failure_and_zero_devices_are_distinct(self):
        for body, detail in (
            ("exit 124", "probe timed out"),
            ("exit 1", "probe failed"),
            ("echo invalid", "unreadable output"),
            ("""echo '{"devices":{}}'""", "no booted iOS devices"),
        ):
            with self.subTest(body=body):
                self.simctl(body)
                output, platforms = self.check_platforms({"macos": 3, "ios": 3, "web": 2})
                self.assertIn(detail, output)
                self.assertTrue(any(detail in item for item in platforms["ios"]["missing"]))

    def test_macos_access_depends_on_permissions_or_automation(self):
        self.simctl("""echo '{"devices":{}}'""")
        self.stub("automationmodetool", 'echo "Automation Mode is enabled."')
        self.check_platforms({"macos": 2, "ios": 3, "web": 2})
        self.stub("swift", 'echo "accessibility=true"; echo "screen_recording=true"')
        self.check_platforms({"macos": 1, "ios": 3, "web": 2})

    def test_non_macos_checks_for_a_browser_and_json_is_optional(self):
        self.stub("uname", "echo Linux")
        (self.bin / "chromium").unlink()
        self.check_platforms({"macos": 3, "ios": 3, "web": 3})
        self.output.unlink()
        self.stub("chromium", "exit 0")
        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("ACCESS: macos=3 ios=3 web=2 - "), result.stdout)
        self.assertFalse(self.output.exists())
