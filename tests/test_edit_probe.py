"""Isolated edit probes. Enable PPT_GEN_RUN_INTEGRATION=1 to exercise Office."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pptx import Presentation
from pptx.util import Pt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import edit_probe as ep


class EditProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "v1.pptx"
        self.plan = self.root / "operations.json"
        self.dest = self.root / "evidence"
        self.book = Presentation()
        slide = self.book.slides.add_slide(self.book.slide_layouts[6])
        self.group = slide.shapes.add_group_shape()
        self.group.name = "Module"
        buf = io.BytesIO()
        Image.new("RGB", (24, 24), "navy").save(buf, "PNG")
        self.group.shapes.add_picture(buf, Pt(70), Pt(70), Pt(45), Pt(45))
        box = self.group.shapes.add_textbox(Pt(130), Pt(75), Pt(250), Pt(36))
        box.text = "Value: 123"
        self.label = box.text_frame.paragraphs[0].add_run()
        self.label.text = " kg"
        self.label.font.bold = True
        self.op = dict(page=1, group=self.group.name, old="123", new="456", dx_pt=-8, dy_pt=2)
        self.book.save(self.source)
        self.write_plan(self.op)

    def write_plan(self, *ops):
        self.plan.write_text(json.dumps(dict(schema_version=1, pages=ops)), encoding="utf-8")

    def run_probe(self):
        return ep.probe(self.source, self.plan, self.dest)

    def test_bad_requests(self):
        for bad in (dict(group="unknown"), dict(shape_id=99), dict(page=0), dict(page=True),
                    dict(old="absent"), dict(new="123"), dict(dx_pt=0, dy_pt=0),
                    dict(old="123 kg"), dict(dx_pt=float("nan")), dict(extra=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.write_plan({**self.op, **bad})
                self.run_probe()
        self.write_plan(self.op, self.op)
        with self.assertRaises(ValueError):
            self.run_probe()
        self.plan.write_text('{"schema_version":1,"pages":[],"pages":[]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            self.run_probe()
        self.assertFalse(self.dest.exists())

    def test_ambiguous_text_requires_shape_id(self):
        second = self.group.shapes.add_textbox(Pt(130), Pt(130), Pt(150), Pt(40))
        second.text = "123"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            ep.edit_text(self.group, self.op)
        ep.edit_text(self.group, dict(self.op, shape_id=second.shape_id))
        self.assertEqual(second.text, "456")
        self.assertEqual(self.group.shapes[1].text, "Value: 123 kg")
        second.text = "123123"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            ep.edit_text(self.group, dict(self.op, shape_id=second.shape_id))

    def test_existing_evidence_is_not_overwritten(self):
        self.dest.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_probe()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_reopen_detects_member_drift(self):
        save = type(self.book).save

        def alter(book, path):
            book.slides[0].shapes[0].shapes[0].left += Pt(2)
            save(book, path)

        with patch.object(type(self.book), "save", alter):
            with self.assertRaisesRegex(ValueError, "member mismatch"):
                self.run_probe()
        self.assertFalse((self.dest / "edit-probe.json").exists())

    def test_no_visible_change_rejected_at_either_step(self):
        frames = []
        for color in ("white", "navy"):
            path = self.root / (color + ".png")
            Image.new("RGB", (10, 10), color).save(path)
            frames.append([path])
        a, b = frames
        for stage, sequence in (("text", [a, a, b]), ("move", [a, b, b]), ("net", [a, b, a])):
            self.dest = self.root / stage
            with patch.object(ep, "render_pages", side_effect=sequence):
                with self.assertRaisesRegex(ValueError, "no visible " + stage):
                    self.run_probe()
            self.assertFalse((self.dest / "edit-probe.json").exists())

    @unittest.skipUnless(os.getenv("PPT_GEN_RUN_INTEGRATION") == "1", "requires LibreOffice and Poppler")
    def test_office_round_trip(self):
        original = ep.binding(self.source)
        report = json.loads(self.run_probe().read_text(encoding="utf-8"))
        self.assertEqual(original, ep.binding(self.source))
        self.assertEqual(original, report["input"])
        stage = report["pages"][0]
        for key in ("input", "plan", "text_only", "probe"):
            ep.check_binding(report[key])
        for key in ("original", "text", "move", "text_diff", "move_diff"):
            ep.check_binding(stage["renders"][key])
        group = Presentation(self.dest / "probe.pptx").slides[0].shapes[0]
        self.assertEqual((group.left, group.top), (Pt(62), Pt(72)))
        self.assertEqual(group.shapes[0].image.blob, self.group.shapes[0].image.blob)
        self.assertEqual(group.shapes[1].text, "Value: 456 kg")
        self.assertTrue(group.shapes[1].text_frame.paragraphs[0].runs[1].font.bold)
