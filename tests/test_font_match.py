"""Offline assets, glyph screening and editppt font pairing."""
import json
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import font_match as fm


class FontKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fm.catalog()
        cls.hand = next(r for r in cls.rows if r["id"] == "lxgwwenkai")
        cls.latin = next(r for r in cls.rows if r["id"] == "kalam")

    def test_assets(self):
        for row in self.rows:
            fm.verify(row)
            text = "Ink 2026" if row["style"] == "latin" else "手绘笔记，数据对比 2026"
            self.assertFalse(fm.missing(row, text))
            self.assertGreater(fm.measure(row, text, 45), 0)

    def test_shortlist(self):
        report = fm.match(self.rows, [], "导览的四项 AI 能力", 48, 490, "hand")
        self.assertEqual(report["options"][0]["style"], "hand")
        self.assertTrue(report["rejected"])
        self.assertFalse(fm.match([self.hand], [], "标题", 48, 2)["options"])
        self.assertFalse(fm.match([self.hand], [], "标题", 48, installed_only=True)["options"])
        self.assertFalse(fm.match([self.hand], [], "标题\U0010FFFF", 48)["options"])
        self.assertEqual(fm.missing(self.latin, "标题 Title"), "标题")
        self.assertEqual(fm.measure(self.hand, "大\n大", 24), fm.measure(self.hand, "大", 24))

    def pair(self, row):
        return fm.match([row], [], "Hi", 40)["options"][0]["editppt"]

    def audit(self, **box):
        return fm.audit({"text_boxes": [box]}, self.rows, [])["errors"]

    def test_inheritance(self):
        box = self.pair(self.hand)
        mixed = [{"text": "中文"}, {**self.pair(self.latin), "text": "test"}]
        self.assertFalse(self.audit(**box, runs=mixed))
        self.assertFalse(self.audit(**box, paragraphs=["标题", {"runs": [{"text": "短句"}]}]))
        self.assertTrue(self.audit(**box, paragraphs=[{"runs": mixed}]))
        self.assertTrue(self.audit(**box, runs=[{"text": "A", "font": "Kalam"}]))
        self.assertTrue(self.audit(**self.pair(self.latin), text="缺字"))
        self.assertTrue(self.audit(font="Kalam", text="Hi"))
        self.assertTrue(self.audit(preview_font=box["preview_font"], text="标题"))
        self.assertTrue(self.audit(text="external only", font="Arial"))

    def test_icons_and_examples(self):
        root = fm.ROOT.parent / "icons" / "lucide"
        index = json.loads((root / "index.json").read_text(encoding="utf-8"))
        preview = (fm.ROOT.parent / "preview.html").read_text(encoding="utf-8")
        for row in self.rows:
            self.assertIn("fonts/" + row["file"], preview)
        self.assertEqual(fm.digest(root / "LICENSE"), index["license"]["sha256"])
        self.assertEqual({p.name for p in root.glob("*.svg")}, {r["file"] for r in index["icons"]})
        for entry in index["icons"]:
            path = root / entry["file"]
            self.assertIn("icons/lucide/" + path.name, preview)
            self.assertEqual(fm.digest(path), entry["sha256"])
            svg = ET.parse(path).getroot()
            self.assertEqual(svg.get("viewBox"), "0 0 24 24")
            for node in svg.iter():
                self.assertIn(node.tag.split("}")[-1], {"svg", "path", "rect", "polyline",
                                                        "line", "circle", "ellipse", "polygon"})
                self.assertFalse(any(k.startswith("on") or k.endswith("href") for k in node.attrib))
