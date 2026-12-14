"""Static package safety checks plus optional real LibreOffice / Poppler round-trip."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Inches
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls

import static_show as ss


class StaticShow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source, self.show, self.pdf = root / "定稿.pptx", root / "放映.pptx", root / "备用.pdf"
        self.deck = Presentation()
        self.deck.slide_width, self.deck.slide_height = 12192000, 6858000
        for label in ("第一张 · Ppt Gen", "修改后的第二张 · 42%"):
            slide = self.deck.slides.add_slide(self.deck.slide_layouts[6])
            shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(10), Inches(1))
            shape.text = label
        self.slide = self.deck.slides[0]
        self.deck.save(self.source)

    def reject_early(self, reason):
        self.deck.save(self.source)
        with patch.object(ss, "_pdf_from_source") as renderer:
            with self.assertRaisesRegex(ValueError, reason):
                ss.export(self.source, self.show, self.pdf)
            renderer.assert_not_called()
        self.assertFalse(self.show.exists())
        self.assertFalse(self.pdf.exists())

    def test_existing_destinations_never_overwritten(self):
        self.deck.save(self.show)
        before = ss.rt.sha256(self.show)
        with self.assertRaises(FileExistsError):
            ss.export(self.source, self.show, self.pdf)
        self.assertEqual(before, ss.rt.sha256(self.show))
        self.assertFalse(self.pdf.exists())

    def test_hidden_and_wrong_ratio_blocked_before_render(self):
        self.slide._element.set("show", "0")
        self.reject_early("hidden slide 1")
        self.slide._element.set("show", "1")
        self.deck.slide_width = Inches(10)
        self.reject_early("exact 16:9")

    def test_linked_image_blocked_local_hyperlink_warned(self):
        self.slide.shapes[0].click_action.hyperlink.address = "https://example.invalid/"
        self.slide._element.append(parse_xml(f'<p:transition {nsdecls("p")}/>'))
        self.deck.save(self.source)
        self.assertEqual(len(ss.warnings(self.source)), 2)
        self.slide.part.relate_to("https://example.invalid/im.png", RT.IMAGE, is_external=True)
        self.reject_early("self-contained")

    def test_svg_fragment_is_local_but_remote_imports_are_not(self):
        ss._check_svg(b'<svg><use href="#arrow"/><path fill="url(#line)" /></svg>')
        for svg in [b'<svg><image href="https://example.invalid/"/></svg>',
                    b'<svg><style>rect{fill:url("http://example.invalid/x")}</style></svg>']:
            with self.assertRaisesRegex(ValueError, "external SVG"):
                ss._check_svg(svg)

    @unittest.skipUnless(os.getenv("PPT_GEN_RUN_INTEGRATION") == "1", "requires LibreOffice and Poppler")
    def test_matching_real_exports_and_tamper_checks(self):
        self.slide.notes_slide.notes_text_frame.text = "Private notes"
        self.deck.save(self.source)
        before = ss.rt.sha256(self.source)
        exported = ss.export(self.source, self.show, self.pdf)
        self.assertEqual(before, ss.rt.sha256(self.source))
        self.assertEqual(exported, ss.verify(self.show, self.pdf, 2))
        self.assertEqual(len({item["sha256"] for item in exported["pages"]}), 2)
        self.assertEqual([(r["width_px"], r["height_px"]) for r in exported["pages"]],
                         [(1920, 1080)] * 2)
        with self.assertRaisesRegex(ValueError, "PDF page count"):
            ss.verify(self.show, self.pdf, 1)
        altered = self.source.parent / "tamper.pptx"
        deck = Presentation(self.show)
        self.assertFalse(any(slide.has_notes_slide for slide in deck.slides))
        deck.slides[0].shapes[0].crop_left = 0.1
        deck.save(altered)
        with self.assertRaisesRegex(ValueError, "unaltered"):
            ss.verify(altered, self.pdf, 2)
        deck = Presentation(self.show)
        ids = deck.slides._sldIdLst
        ids.insert(0, ids[-1])
        deck.save(altered)
        with self.assertRaisesRegex(ValueError, "does not match"):
            ss.verify(altered, self.pdf, 2)
