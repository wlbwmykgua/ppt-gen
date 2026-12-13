"""Regression cases for routing, speaking budgets, and semantic OOXML."""
import sys, tempfile, unittest, json, io, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import brief_modes as bm
import speech_timing as timing
import source_adapter as sa
import validate_delivery as vd
from offline_prepare import binding
try:
    import semantic_edit as se
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.enum.shapes import MSO_SHAPE
    from PIL import Image
except ImportError:
    se=None


class Planning(unittest.TestCase):
    def test_notes_follow_primary_deck_and_ignore_image_placeholders(self):
        decks=[dict(path="/extra",role="deck",_input_index=0,_slides=[dict(page_number=1,notes="extra")]),
               dict(path="/main",role="primary",_input_index=1,_slides=[dict(page_number=1,notes="main")])]
        slides=sa.seed_slides(decks)
        self.assertEqual(slides[0]["source_path"],"/main")
        self.assertEqual(sa.seed_notes(decks[::-1],slides)[0]["script"],"main")
        decks[1]["_slides"][0]["notes"]="第 1 页展示用户提供的第 1 张图片。"
        self.assertEqual(sa.seed_notes(decks,slides)[0]["script"],"")

    def test_known_time_limit_cannot_be_ignored(self):
        entries=[dict(script="字"*2081,target_seconds=480)]
        self.assertTrue(self.budget(dict(duration_mode="strict"),entries)["errors"])
        self.assertFalse(self.budget(dict(duration_mode="approximate"),entries)["errors"])
    def test_scenario_and_missing_rubric(self):
        result=bm.plan(dict(brief="财务管理课程汇报",slides=[dict(id="a"),dict(id="b",rubric_ids=["模型"],data=[1])],
                            rubric=["模型","讨论"],seconds=480,demo_seconds=60,reserve_seconds=30,speakers=["甲","乙"]))
        self.assertEqual((result["scene"],result["spoken_budget_seconds"],result["uncovered"],result["sample"]),("course",390,["讨论"],"b"))
        self.assertEqual(result["suggested_speakers"],{"a":"甲","b":"乙"})

    def test_no_personal_content(self):
        with self.assertRaises(ValueError):
            bm.profile({"user_document":"test"})
        self.assertEqual(bm.plan({"options":{"density":"light"}},{"density":"rich"})["density"],"light")

    def test_modes(self):
        stages=["outline","style-options","template","image-deck"]
        for quality,counts,route in (("quick",(0,0),2),("standard",(2,0),3),("premium",(3,0),4)):
            out=bm.plan({"options":{"quality":quality}})
            self.assertEqual((out["previews"],out["layouts"]),counts)
            self.assertEqual(len(bm.filter_targets(stages,quality,[],[])),route)
        self.assertIn("template",bm.filter_targets(stages,"quick",["template-overview"],[]))
        self.assertEqual(bm.plan({"reconstruction":True})["previews"],0)

    def budget(self,settings,entries,prefs=None):
        out={"errors":[],"warnings":[],"metrics":{}}
        timing.validate_timing({"timing":settings},entries,out,480,preferences=prefs)
        return out

    def test_eight_minutes_is_not_ten(self):
        entries=[dict(page=n,script="讲"*325,target_seconds=60) for n in range(1,9)]
        for mode in ("strict","approximate"):
            output=self.budget({"duration_mode":mode},entries)
            self.assertTrue(output["errors"])
            self.assertEqual(output["metrics"]["speaker_timing"]["estimated_total_seconds"],600)

    def test_demo_reserve_handover(self):
        entries=[dict(script="说"*780,target_seconds=180,speaker="甲",transition="换人"),
                 dict(script="说"*780,target_seconds=240,demo_seconds=60,speaker="乙")]
        s=dict(duration_mode="strict",demo_seconds=60,reserve_seconds=30,speakers=["甲","乙"])
        out=self.budget(s,entries,s)
        self.assertFalse(out["errors"])
        self.assertEqual(out["metrics"]["speaker_timing"]["spoken_budget_seconds"],390)
        self.assertTrue(self.budget(s,entries,dict(duration_mode="approximate"))["errors"])
        entries[0].pop("transition")
        self.assertTrue(self.budget(s,entries)["errors"])


