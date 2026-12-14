"""Local synthetic PPTX fixtures, never read a user's deck or install any fonts."""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from lxml import etree as ET
from pptx import Presentation
from pptx.util import Inches

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import portable_fonts as pf


class PortableFonts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src, self.out = self.root / "original.pptx", self.root / "output.pptx"
        self.rows = {r["family"]: r for r in pf.font_match.catalog()}
        self.latin = pf.font_match.ROOT / self.rows["Kalam"]["file"]
        self.east = pf.font_match.ROOT / self.rows["Long Cang"]["file"]

    def fixture(self, copy="手绘 AI", bold=False):
        doc = Presentation()
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
        shape.text = copy
        para = shape.text_frame.paragraphs[0]
        para.font.name = "Kalam"
        para.font.bold = bold
        props = para.runs[0]._r.get_or_add_rPr()
        ET.SubElement(props, pf.A + "ea", typeface="Long Cang")
        slide.notes_slide.notes_text_frame.text = "Speaker notes should stay intact"
        doc.save(self.src)

    def alter(self, file, part, transform):
        result = self.root / "tamper.pptx"
        with ZipFile(file) as src, ZipFile(result, "w") as dst:
            self.assertIn(part, src.namelist())
            for key in src.namelist():
                data = src.read(key)
                dst.writestr(key, transform(data) if key == part else data)
        return result

    def test_mixed_fonts_native_contents_and_payload(self):
        self.fixture()
        before = self.src.read_bytes()
        report = pf.embed(self.src, self.out)
        self.assertEqual(pf.verify(self.src, self.out), report)
        self.assertEqual(self.src.read_bytes(), before)
        self.assertEqual([r["family"] for r in report["embedded"]], ["Kalam", "Long Cang"])
        self.assertFalse(report["warnings"])
        slide = Presentation(self.out).slides[0]
        self.assertEqual(slide.shapes[0].text, "手绘 AI")
        self.assertEqual(slide.notes_slide.notes_text_frame.text, "Speaker notes should stay intact")
        with ZipFile(self.out) as z:
            root = ET.fromstring(z.read("ppt/presentation.xml"))
            self.assertEqual(root.get("embedTrueTypeFonts"), "1")
            self.assertEqual(root.get("saveSubsetFonts"), "0")
            for record in report["embedded"]:
                part = z.read(record["part"])
                size, payload, version, flags = struct.unpack_from("<4I", part)
                self.assertEqual((size, version, flags), (len(part), 0x20001, 0))
                self.assertEqual(part[34:36], b"LP")
                self.assertEqual(part[-payload:-payload+4], b"\x00\x01\x00\x00")
                self.assertEqual(hashlib.sha256(part[-payload:]).hexdigest(),
                                 self.rows[record["family"]]["sha256"])
        with self.assertRaises(FileExistsError):
            pf.embed(self.src, self.out)
        with self.assertRaises(FileExistsError):
            pf.embed(self.src, self.src)

    def test_notice_is_from_saved_bytes(self):
        self.fixture()
        before = pf.delivery_notice(self.src)
        self.assertEqual(before["level"], "warning")
        self.assertIn("Long Cang 未嵌入", before["message"])
        self.assertNotIn("放映版", before["message"])
        pf.embed(self.src, self.out)
        after = pf.delivery_notice(self.out, classroom=True)
        self.assertEqual(after["level"], "advisory")
        self.assertIn("已嵌入", after["message"])
        self.assertIn("02-课堂放映版.pptx", after["message"])

    def test_locations_and_fallback(self):
        doc = Presentation()
        for index in range(4):
            slide = doc.slides.add_slide(doc.slide_layouts[6])
            if index != 1:
                obj = slide.shapes.add_textbox(0, 0, Inches(3), Inches(1))
                obj.text = "Example"
                obj.text_frame.paragraphs[0].font.name = "Custom Sans"
        doc.save(self.src)
        notice = pf.delivery_notice(self.src)
        self.assertEqual(notice["items"][0]["pages"], [1, 3, 4])
        self.assertIn("第 1、3–4 页", notice["message"])

    def test_reuse_and_wrong_part_or_wrong_source(self):
        self.fixture("English", bold=True)
        result = pf.embed(self.src, self.out)
        self.assertEqual(len(result["embedded"]), 1)
        self.assertTrue(any("bold" in w for w in result["warnings"]))
        self.assertIn("未嵌入粗体", pf.delivery_notice(self.out)["message"])
        again = pf.embed(self.out, self.root / "again.pptx")
        self.assertTrue(again["embedded"][0]["reused"])
        for part, change in (
            (result["embedded"][0]["part"], lambda b: b[:-1] + bytes([b[-1] ^ 1])),
            (result["embedded"][0]["part"], lambda b: b"BAD!" + b[4:]),
            ("ppt/_rels/presentation.xml.rels", lambda b: b.replace(b"font1.fntdata", b"font9.fntdata")),
            ("[Content_Types].xml", lambda b: b.replace(b"x-fontdata", b"x-test")),
            ("ppt/slides/slide1.xml", lambda b: b.replace(b"English", b"Other")),
        ):
            with self.subTest(part=part), self.assertRaises(ValueError):
                pf.verify(self.src, self.alter(self.out, part, change))
        stale = self.alter(self.out, result["embedded"][0]["part"],
                           lambda b: b[:-1] + bytes([b[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "stale"):
            pf.embed(stale, self.root / "stale.pptx")

    def test_restricted_or_unsupported_extra(self):
        self.fixture("Text")
        raw = bytearray(self.latin.read_bytes())
        count = struct.unpack_from(">H", raw, 4)[0]
        offset = next(pos for tag, _, pos, _ in struct.iter_unpack(">4sIII", raw[12:12 + count*16])
                      if tag == b"OS/2")
        for bits in (2, 4, 0x200, 0x202, 0x108, 8):
            struct.pack_into(">H", raw, offset + 8, bits)
            if bits in (8, 0x108):
                self.assertEqual(pf._sfnt(raw)["fs_type"], bits)
            else:
                with self.assertRaisesRegex(ValueError, "fsType"):
                    pf._sfnt(raw)
        forbidden = self.root / "restricted.ttf"
        struct.pack_into(">H", raw, offset + 8, 4)
        forbidden.write_bytes(raw)
        with patch.object(pf.font_match, "catalog", return_value=[]):
            result = pf.embed(self.src, self.out, [forbidden, self.root / "bad.ttc"])
            self.assertFalse(result["embedded"])
            self.assertTrue(any("fsType" in w for w in result["warnings"]))
            self.assertTrue(any("bad.ttc" in w for w in result["warnings"]))
            accepted = pf.embed(self.src, self.root / "ok.pptx", [self.latin])
            self.assertEqual(accepted["embedded"][0]["family"], "Kalam")
            self.assertFalse(accepted["warnings"])

    def test_missing_glyph_does_not_disappear_into_success(self):
        self.fixture("Hi🦀")
        report = pf.embed(self.src, self.out)
        self.assertTrue(any("characters missing" in w for w in report["warnings"]))
        self.assertIn("字库缺字", pf.delivery_notice(self.out)["message"])
        self.assertEqual(Presentation(self.out).slides[0].shapes[0].text, "Hi🦀")

    def test_all_trusted_eot(self):
        for name, row in self.rows.items():
            data = (pf.font_match.ROOT / row["file"]).read_bytes()
            info = pf._sfnt(data)
            self.assertEqual(info["names"][0], name)
            self.assertEqual(pf._check_eot(pf._eot(data, info)), row["sha256"])
