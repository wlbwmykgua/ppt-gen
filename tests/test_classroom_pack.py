"""Regression checks for packing from a saved, previously edited source."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import subprocess
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

import classroom_pack as cp
from semantic_edit import set_typeface


def fixture(path, updated="16:30"):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(12.8), Inches(7.2)

    def line(slide, x, y, w, text, size, family, color):
        obj = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(1.1))
        p = obj.text_frame.paragraphs[0]
        p.text = text
        p.runs[0].font.size = Pt(size)
        p.runs[0].font.color.rgb = RGBColor.from_string(color)
        set_typeface(p, family, "Patrick Hand")
        return obj

    for i in range(2):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string("FCF7EE" if i == 0 else "F1F7F3")
        line(slide, .9, .65, 11, f"Field notes    /    0{i+1}", 21, "Long Cang", "466C56")
        line(slide, .9, 2, 11, ["今天，和你一起做笔记", "汇报时间改到几点？"][i],
             52, "Long Cang", "1E4233")
        line(slide, .9, 4, 11, ["课堂汇报  /  Group A", "答疑时间  /  " + updated][i],
             31, "Long Cang", "A24822")
        slide.notes_slide.notes_text_frame.text = "Private presenter note"
    deck.save(path)


class Classroom(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source, self.dest = self.root / "final.pptx", self.root / "v1"
        fixture(self.source)

    def test_portable_routes(self):
        from source_adapter import recommend_route
        item = {"exists": True, "kind": "pptx-editable"}
        for mode in ("classroom-pack", "embed-fonts"):
            self.assertEqual(recommend_route([item], mode)["entry_phase"], "qa-package")
            self.assertEqual(recommend_route([item, item], mode)["entry_phase"], "brief")
            self.assertEqual(recommend_route([], mode)["entry_phase"], "brief")

    def test_source_precedence(self):
        item = {"path": str(self.source), "sha256": cp.sha256(self.source), "status": "current"}
        state = {"deliverables": ["revised-pptx"], "deliverable_artifacts": {"revised-pptx": item}}
        cp.require_authority(state, self.source)
        state["inputs"] = {"classroom-source": dict(item, status="stale")}
        with self.assertRaises(ValueError):
            cp.require_authority(state, self.source)

    def accept_as_deliverable(self):
        from test_regressions import LocalCase, SCRIPTS, op, ps
        helper = LocalCase()
        helper.root = self.root
        sources = helper.write("sources.json", {"schema_version": 1,
            "source_policy": "faithful", "data_handling": "standard", "ocr_policy": "offline",
            "external_ocr_allowed": False, "ask_for_ocr_token": False, "primary_source_id": "s1",
            "sources": [{"id": "s1", **op.binding(self.source)}]})
        claims = helper.write("claims.json", {"schema_version": 1, "source_cutoff": "2026-12-14",
            "claims": [{"id": "c1", "statement": "16:30", "kind": "user-provided",
                        "verification": "user-authority", "source_ids": ["s1"], "source_locator": "slide 2",
                        "used_in_report": False, "used_on_slides": [2]}]})
        project = self.root / "project"
        run = helper.state_command
        run("init", project, "--source-policy", "faithful", "--start-at", "qa-package",
            "--stop-after", "qa-package", "--deliverable", "classroom-pack")
        for role, path in (("sources", sources), ("claims", claims), ("classroom-source", self.source)):
            run("add-input", project, f"{role}={path}", "--stage", "qa-package")
        run("set-stage", project, "qa-package", "--status", "running",
            "--deliverable", "classroom-pack=" + str(self.dest))
        run("verify", project)
        qa = self.root / "qa-report.json"
        state = project / ps.MANIFEST_NAME
        cmd = [sys.executable, "-B", str(SCRIPTS / "validate_delivery.py"),
               "--classroom-pack", str(self.dest), "--classroom-source", str(self.source),
               "--source-manifest", str(sources), "--claim-ledger", str(claims),
               "--project-state", str(state), "--json-out", str(qa)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("02-课堂放映版.pptx", json.loads(qa.read_text())["font_reminder"]["message"])
        run("set-stage", project, "qa-package", "--status", "completed",
            "--qa", json.loads(qa.read_text())["status"], "--artifact", "qa-report=" + str(qa))
        self.assertEqual(json.loads(state.read_text())["run_status"], "completed")

    def test_no_overwrite(self):
        self.dest.mkdir()
        with self.assertRaises(FileExistsError):
            cp.build(self.source, self.dest)

    def test_render_aliases_use_exact_names_and_never_touch_source(self):
        before = cp.sha256(self.source)
        with patch.object(cp.sys, "platform", "darwin"), patch.object(cp.shutil, "which", return_value="swift"), \
                patch.object(cp.subprocess, "run") as run:
            run.return_value.stdout = '{"Long Cang":"龙藏体"}'
            aliases = cp.local_aliases({"Patrick Hand":"PatrickHand-Regular"},
                                       ["Long Cang","Patrick Hand","Missing Font"])
            self.assertEqual(json.loads(run.call_args.kwargs["input"]),
                             {"Patrick Hand":"PatrickHand-Regular","Long Cang":"","Missing Font":""})
        self.dest.mkdir()
        rendered = cp.render_copy(self.source, self.dest, aliases)
        self.assertNotEqual(cp.sha256(rendered), before)
        self.assertEqual(cp.sha256(self.source), before)
        with patch.object(cp.shutil, "which", return_value=None):
            self.assertEqual(cp.local_aliases({}, ["Long Cang"]), {})

    def test_optional_system_alias_probe_without_swift_runtime(self):
        with patch.object(cp.sys, "platform", "darwin"), patch.object(cp.shutil, "which", return_value="swift"), \
                patch.object(cp.subprocess, "run", side_effect=OSError("Swift unavailable")), \
                patch.object(cp.sys, "stderr") as err:
            self.assertEqual(cp.local_aliases({}, ["Songti SC"]), {})
            err.write.assert_called()
            with self.assertRaises(OSError):
                cp.local_aliases({"Patrick Hand": "PatrickHand-Regular"})

    @unittest.skipUnless(os.environ.get("PPT_GEN_RUN_INTEGRATION") == "1", "needs Office & Poppler")
    def test_end_to_end(self):
        before = cp.sha256(self.source)
        report = cp.build(self.source, self.dest)
        self.assertEqual(before, cp.sha256(self.source))
        self.assertEqual(report, cp.verify(self.source, self.dest))
        self.assertEqual({r["family"] for r in report["fonts"]["embedded"]},
                         {"Patrick Hand", "Long Cang"})
        self.assertEqual(report["page_count"], 2)
        editable = Presentation(self.dest / cp.FILES["editable"])
        self.assertIn("16:30", editable.slides[1].shapes[2].text)
        self.assertIn("Private presenter note", editable.slides[0].notes_slide.notes_text_frame.text)
        show = Presentation(self.dest / cp.FILES["show"])
        with self.assertRaisesRegex(ValueError, "Image-only"):
            cp.inputs(self.dest / cp.FILES["show"], ())
        self.assertTrue(all(not slide.has_notes_slide and len(slide.shapes) == 1 for slide in show.slides))
        self.accept_as_deliverable()
        fixture(self.source, "17:10")
        # Even when the show and PDF agree with each other, one changed time makes both stale.
        with self.assertRaisesRegex(ValueError, "slide 2 "):
            cp.check_pages(self.source, self.dest / cp.FILES["editable"], self.dest / cp.FILES["show"], 2,
                           cp.local_aliases(cp.postscript(report["fonts"])))
        with self.assertRaisesRegex(ValueError, "Source changed"):
            cp.verify(self.source, self.dest)
