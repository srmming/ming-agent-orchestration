import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parent
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNQL3cAAAGnAN+IC/EJAAAAAElFTkSuQmCC"
)


class ReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.report_dir = Path(temporary.name)

    def run_report(self):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "make_report.py"), str(self.report_dir)],
            capture_output=True, text=True, check=False,
        )

    def write_findings(self, data):
        (self.report_dir / "findings.json").write_text(json.dumps(data), encoding="utf-8")

    def assert_report(self, verdict):
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = self.report_dir / "report.html"
        lines = result.stdout.splitlines()
        self.assertTrue(lines[0].startswith("VERDICT:"))
        self.assertEqual(lines, [verdict, str(report)])
        return report.read_text(encoding="utf-8")

    def test_three_fixture_verdicts(self):
        cases = {
            "pass": "VERDICT: PASS - all 2 screens clicked",
            "serious": "VERDICT: SERIOUS - 2 serious",
            "incomplete": "VERDICT: INCOMPLETE - access level 3 / 4 screens not clicked",
        }
        (self.report_dir / "fern.png").write_bytes(PNG)
        for case, verdict in cases.items():
            with self.subTest(case=case):
                shutil.copyfile(
                    SCRIPTS / "fixtures" / case / "findings.json",
                    self.report_dir / "findings.json",
                )
                page = self.assert_report(verdict)
                if case == "pass":
                    self.assertIn("clicked 2 of 2 screens, access level 2", page)
                    self.assertIn("用户看法 / User view", page)
                    self.assertLess(page.index("Upcoming watering reminders"),
                                    page.index("Plant care dashboard"))
                    self.assertIn("Watering frequency", page)
                    self.assertIn("data:image/png;base64,", page)
                    self.assertIn("Large text on the reminder list", page)
                if case == "serious":
                    self.assertIn("https://example.com/demo-fern.mp4", page)
                    self.assertNotIn("Add a plant search", page.split("</section>", 1)[0])
                    self.assertIn("Add a plant search", page)

    def test_incomplete_when_coverage_is_empty_or_a_screen_was_not_clicked(self):
        self.write_findings({"access_level": 1})
        self.assert_report("VERDICT: INCOMPLETE - no coverage recorded")
        self.write_findings({"access_level": 1, "coverage": [{"screen": "Garden"}]})
        self.assert_report("VERDICT: INCOMPLETE - 1 screen not clicked")
        self.write_findings({"access_level": 3, "coverage": [{"interact": True}]})
        self.assert_report("VERDICT: INCOMPLETE - access level 3")

    def test_v1_compatibility(self):
        (self.report_dir / "garden.png").write_bytes(PNG)
        self.write_findings({
            "app": "Demo Garden",
            "build": "demo build",
            "platforms": ["Demo platform"],
            "screens": [{"name": "Garden overview", "ok": True}],
            "findings": [{
                "severity": "serious", "screen": "Garden overview", "title": "List is empty",
                "steps": ["Open Garden"], "expected": "A fern", "actual": "Empty list",
                "screenshot": "garden.png", "boxes": [{"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4,
                                                       "label": "Missing plant"}],
            }],
        })
        page = self.assert_report("VERDICT: SERIOUS - 1 serious")
        for content in ("Demo Garden", "demo build", "Demo platform", "List is empty",
                        "Open Garden", "A fern", "Empty list", "Garden overview", "Missing plant",
                        "data:image/png;base64,", 'class="box"', "left:10.00%;top:20.00%"):
            self.assertIn(content, page)

    def test_html_escapes_text_and_video_attributes(self):
        (self.report_dir / "garden.png").write_bytes(PNG)
        payload = '<script>"demo"&</script>'
        escaped = "&lt;script&gt;&quot;demo&quot;&amp;&lt;/script&gt;"
        self.write_findings({
            "app": payload, "access_note": payload, "demo_data_proof": payload,
            "coverage": [{"screen": payload, "note": payload}],
            "tasks": [{"task": payload, "result": "stuck", "note": payload}],
            "user_views": [{"screen": payload, "first_glance": payload, "actual": payload,
                            "confusing": [payload], "suggestion": payload}],
            "findings": [
                {"title": payload, "steps": [payload], "screenshot": "garden.png",
                 "boxes": [{"x": 0, "y": 0, "w": 1, "h": 1, "label": payload}],
                 "video": 'https://example.com/video?q="fern"&demo=1'},
                {"title": "Unusable link", "video": "javascript:alert(1)"},
            ],
            "not_tested": [payload],
        })
        page = self.assert_report("VERDICT: INCOMPLETE - 1 screen not clicked")
        self.assertNotIn(payload, page)
        self.assertGreaterEqual(page.count(escaped), 15)
        self.assertIn('href="https://example.com/video?q=&quot;fern&quot;&amp;demo=1"', page)
        self.assertNotIn("javascript:", page)

    def test_missing_screenshot(self):
        self.write_findings({"findings": [{"screenshot": 'missing<&".png'}]})
        page = self.assert_report("VERDICT: INCOMPLETE - no coverage recorded")
        self.assertIn("Screenshot not found", page)
        self.assertIn("missing&lt;&amp;&quot;.png", page)
        self.assertNotIn("<img", page)

    def test_bad_input_exits_two_without_a_verdict(self):
        for invalid in ("{ invalid json", "[]", '{"coverage": [null]}'):
            with self.subTest(invalid=invalid):
                (self.report_dir / "findings.json").write_text(invalid, encoding="utf-8")
                result = self.run_report()
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("findings.json", result.stderr)
                self.assertFalse((self.report_dir / "report.html").exists())


if __name__ == "__main__":
    unittest.main()