@unittest.skipIf(se is None,"needs python-pptx")
class Objects(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.p=Presentation()
        self.s=self.p.slides.add_slide(self.p.slide_layouts[6])

    def text(self,content,y,size):
        t=self.s.shapes.add_textbox(0, Inches(y),Inches(5), Inches(.42))
        t.text=content
        t.text_frame.paragraphs[0].runs[0].font.size=Pt(size)
        return t

    def test_coverage_inside_group(self):
        bg=self.s.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,self.p.slide_width,self.p.slide_height)
        png=io.BytesIO()
        Image.new("RGB",(32,18),"navy").save(png,"PNG")
        pic=self.s.shapes.add_picture(png,0,0,self.p.slide_width,self.p.slide_height)
        self.s.shapes.add_group_shape([pic])
        self.text("02",.1,18)
        self.assertEqual(sa.classify(self.s._element,self.p.slide_width,self.p.slide_height)[0],"image")
        self.text("正文",1,24)
        self.assertEqual(sa.classify(self.s._element,self.p.slide_width,self.p.slide_height)[0],"mixed")
        pic._element.getparent().getparent().remove(pic._element.getparent())
        self.assertEqual(sa.classify(self.s._element,self.p.slide_width,self.p.slide_height)[0],"native")

    def test_titles_runs_and_cell(self):
        self.text("06",.1,40)
        self.text("品牌",.15,16)
        title=self.text("AI",1,32)
        title.text_frame.paragraphs[0].add_run().text="工具选型"
        self.text("999 万",4,50)
        t=self.s.shapes.add_table(2,2,0,Inches(2),Inches(4),Inches(1))
        t.table.cell(1,1).text="准确率92%"
        buf=io.BytesIO()
        self.p.save(buf)
        with zipfile.ZipFile(buf) as z:
            self.assertEqual(sa.inspect_pptx(z)["_slides"][0]["title"],"AI工具选型")
            root=ET.fromstring(z.read("ppt/slides/slide1.xml"))
            obj,tid=vd.slide_text_objects(root)
            self.assertEqual(obj[f"table:{t.shape_id}/r2/c2"],"准确率92%")
            self.assertEqual(obj["title"],"AI工具选型")
            self.assertEqual(vd.slide_title(root,vd.ppt_paragraphs(root)),obj["title"])

    def json(self,name,data):
        p=self.root/name
        p.write_text(json.dumps(data))
        return p

    def test_known_data_build_reopen_and_edit(self):
        self.text("受控样例",.1,30)
        src=self.root/"src.pptx"
        self.p.save(src)
        data=dict(categories=["Q1","Q2"],series=[dict(name="销量",values=[13,21])],
                  rows=[["季度","销量"],["一","13"]],verification="verified",source_locator="synthetic fixture")
        authority=binding(self.json("values.json",data))
        chart=dict(authority=authority,box_emu=[0,Inches(2),Inches(4),Inches(2)],name="季度销量",type="column")
        table=dict(authority=authority,box_emu=[Inches(5),Inches(2),Inches(4),Inches(2)],name="对照表")
        plan=self.json("plan.json",dict(schema_version=1,input=binding(src),pages=[dict(page=1,title="受控样例",charts=[chart],tables=[table])]))
        out=self.root/"out.pptx"
        stats=se.run(plan,out,self.root/"result.json")["pages"][0]
        self.assertEqual((stats["native_charts"],stats["cells"]),(1,4))
        p=Presentation(out)
        graph=next(x.chart for x in p.slides[0].shapes if x.has_chart)
        mod=se.CategoryChartData()
        mod.categories=["Q1","Q2"]
        mod.add_series("销量",[13,42])
        graph.replace_data(mod)
        other=self.root/"other.pptx"
        p.save(other)
        q=Presentation(other)
        self.assertEqual(list(next(x.chart for x in q.slides[0].shapes if x.has_chart).series[0].values),[13,42])
        with zipfile.ZipFile(other) as z:
            name=next(n for n in z.namelist() if n.endswith(".xlsx"))
            with zipfile.ZipFile(io.BytesIO(z.read(name))) as workbook:
                self.assertIn(b"<v>42</v>",workbook.read("xl/worksheets/sheet1.xml"))
        with self.assertRaises(ValueError):
            se.run(plan,out,self.root/"duplicate.json")
        self.json("values.json",{"changed":True})
        with self.assertRaises(ValueError):
            se.run(plan,self.root/"other2.pptx",self.root/"stale.json")

    def test_do_not_invent_series(self):
        source=self.json("guess.json",dict(verification="estimated",source_locator="bar heights"))
        with self.assertRaises(ValueError):
            se.chart_from_data(self.s,dict(authority=binding(source)))

    def test_tied_modules(self):
        a=self.text("入口",1,18)
        b=self.text("出口",3,18)
        l=self.text("左",1.5,10)
        r=self.text("右",3.5,10)
        se.connect(self.s,dict(name="关系",start=a.shape_id,end=b.shape_id,start_site=2,end_site=0,curve=True))
        se.group(self.s,dict(name="模块一",ids=[a.shape_id,l.shape_id]))
        se.group(self.s,dict(name="模块二",ids=[b.shape_id,r.shape_id]))
        self.assertEqual(se.inventory(self.s)["connections"],[[a.shape_id,b.shape_id]])
