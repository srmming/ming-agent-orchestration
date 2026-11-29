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
REMINDER_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQDtAFAAEKAJHxQE4xAAAAAElFTkSuQmCC"
)
MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isommp42"
MOV = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  "
WEBM = b"\x1a\x45\xdf\xa3\x87\x42\x82\x84webm"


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

    def write_preflight(self, *, macos=1, ios=3, web=3):
        data = {
            "platforms": {
                platform: {"level": level, "missing": []}
                for platform, level in (("macos", macos), ("ios", ios), ("web", web))
            },
            "checked_at": "2026-11-29T10:00:00Z",
        }
        (self.report_dir / "preflight.json").write_text(json.dumps(data), encoding="utf-8")

    def interaction(self):
        (self.report_dir / "garden.png").write_bytes(PNG)
        return {
            "platform": "macos",
            "access_level": 1,
            "demo_data_proof": "The title bar says Demo Garden.",
            "coverage": [{"screen": "Garden", "interact": True, "evidence": ["garden.png"]}],
        }

    def assert_incomplete(self, *reasons):
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        first_line = result.stdout.partition("\n")[0]
        self.assertTrue(first_line.startswith("VERDICT: INCOMPLETE - "), first_line)
        for reason in reasons:
            self.assertIn(reason, first_line)
        return (self.report_dir / "report.html").read_text(encoding="utf-8")

    def assert_report(self, verdict, platforms=None):
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = self.report_dir / "report.html"
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], verdict)
        self.assertEqual(lines[2], str(report))
        if platforms is not None:
            self.assertEqual(lines[1], f"PLATFORMS:{' ' + platforms if platforms else ''}")
        self.assertTrue(all(line.startswith("RENDER WARNINGS: ") for line in lines[3:]), lines)
        return report.read_text(encoding="utf-8")

    def test_fixture_verdicts(self):
        cases = {
            "pass": ("PASS - all 2 screens clicked", "macos=PASS"),
            "serious": ("SERIOUS - 2 serious", "macos=SERIOUS"),
            "incomplete": ("INCOMPLETE - access level 3 / 4 screens not clicked", "macos=INCOMPLETE"),
            "launch-crash": ("SERIOUS - 1 serious", "macos=SERIOUS"),
            "reused-evidence": (
                "INCOMPLETE - 2 screens not clicked (2 with reused interaction evidence)", "macos=INCOMPLETE",
            ),
            "mixed-platforms": (
                "INCOMPLETE - ios: access level 3 / capped ios access level 2 to 3", "web=PASS ios=INCOMPLETE",
            ),
        }
        self.write_preflight(macos=2, web=2)
        (self.report_dir / "fern.png").write_bytes(PNG)
        (self.report_dir / "fern-copy.png").write_bytes(PNG)
        (self.report_dir / "reminder.png").write_bytes(REMINDER_PNG)
        for case, (verdict, platforms) in cases.items():
            with self.subTest(case=case):
                shutil.copyfile(
                    SCRIPTS / "fixtures" / case / "findings.json",
                    self.report_dir / "findings.json",
                )
                page = self.assert_report(f"VERDICT: {verdict}", platforms)
                if case == "pass":
                    self.assertIn("clicked 2 of 2 screens, access level 2", page)
                    self.assertIn("用户看法 / User view", page)
                    self.assertLess(page.index("Upcoming watering reminders"),
                                    page.index("Plant care dashboard"))
                    self.assertIn("Watering frequency", page)
                    self.assertIn("data:image/png;base64,", page)
                    self.assertIn("Large text on the reminder list", page)
                if case == "serious":
                    self.assertIn("outside report folder, not embedded", page)
                    self.assertNotIn("https://example.com/demo-fern.mp4", page)
                    self.assertNotIn("Add a plant search", page.split("</section>", 1)[0])
                    self.assertIn("Add a plant search", page)

    def test_incomplete_when_coverage_is_empty_or_a_screen_was_not_clicked(self):
        self.write_preflight()
        data = self.interaction()
        self.write_findings(dict(data, coverage=[]))
        self.assert_report("VERDICT: INCOMPLETE - no coverage recorded")
        self.write_findings(dict(data, coverage=[{"screen": "Garden"}]))
        self.assert_report("VERDICT: INCOMPLETE - 1 screen not clicked")
        self.write_findings(dict(data, access_level=3))
        self.assert_report("VERDICT: INCOMPLETE - access level 3")

    def test_preflight_is_required(self):
        self.write_findings(self.interaction())
        self.assert_incomplete("preflight.json missing")

    def test_preflight_must_be_readable_and_contain_the_selected_platform(self):
        self.write_findings(self.interaction())
        preflight = self.report_dir / "preflight.json"
        for value, reason in (
            ("{ invalid json", "preflight.json unreadable"),
            ('{"platforms":{"ios":{"level":2}}}', "macos level missing or invalid"),
            ('{"platforms":{"macos":{"level":true}}}', "macos level missing or invalid"),
        ):
            with self.subTest(value=value):
                preflight.write_text(value, encoding="utf-8")
                self.assert_incomplete(reason)

    def test_preflight_outside_the_report_cannot_authorize_a_pass(self):
        self.write_findings(self.interaction())
        self.write_preflight()
        preflight = self.report_dir / "preflight.json"
        with tempfile.TemporaryDirectory() as outside:
            external = Path(outside) / preflight.name
            shutil.copyfile(preflight, external)
            preflight.unlink()
            preflight.symlink_to(external)
            self.assert_incomplete("preflight.json outside report folder")

    def test_platform_is_explicit_and_supported(self):
        self.write_preflight()
        data = self.interaction()
        del data["platform"]
        data["platforms"] = ["macos"]
        self.write_findings(data)
        self.assert_incomplete("platform missing or invalid")
        for platform in (None, "android", [], ["android"]):
            with self.subTest(platform=platform):
                self.write_findings(dict(data, platform=platform))
                self.assert_incomplete("platform missing or invalid")

    def test_access_level_is_an_explicit_integer(self):
        self.write_preflight()
        data = self.interaction()
        del data["access_level"]
        self.write_findings(data)
        self.assert_incomplete("access_level missing or invalid")
        for level in (None, True, "1", 1.0, 0, 4):
            with self.subTest(level=level):
                self.write_findings(dict(data, access_level=level))
                self.assert_incomplete("access_level missing or invalid")

    def test_preflight_for_another_platform_cannot_authorize_a_pass(self):
        self.write_preflight(macos=3, ios=2, web=2)
        self.write_findings(self.interaction())
        self.assert_incomplete("capped macos access level 1 to 3", "access level 3")

    def test_stronger_claim_is_capped_and_weaker_claim_is_retained(self):
        self.write_preflight(macos=2)
        data = self.interaction()
        self.write_findings(data)
        page = self.assert_report("VERDICT: PASS - all 1 screen clicked / capped macos access level 1 to 2")
        self.assertIn("clicked 1 of 1 screens, access level 2", page)
        self.write_preflight(macos=1)
        self.write_findings(dict(data, access_level=2))
        page = self.assert_report("VERDICT: PASS - all 1 screen clicked")
        self.assertIn("clicked 1 of 1 screens, access level 2", page)
        self.write_findings(dict(data, access_level=3))
        self.assert_incomplete("access level 3")

    def test_all_evidence_for_each_interaction_must_be_local_media(self):
        self.write_preflight()
        data = self.interaction()
        (self.report_dir / "reminder.png").write_bytes(REMINDER_PNG)
        (self.report_dir / "notes.txt").write_text("not media", encoding="utf-8")
        for evidence in (None, [], "garden.png", [None], ["missing.png"],
                         ["https://example.com/garden.mp4"], ["notes.txt"], ["reminder.png", "missing.png"]):
            with self.subTest(evidence=evidence):
                row = {"screen": "Reminders", "interact": True, "evidence": evidence}
                self.write_findings(dict(data, coverage=[*data["coverage"], row]))
                page = self.assert_incomplete("1 screen not clicked", "invalid interaction evidence")
                self.assertIn("clicked 1 of 2 screens", page)
                self.assertIn('Reminders</th><td><span class="no"', page)
        del data["coverage"][0]["evidence"]
        self.write_findings(data)
        self.assert_incomplete("1 screen not clicked", "invalid interaction evidence")

    def test_valid_image_and_video_evidence_are_rendered(self):
        self.write_preflight(web=2)
        data = self.interaction()
        clip = self.report_dir / "clip #1.mp4"
        clip.write_bytes(MP4)
        data["coverage"][0]["evidence"].append(str(clip))
        self.write_findings(dict(data, platform="web", access_level=2))
        page = self.assert_report("VERDICT: PASS - all 1 screen clicked")
        self.assertIn("data:image/png;base64,", page)
        self.assertIn('href="clip%20%231.mp4"', page)

    def test_unproven_demo_data_blocks_a_pass_and_preserves_the_blocker(self):
        self.write_preflight()
        data = self.interaction()
        blocker = "Could not verify the demo ledger name."
        del data["demo_data_proof"]
        self.write_findings(data)
        self.assert_incomplete("demo_data_proof missing")
        for proof in ("", "  ", None):
            with self.subTest(proof=proof):
                self.write_findings(dict(data, demo_data_proof=proof, not_tested=[blocker]))
                self.assertIn(blocker, self.assert_incomplete("demo_data_proof missing"))

    def test_launch_crash_is_serious_even_without_proof_preflight_or_coverage(self):
        for status in ("new", "still"):
            with self.subTest(status=status):
                self.write_findings({
                    "platform": "macos", "demo_data_proof": "",
                    "findings": [{"platform": "macos", "severity": "serious", "status": status,
                                  "title": "Launch crashes before the demo opens"}],
                })
                page = self.assert_report("VERDICT: SERIOUS - 1 serious", "macos=SERIOUS")
                self.assertIn("Launch crashes before the demo opens", page)

    def test_evidence_checks_signature_and_rejects_empty_files(self):
        self.write_preflight()
        data = self.interaction()
        for name, content in (
            ("empty.png", b""), ("renamed.png", b"PNG"),
            ("fake.jpg", b"plain text"), ("wrong.jpeg", PNG),
            ("renamed.mp4", b"plain text"), ("fake.mov", b"fakeftypheader"),
            ("clip.webm", WEBM),
        ):
            with self.subTest(name=name):
                (self.report_dir / name).write_bytes(content)
                data["coverage"][0]["evidence"] = [name]
                self.write_findings(data)
                self.assert_incomplete("1 screen not clicked", "invalid interaction evidence")
        for name, content in (("photo.jpg", b"\xff\xd8\xff\xe0test"),
                              ("clip.mov", MOV), ("clip.MP4", MP4)):
            with self.subTest(name=name):
                (self.report_dir / name).write_bytes(content)
                data["coverage"][0]["evidence"] = [name]
                self.write_findings(data)
                self.assert_report("VERDICT: PASS - all 1 screen clicked", "macos=PASS")

    def test_copied_evidence_invalidates_both_screens_in_either_order(self):
        self.write_preflight()
        data = self.interaction()
        (self.report_dir / "copy.png").write_bytes(PNG)
        (self.report_dir / "unique.mov").write_bytes(MOV)
        coverage = [*data["coverage"], {
            "screen": "Reminders", "interact": True, "evidence": ["unique.mov", "copy.png"],
        }]
        for rows in (coverage, list(reversed(coverage))):
            with self.subTest(rows=rows):
                self.write_findings(dict(data, coverage=rows))
                page = self.assert_incomplete("2 screens not clicked", "reused interaction evidence")
                self.assertIn("clicked 0 of 2 screens", page)
        self.write_findings(dict(data, coverage=[coverage[0], dict(coverage[1], screen="Garden")]))
        self.assert_report("VERDICT: PASS - all 1 screen clicked", "macos=PASS")

    def test_duplicate_screen_rows_merge_before_counting_or_checking_reuse(self):
        self.write_preflight()
        data = self.interaction()
        row = dict(data["coverage"][0], screen="Straße")
        duplicate = dict(row, screen="  STRASSE  ", states=True, note="Checked empty state")
        for other in (duplicate, dict(duplicate, evidence=["missing.png"]), dict(duplicate, interact=False)):
            with self.subTest(other=other):
                self.write_findings(dict(data, coverage=[other, row]))
                page = self.assert_report("VERDICT: PASS - all 1 screen clicked", "macos=PASS")
                self.assertIn("clicked 1 of 1 screens", page)
                self.assertIn("Checked empty state", page)
                self.assertEqual(page.count("<th scope='row'>"), 1)
        self.write_findings(dict(data, coverage=[dict(row, interact=False),
                                                dict(duplicate, evidence=["missing.png"])]))
        self.assert_incomplete("1 screen not clicked")

    def test_finding_videos_require_supported_extension_and_signature(self):
        self.write_preflight()
        data = self.interaction()
        videos = {
            "play.mp4": MP4, "play.mov": MOV, "play.webm": WEBM,
            "invalid.mp4": b"", "invalid.mov": PNG, "invalid.webm": MP4,
            "invalid-ebml.webm": b"\x1a\x45\xdf\xa3\x87\x42\x82\x84matr",
            "wrong-extension.mkv": WEBM, "wrong-extension.txt": MP4,
        }
        for name, content in videos.items():
            (self.report_dir / name).write_bytes(content)
        self.write_findings(dict(data, findings=[{"video": name} for name in videos]))
        page = self.assert_report("VERDICT: PASS - all 1 screen clicked")
        for name in videos:
            with self.subTest(name=name):
                self.assertEqual(f'href="{name}"' in page, name.startswith("play."))

    def test_each_platform_uses_its_own_preflight_and_overall_is_worst(self):
        self.write_preflight(web=2, ios=3)
        data = self.interaction()
        (self.report_dir / "ios.mov").write_bytes(MOV)
        data.update(platform=["web", "ios"], access_level=2, coverage=[
            dict(data["coverage"][0], platform="web"),
            {"platform": "ios", "screen": "Garden", "interact": True, "evidence": ["ios.mov"]},
        ])
        self.write_findings(data)
        page = self.assert_report(
            "VERDICT: INCOMPLETE - ios: access level 3 / capped ios access level 2 to 3",
            "web=PASS ios=INCOMPLETE",
        )
        for text in ("web", "ios", "capped ios access level 2 to 3"):
            self.assertIn(text, page)
        data["findings"] = [{"platform": "ios", "severity": "serious", "status": "still"}]
        self.write_findings(data)
        self.assert_report(
            "VERDICT: SERIOUS - ios: 1 serious / capped ios access level 2 to 3",
            "web=PASS ios=SERIOUS",
        )

    def test_list_format_requires_platform_tags_and_checks_requested_coverage(self):
        self.write_preflight(web=2, ios=2)
        data = self.interaction()
        self.write_findings(dict(data, platform=["web", "ios"], access_level=2))
        result = self.run_report()
        self.assert_incomplete("coverage rows without a declared platform")
        self.assertEqual(result.stdout.splitlines()[1], "PLATFORMS: web=INCOMPLETE ios=INCOMPLETE")
        self.write_findings(dict(data, platform=["web"], access_level=2,
                                 coverage=[dict(data["coverage"][0], platform="web")],
                                 findings=[{"severity": "serious", "status": "new"}]))
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("VERDICT: SERIOUS - "), result.stdout)
        self.assertIn("without a declared platform", result.stdout.splitlines()[0])

    def test_per_platform_proof_and_access_can_be_recorded_separately(self):
        self.write_preflight(web=2, ios=2)
        data = self.interaction()
        (self.report_dir / "ios.mov").write_bytes(MOV)
        self.write_findings(dict(data, platform=["web", "ios"],
            access_level={"web": 2, "ios": 3},
            demo_data_proof={"web": "The title shows Demo Garden."},
            coverage=[dict(data["coverage"][0], platform="web"),
                      {"platform": "ios", "screen": "Garden", "interact": False}],
        ))
        result = self.run_report()
        self.assert_incomplete("ios: access level 3", "demo_data_proof missing")
        self.assertEqual(result.stdout.splitlines()[1], "PLATFORMS: web=PASS ios=INCOMPLETE")

    def test_reused_evidence_across_platforms_also_blocks_both_platforms(self):
        self.write_preflight(web=2, ios=2)
        data = self.interaction()
        self.write_findings(dict(data, platform=["web", "ios"], access_level=2, coverage=[
            dict(data["coverage"][0], platform="web"),
            dict(data["coverage"][0], platform="ios"),
        ]))
        self.assert_incomplete("reused interaction evidence")
        self.assertEqual(self.run_report().stdout.splitlines()[1], "PLATFORMS: web=INCOMPLETE ios=INCOMPLETE")

    def test_every_media_field_rejects_paths_outside_the_report(self):
        self.write_preflight()
        data = self.interaction()
        with tempfile.TemporaryDirectory() as outside:
            screenshot = Path(outside) / "outside.png"
            screenshot.write_bytes(PNG)
            video = Path(outside) / "outside.mp4"
            video.write_bytes(b"outside video")
            (self.report_dir / "escape.png").symlink_to(screenshot)
            (self.report_dir / "escape.mp4").symlink_to(video)
            data["coverage"][0]["evidence"] = ["escape.png", "escape.mp4"]
            data["findings"] = [
                {"screenshot": str(screenshot), "video": str(video)},
                {"video": "https://example.com/outside.mp4"},
            ]
            data["screens"] = [{"screenshot": f"../{screenshot.parent.name}/{screenshot.name}"}]
            data["tasks"] = [{"screenshot": "escape.png"}]
            data["user_views"] = [{"screenshot": str(screenshot)}]
            self.write_findings(data)
            page = self.assert_incomplete("invalid interaction evidence")
            self.assertEqual(page.count("outside report folder, not embedded"), 8)
            self.assertNotIn("base64,", page)
            self.assertNotIn("<a href=", page)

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
        page = self.assert_report("VERDICT: SERIOUS - 1 serious", "")
        for content in ("Demo Garden", "demo build", "Demo platform", "List is empty",
                        "Open Garden", "A fern", "Empty list", "Garden overview", "Missing plant",
                        "data:image/png;base64,", 'class="box"', "left:10.00%;top:20.00%"):
            self.assertIn(content, page)

    def test_html_escapes_text_and_video_attributes(self):
        self.write_preflight()
        data = self.interaction()
        clip = 'clip & "fern".mp4'
        (self.report_dir / clip).write_bytes(MP4)
        payload = '<script>"demo"&</script>'
        escaped = "&lt;script&gt;&quot;demo&quot;&amp;&lt;/script&gt;"
        self.write_findings({
            **data,
            "app": payload, "access_note": payload, "demo_data_proof": payload,
            "coverage": [{"screen": payload, "note": payload}],
            "tasks": [{"task": payload, "result": "stuck", "note": payload}],
            "user_views": [{"screen": payload, "first_glance": payload, "actual": payload,
                            "confusing": [payload], "suggestion": payload}],
            "findings": [
                {"title": payload, "steps": [payload], "screenshot": "garden.png",
                 "boxes": [{"x": 0, "y": 0, "w": 1, "h": 1, "label": payload}],
                 "video": clip},
                {"title": "Unusable link", "video": "javascript:alert(1)"},
            ],
            "not_tested": [payload],
        })
        page = self.assert_report("VERDICT: INCOMPLETE - 1 screen not clicked")
        self.assertNotIn(payload, page)
        self.assertGreaterEqual(page.count(escaped), 15)
        self.assertIn('href="clip%20%26%20%22fern%22.mp4"', page)
        self.assertNotIn("javascript:", page)

    def test_missing_screenshot(self):
        self.write_findings({"findings": [{"screenshot": 'missing<&".png'}]})
        page = self.assert_incomplete("no coverage recorded")
        self.assertIn("Screenshot not found", page)
        self.assertIn("missing&lt;&amp;&quot;.png", page)
        self.assertNotIn("<img", page)

    def test_serious_report_survives_unreadable_screenshot_and_malformed_optional_rows(self):
        (self.report_dir / "broken.png").write_bytes(b"not a PNG")
        self.write_findings({
            "platform": "macos",
            "findings": [{"severity": "serious", "status": "new", "title": "Crash on launch",
                          "screenshot": "broken.png"}],
            "user_views": [None, {"screen": "Launch", "first_glance": "A splash screen"}],
            "tasks": [False, {"task": "Open the app", "result": "failed"}],
            "screens": [{"name": "Launch"}, "malformed"],
        })
        page = self.assert_report("VERDICT: SERIOUS - 1 serious", "macos=SERIOUS")
        for text in ("Crash on launch", "Screenshot unreadable", "A splash screen",
                     "Open the app", "user_views[0]", "tasks[0]", "screens[1]"):
            self.assertIn(text, page)
        result = self.run_report()
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 4, lines)
        self.assertTrue(lines[3].startswith("RENDER WARNINGS: "), lines)
        for item in ("broken.png", "user_views[0]", "tasks[0]", "screens[1]"):
            self.assertIn(item, lines[3])

    def test_write_failure_still_prints_both_verdict_lines_and_warning(self):
        (self.report_dir / "report.html").mkdir()
        self.write_findings({"platform": "macos", "findings": [{"severity": "serious", "status": "still"}]})
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[:3], [
            "VERDICT: SERIOUS - 1 serious", "PLATFORMS: macos=SERIOUS",
            str(self.report_dir / "report.html"),
        ])
        self.assertTrue(lines[3].startswith("RENDER WARNINGS: "), lines)
        self.assertIn("Could not write report", lines[3])

    def test_serious_finding_is_recovered_from_malformed_list(self):
        self.write_findings({
            "platform": "web",
            "findings": [None, {"title": "Readable crash", "severity": "serious", "status": "new"}],
        })
        page = self.assert_report("VERDICT: SERIOUS - 1 serious", "web=SERIOUS")
        self.assertIn("Readable crash", page)
        self.assertIn("findings[0]", page)

    def test_serious_finding_is_recovered_when_the_list_wrapper_is_missing(self):
        self.write_findings({
            "platform": "web",
            "findings": {"title": "Readable crash", "severity": "serious", "status": "still"},
        })
        page = self.assert_report("VERDICT: SERIOUS - 1 serious", "web=SERIOUS")
        self.assertIn("Readable crash", page)
        self.assertIn("findings must be a list", page)

    def test_serious_finding_is_recovered_from_a_truncated_document(self):
        (self.report_dir / "findings.json").write_text(
            '{"platform":"macos","findings":[{"severity":"serious","status":"new","title":"Crash on launch"},'
            '{"severity":"minor","title":"truncated', encoding="utf-8",
        )
        page = self.assert_report("VERDICT: SERIOUS - 1 serious", "macos=SERIOUS")
        self.assertIn("Crash on launch", page)
        self.assertIn("findings.json is invalid JSON", page)

    def test_malformed_coverage_reports_incomplete(self):
        self.write_preflight()
        data = self.interaction()
        self.write_findings(dict(data, coverage=[None, *data["coverage"]]))
        page = self.assert_incomplete("malformed coverage")
        self.assertIn("coverage[0]", page)

    def test_multi_platform_cards_label_user_views_and_tasks(self):
        self.write_findings({
            "platform": ["web", "ios"],
            "tasks": [{"platform": "web", "task": "Open Dashboard"}],
            "user_views": [{"platform": "ios", "screen": "Home screen"}],
        })
        result = self.run_report()
        self.assertEqual(result.returncode, 0, result.stderr)
        page = (self.report_dir / "report.html").read_text()
        for title, platform in (("Open Dashboard", "web"), ("Home screen", "ios")):
            card = page.split(f"<b>{title}</b>", 1)[1].split("</article>", 1)[0]
            self.assertIn(f'<span class="chip">{platform}</span>', card)

    def test_bad_input_exits_two_without_a_verdict(self):
        for invalid in ("{ invalid json", "[]", '{"findings": [null]}'):
            with self.subTest(invalid=invalid):
                (self.report_dir / "findings.json").write_text(invalid, encoding="utf-8")
                result = self.run_report()
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("findings.json", result.stderr)
                self.assertFalse((self.report_dir / "report.html").exists())


if __name__ == "__main__":
    unittest.main()
