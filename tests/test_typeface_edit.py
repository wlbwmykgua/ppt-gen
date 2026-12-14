"""Temporary OOXML fixtures only; no installed fonts, rendering or network required."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Pt

import semantic_edit as se


class TypefaceEdit(unittest.TestCase):
    def setUp(self):
        self.prs = Presentation()
        self.slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.title = self.box("测试标题")
        self.title.name = "主标题"

    def box(self, text):
        box = self.slide.shapes.add_textbox(Pt(20), Pt(35), Pt(180), Pt(60))
        box.text = text
        return box

    def reopen(self, adjustments):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, out = root / "base.pptx", root / "revised.pptx"
            self.prs.save(src)
            original = se.binding(src)
            plan = root / "plan.json"
            page = dict(page=1, title=self.title.text, adjustments=adjustments)
            plan.write_text(json.dumps(dict(schema_version=1, input=original, pages=[page])))
            se.run(plan, out, root / "report.json")
            self.assertEqual(se.binding(src), original)
            return Presentation(out).slides[0]

    def check_faces(self, props, family, latin):
        for tag, expected in (("a:ea", family), ("a:latin", latin)):
            self.assertEqual([n.get("typeface") for n in props.findall(qn(tag))], [expected])

    def test_nested_shape_only_preserves_other_properties(self):
        box = self.box("手写")
        para = box.text_frame.paragraphs[0]
        run = para.runs[0]
        run.font.size = Pt(21)
        run.font.bold = True
        run.font.color.rgb = RGBColor(1, 2, 3)
        run.font.name = "Old Font"
        run._r.rPr.append(se.element("a:ea", typeface="旧字", charset="134"))
        run._r.rPr.append(se.element("a:cs", typeface="Other"))
        para.add_run().text = " ABC"
        para.font.name = "Default"
        para._p.get_or_add_endParaRPr().set("i", "1")
        sibling = self.box("保持")
        group = self.slide.shapes.add_group_shape([box, sibling])
        outer = self.slide.shapes.add_group_shape([group])
        before = se.inventory(self.slide)
        result = self.reopen([dict(id=box.shape_id, font_family="手写样例", latin_font_family="Latin A")])
        self.assertEqual(se.inventory(result), before)
        edited, untouched = se.by_id(result)[outer.shape_id].shapes[0].shapes
        self.assertEqual(untouched._element.xml, sibling._element.xml)
        self.assertEqual(edited.text, "手写 ABC")
        self.assertEqual(edited._element.spPr.xml, box._element.spPr.xml)
        p = edited.text_frame.paragraphs[0]
        self.assertEqual(len(p.runs), 2)
        for props in (p._p.pPr.defRPr, p._p.endParaRPr, *(r._r.rPr for r in p.runs)):
            self.check_faces(props, "手写样例", "Latin A")
        first = p.runs[0]
        self.assertEqual((first.font.size, first.font.bold, first.font.color.rgb), (Pt(21), True, RGBColor(1, 2, 3)))
        self.assertEqual(first._r.rPr.find(qn("a:ea")).get("charset"), "134")
        self.assertEqual(first._r.rPr.find(qn("a:cs")).get("typeface"), "Other")
        self.assertIsNone(p.runs[1].font.size)
        first.text = "改字"
        self.assertEqual(edited.text, "改字 ABC")

    def test_native_table_multiline_and_latin_default(self):
        host = self.slide.shapes.add_table(2, 2, Pt(10), Pt(125), Pt(240), Pt(95))
        host.table.cell(0, 0).text = "甲\n乙"
        host.table.cell(1, 1).text = "42%"
        result = self.reopen([dict(id=host.shape_id, font_family="测试字体")])
        cells = list(se.by_id(result)[host.shape_id].table.iter_cells())
        self.assertEqual([c.text for c in cells], ["甲\n乙", "", "", "42%"])
        for cell in cells:
            for p in cell.text_frame.paragraphs:
                for r in p.runs:
                    self.check_faces(r._r.rPr, "测试字体", "测试字体")

    def test_preserve_link_and_field_when_inserting_faces(self):
        box = self.box("第")
        para = box.text_frame.paragraphs[0]
        run = para.runs[0]
        run.hyperlink.address = "https://example.invalid/"
        field = se.element("a:fld", id="{11111111-2222-3333-4444-555555555555}", type="slidenum")
        field.append(se.element("a:t"))
        field.t.text = "1"
        para._p.append(field)
        result = self.reopen([dict(id=box.shape_id, font_family="手写样例")])
        edited = se.by_id(result)[box.shape_id].text_frame.paragraphs[0]
        self.assertEqual(edited.text, "第1")
        self.assertEqual(edited.runs[0].hyperlink.address, run.hyperlink.address)
        self.assertEqual([node.tag for node in edited.runs[0]._r.rPr],
                         [qn("a:latin"), qn("a:ea"), qn("a:hlinkClick")])
        saved = edited._p.find(qn("a:fld"))
        self.assertEqual(saved.attrib, field.attrib)
        self.check_faces(saved.rPr, "手写样例", "手写样例")

    def test_invalid_or_ambiguous_assignment(self):
        sid = self.title.shape_id
        op = dict(id=sid, font_family="Font")
        for bad in (None, 5, [], "", " ", "Font\n", "+mj-ea", "file.png", "A,B"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                se.apply_adjustments(self.slide, [dict(op, font_family=bad)])
        for items in ([op, dict(op, font_family="Other")], [dict(id=sid, latin_font_family="Font")],
                      [dict(op, latin_font_family="")], [dict(op, font_image="file.png")],
                      [dict(op, id=True)], [dict(op, id=999)], [dict(op, id=str(sid))]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                se.apply_adjustments(self.slide, items)

    def test_picture_group_and_empty_text_rejected(self):
        png = io.BytesIO()
        Image.new("RGB", (2, 2)).save(png, "PNG")
        pic = self.slide.shapes.add_picture(png, 0, 0)
        empty = self.box("")
        group = self.slide.shapes.add_group_shape([pic, self.box("原生文字")])
        for obj in (pic, empty, group):
            with self.subTest(name=obj.name), self.assertRaises(ValueError):
                se.apply_adjustments(self.slide, [dict(id=obj.shape_id, font_family="Font")])
