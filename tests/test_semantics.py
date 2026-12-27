"""Regression cases for routing, speaking budgets, and semantic OOXML."""
import sys, tempfile, unittest, json, io, zipfile, shutil
from unittest.mock import patch
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import brief_modes as bm
import speech_timing as timing
import source_adapter as sa
import validate_delivery as vd
import language_review as lr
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

    def test_math_region_requires_exact_visual_line_and_unchanged_numbers(self):
        line="保本量为900-9=100杯"
        read=dict(lines=[line],equations=[dict(line=line,original="900-9=100",local="900 ÷ 9 = 100")])
        with patch.object(vd,"recognize_image",return_value=read):
            manual="保本量为900 ÷ 9 = 100杯"
            self.assertEqual(vd.offline_ocr_lines(None),[line])
            self.assertEqual(vd.offline_ocr_lines(None,"净利润为900 ÷ 9 = 100元"),[line])
            self.assertEqual(vd.offline_ocr_lines(None,manual),[manual])
            for wrong in ("900 + 9 = 100","900 ÷ 9 = 101","900 ÷ 9 = −100","900 ÷ 9 = 1.00"):
                read["equations"][0]["local"]=wrong
                self.assertEqual(vd.offline_ocr_lines(None,manual),[line])
                if "÷" in wrong:
                    self.assertEqual(vd.offline_ocr_lines(None,"保本量为"+wrong+"杯"),[line])

    def test_ocr_pipe_rows_keep_duplicate_values_and_signs(self):
        rows=vd.pipe_rows("销量 | 收入 | 成本 | 利润\n80 杯 | 1200 | 1380 | −180\n100 杯 | 1500 | 1500 | 0")
        observed=["模拟•数据","销量","收入","成本","利润","80杯","1200","1380","-180",
                  "100杯","1500","1500","0"]
        def gaps(lines):
            return vd.image_text_gaps("\n".join(vd.observed_lines({"observed_text":lines})),
                                      ["模拟·数据"],["−180"],"",rows)
        self.assertEqual(gaps(observed),[])
        self.assertTrue(gaps(observed[:-1]))
        self.assertTrue(gaps(observed[:-2]+["0"]))
        self.assertTrue(gaps(observed[:-3]+["15001500","0"]))
        self.assertTrue(gaps([v.replace("-180","+180") for v in observed]))
        self.assertTrue(gaps(observed[:6]+["1380","1200"]+observed[8:]))
        self.assertTrue(gaps(observed[:5]+observed[9:]+observed[5:9]))

    def test_stress_page_is_not_the_first_metric(self):
        slides=[dict(id="one",chart_text=["12%"]),dict(id="detail",body_copy=["a","b","c","d"]),
                dict(id="backup",appendix=True,table_text=["a","b","c","d","e"])]
        self.assertEqual(bm.plan(dict(slides=slides))["sample"],"detail")
        self.assertEqual(bm.plan(dict(slides=slides,sample_id="one"))["sample"],"one")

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

    def test_silent_backup_preserves_mapping_and_handover(self):
        pages = [dict(id=str(i),appendix=i in (3,7)) for i in range(1,8)]
        people = ["甲","乙"]
        self.assertEqual(bm.plan(dict(slides=pages,speakers=people))["suggested_speakers"],
                         {"1":"甲","2":"甲","4":"甲","5":"乙","6":"乙"})
        settings = dict(duration_mode="strict", speakers=people)
        backup = dict(page=2, appendix=True, target_seconds=0, cue="仅答辩")
        main = [dict(page=1,script="正"*260,target_seconds=60,speaker="甲",transition="下一位"),
                backup, dict(page=3,script="文"*260,target_seconds=60,speaker="乙")]
        result = self.budget(settings,main)
        self.assertEqual(result["errors"],[])
        self.assertEqual(result["metrics"]["speaker_timing"]["target_total_seconds"],120)
        for extra in ({"script":"偷塞正文"}, {"appendix":False}, {"cue":""}, {"speaker":"乙"},
                      {"pause_seconds":1}, {"target_seconds":False}):
            self.assertTrue(self.budget(settings,[main[0],dict(backup,**extra),main[2]])["errors"])
        main[0].pop("transition")
        self.assertTrue(self.budget(settings,main)["errors"])

    def test_pinned_speaker_reserves_time_and_other_speakers_still_get_a_turn(self):
        pages=[dict(id=i,target_seconds=t) for i,t in enumerate((90,30,35,25))]
        pages[0]["speaker"]="乙"
        req=dict(slides=pages,speakers=["甲","乙"])
        self.assertEqual(list(bm.plan(req)["suggested_speakers"].values()),["乙","甲","甲","甲"])
        for page in pages:
            page["speaker"]="乙"
        with self.assertRaisesRegex(ValueError,"without a turn"):
            bm.plan(req)

    def test_duration_labels_cannot_disagree(self):
        self.assertEqual(timing.parse_duration_seconds("Duration: 1 min 25 sec"),85)
        output = {"errors":[], "warnings":[], "metrics":{}}
        timing.validate_timing({"total_seconds": 59}, [dict(script="字"*260,target_seconds=60)],output)
        self.assertTrue(output["errors"])

    def test_time_weighted_sections_and_pinned_demo(self):
        pages=[dict(id=str(i),target_seconds=t) for i,t in enumerate([120,30,30,60])]
        assignment=bm.plan(dict(slides=pages,speakers=["甲","乙"]))["suggested_speakers"]
        self.assertEqual(list(assignment.values()),["甲","乙","乙","乙"])
        a=dict(page=1,script="讲"*260,target_seconds=60)
        b=dict(page=2,script="解"*260,target_seconds=100,demo_seconds=40)
        cfg=dict(duration_mode="strict",demo_seconds=40,demo_page=2)
        self.assertFalse(self.budget(cfg,[a,b])["errors"])
        self.assertTrue(self.budget(dict(cfg,demo_page=1),[a,b])["errors"])
        self.assertTrue(self.budget(cfg,[a,b],{"demo_page":1})["errors"])
        self.assertTrue(self.budget(cfg,None)["errors"])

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

    def test_language_actual_order_groups_table_and_notes_without_aliases(self):
        self.p.slide_width, self.p.slide_height = Inches(16), Inches(9)
        title = self.text("撤下一讲", .5, 32)
        title.text_frame.paragraphs[0].add_run().text = "后呢？"
        a = self.text("引用了什么？", 1.5, 20)
        b = self.text("能解释概念吗？", 2.5, 20)
        self.s.shapes.add_group_shape([a, b])
        t = self.s.shapes.add_table(1, 2, 0, Inches(4), Inches(8), Inches(1))
        t.table.cell(0, 0).text = "离线检索"
        t.table.cell(0, 1).text = "8/9"
        self.s.notes_slide.notes_text_frame.text = "八道题附有引用，并不等于答对八道。"
        self.p.slides.add_slide(self.p.slide_layouts[6])
        ids = self.p.slides._sldIdLst
        ids.insert(0, ids[-1])
        path = self.root / "ordered.pptx"
        self.p.save(path)
        original = vd.sha256_file(path)
        view = lr.read_deck(path, vd)
        first, second = view["slides"]
        self.assertFalse(first["screen"])
        self.assertEqual(second["screen"][second["title_id"]], "撤下一讲后呢？")
        self.assertEqual(second["screen"][f"table:{t.shape_id}/r1/c2"], "8/9")
        self.assertEqual(len(second["screen"]), 5)
        self.assertEqual(second["notes"], "八道题附有引用，并不等于答对八道。")
        self.assertEqual(view["summary"]["notes_pages"], [2])
        self.assertIn([2, "同页多处设问"], view["summary"]["review_hints"])
        for label in ("editable_pptx", "revised_pptx", "ppt_notes_pptx"):
            result = dict(errors=[], warnings=[], metrics={})
            vd.pptx_info(path, result, label, False, None, None, None, .90)
            self.assertEqual(result["errors"] + result["warnings"], [])
            self.assertEqual(result["metrics"][label + "_language"], view["summary"])
            self.assertNotIn(second["notes"], str(result["metrics"]))
        self.assertEqual(view["sha256"], original)
        self.assertEqual(vd.sha256_file(path), original)

    def test_language_bad_package_cannot_report_empty_success(self):
        path = self.root / "corrupt.pptx"
        with zipfile.ZipFile(path, "w"):
            pass
        with self.assertRaises(ValueError):
            lr.read_deck(path, vd)

    def test_language_review_is_context_not_a_question_ban(self):
        line = "两次离线检索的引用覆盖均为 8/9。"
        rows = [dict(page=i, title_id="shape-3", screen={"shape-3": title},
                     notes="", notes_ambiguous=False)
                for i, title in enumerate(("谁来回收？", "Where next?", "谁负责拆解？"), 1)]
        self.assertFalse(lr.signals(rows[:1])["review_hints"])
        rows[0]["screen"]["shape-5"] = rows[1]["screen"]["shape-4"] = line
        rows[1]["notes"] = "接下来，" + line
        flags = lr.signals(rows)["review_hints"]
        self.assertIn([2, "本页或上页整段重复", "shape-4"], flags)
        self.assertIn([2, "备注原样复述画面", "shape-4"], flags)
        self.assertIn([3, "连续三页设问标题"], flags)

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

    def test_bounded_wide_repair_and_native_table_style(self):
        self.text("表格实测",.1,30)
        self.p.slide_width=12191695
        self.p.slide_height=6858000
        src=self.root/"src.pptx"
        self.p.save(src)
        data=dict(rows=[["量","价"],["1","0"]],verification="verified",source_locator="fixture")
        table=dict(name="量价",box_emu=[0,Inches(2),Inches(5),Inches(1)],
            authority=binding(self.json("data.json",data)),style=dict(font_family="SimSun",
            latin_font_family="Times New Roman",format=[dict(border="876442",border_pt=.8)]))
        plan=dict(schema_version=1,normalize_wide=True,input=binding(src),
            pages=[dict(page=1,title="表格实测",tables=[table])])
        out=self.root/"wide.pptx"
        se.run(self.json("plan.json",plan),out,self.root/"check.json")
        check=Presentation(out)
        self.assertEqual(check.slide_width,12192000)
        self.assertEqual(Presentation(src).slide_width,12191695)
        cell=check.slides[0].shapes[-1].table.cell(1,1)
        self.assertEqual(cell.text,"0")
        self.assertEqual(cell._tc.xml.count('val="876442"'),4)
        self.assertIn('typeface="SimSun"',cell._tc.xml)
        self.p.slide_width=Inches(10)
        self.p.save(src)
        plan["input"]=binding(src)
        with self.assertRaisesRegex(ValueError,"not a rounded"):
            se.run(self.json("plan.json",plan),self.root/"bad.pptx",self.root/"bad.json")

    def test_arithmetic_matches_source_and_exact_sentence(self):
        left=self.text("每组",1,20)
        png=self.root/"eq.png"
        Image.new("RGB",(20,6),"white").save(png)
        pic=self.s.shapes.add_picture(str(png),Inches(5),Inches(1),Inches(2),Inches(.42))
        right=self.text("人。",1,20)
        right.left=Inches(7)
        tex=self.root/"formula.tex"
        tex.write_text(r"$12\div 3 =4$")
        text="每组 12 ÷ 3 = 4 人。"
        auth=binding(self.json("copy.json",dict(slides=[dict(page=1,body_copy=[text])])))
        spec=dict(ids=[left.shape_id,pic.shape_id,right.shape_id],text=text,
            font_pt=20,image=binding(png),authority=auth,tex=binding(tex))
        for value in ("1 2 ÷ 3",r"12 \div 3"):
            bad=text.replace("12 ÷ 3",value)
            src=binding(self.json("bad.json",dict(slides=[dict(page=1,body_copy=[bad])])))
            with self.assertRaisesRegex(ValueError,"simple"):
                se.inline_math(self.s,{**spec,"text":bad,"authority":src},1)
        link=left.text_frame.paragraphs[0].runs[0].hyperlink
        link.address="https://example.invalid/authority"
        with self.assertRaisesRegex(ValueError,"links"):
            se.inline_math(self.s,spec,1)
        link.address=None
        with self.assertRaisesRegex(ValueError,"approved"):
            se.inline_math(self.s,{**spec,"text":text.replace("4","5")},1)
        tex.write_text(r"$\frac{12}{3}=4$")
        with self.assertRaisesRegex(ValueError,"simple"):
            se.inline_math(self.s,{**spec,"tex":binding(tex)},1)
        tex.write_text(r"$12\div 3 =4$")
        se.inline_math(self.s,spec,1)
        self.assertEqual((len(self.s.shapes),left.text),(1,text))

    def test_contain_preserves_picture_without_touching_crop_or_bytes(self):
        data=io.BytesIO()
        Image.new("RGB",(60,20),"red").save(data,"PNG")
        pic=self.s.shapes.add_picture(data,0,0,Inches(5),Inches(1))
        se.apply_adjustments(self.s,[dict(id=pic.shape_id,contain_picture=True)])
        self.assertEqual((pic.width,pic.left),(Inches(3),Inches(1)))
        self.assertEqual(pic.image.blob,data.getvalue())
        pic.crop_bottom=.1
        with self.assertRaisesRegex(ValueError,"uncropped"):
            se.adjust(pic,dict(contain_picture=True))

    def test_labels_workbook_and_colors(self):
        data=dict(categories=["甲","乙"],series=[dict(name="比例",values=[.12,.34])],
                  verification="verified",source_locator="fixture")
        spec=dict(name="调查",box_emu=[0,0,Inches(4),Inches(3)],authority=binding(self.json("a.json",data)),
                  type="line",series_colors=["875421"],value_format="0%",font_pt=14)
        graph=se.chart_from_data(self.s,spec).chart
        se.check_chart(graph,data)
        self.assertEqual(str(graph.series[0].format.line.color.rgb),"875421")
        self.assertEqual(graph.value_axis.tick_labels.number_format,"0%")
        with self.assertRaises(ValueError):
            se.check_chart(graph,{**data,"categories":["乙","甲"]})
        with self.assertRaises(ValueError):
            se.check_chart(graph,{**data,"series":[dict(name="利润",values=[.12,.34])]})
        chart2=se.chart_from_data(self.s,{**spec,"type":"pie","series_colors":["875421","175421"]}).chart
        self.assertTrue(chart2.has_legend)
        se.check_chart(chart2,data)
        chart3=se.chart_from_data(self.s,{**spec,"tick_step":.1,"grid_color":"D7DCDD","line_pt":2}).chart
        self.assertEqual(chart3.value_axis.major_unit,.1)
        self.assertEqual(chart3.series[0].format.line.width,Pt(2))
        with self.assertRaisesRegex(ValueError,"tick_step"):
            se.chart_from_data(self.s,{**spec,"tick_step":0})
        changed=se.CategoryChartData()
        changed.categories=data["categories"]
        changed.add_series("比例",[.34,.12])
        graph.part.chart_workbook.xlsx_part.blob=changed.xlsx_blob
        with self.assertRaisesRegex(ValueError,"worksheet"):
            se.check_chart(graph,data)

    def test_axis_titles_bounds_and_markers_round_trip(self):
        data=dict(categories=["甲","乙"],series=[dict(name="比例",values=[.12,.34])],
                  category_title="方案",value_title="占比",verification="verified",source_locator="fixture")
        spec=dict(name="验证",box_emu=[0,0,Inches(4),Inches(3)],authority=binding(self.json("data.json",data)),
                  type="line",markers=[["circle",6]],axis_color="8899AA",tick_marks="none",legend_position="top",
                  value_bounds=[0,1],grid_pt=.75,font_family="Arial",font_color="142D40",axis_titles=True)
        se.chart_from_data(self.s,spec)
        deck=self.root/"trial.pptx"
        self.p.save(deck)
        graph=Presentation(deck).slides[0].shapes[0].chart
        se.check_chart(graph,data,spec)
        self.assertEqual(graph.value_axis.axis_title.text_frame.text,"占比")
        self.assertEqual(graph.category_axis.axis_title.text_frame.text,"方案")
        self.assertEqual(graph.category_axis.major_tick_mark,se.XL_TICK_MARK.NONE)
        self.assertEqual(graph.value_axis.major_gridlines.format.line.width,Pt(.75))
        graph.series[0].marker.size=8
        with self.assertRaisesRegex(ValueError,"markers"):
            se.check_chart(graph,data,spec)

    def test_never_clip_or_invent_axis_details(self):
        data=dict(categories=["Q1","Q2"],series=[dict(name="数量",values=[90,93])],
                  verification="user-authority",source_locator="synthetic")
        spec=dict(type="column",name="实验",box_emu=[0,0,Inches(4),Inches(2)],
                  authority=binding(self.json("src.json",data)))
        graph=se.chart_from_data(self.s,dict(spec,gap_width=85,value_bounds=[0,100])).chart
        self.assertEqual(graph.plots[0].gap_width,85)
        for extra in (dict(value_bounds=[80,100]),dict(value_bounds=[0,92]),dict(axis_titles=True),
                      dict(type="pie",grid_pt=1),dict(type="line",markers=[["circle",0]]),
                      dict(type="line",markers=[]),dict(gap_width=501),dict(tick_marks="weird")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                se.chart_from_data(self.s,dict(spec,**extra))

    def equation_plan(self, **changes):
        import hashlib
        self.text("分式示例",.1,30)
        png=io.BytesIO()
        Image.new("RGB",(50,10),"white").save(png,format="PNG")
        blob=png.getvalue()
        self.s.shapes.add_picture(io.BytesIO(blob),0,Inches(3))
        pic=self.s.shapes.add_picture(io.BytesIO(blob),0,Inches(2))
        src=self.root/"src.pptx"
        self.p.save(src)
        data=dict(verification="verified",source_locator="synthetic",page=1,id=pic.shape_id,
                  image_sha256=hashlib.sha256(blob).hexdigest(),tex=r"\frac{900}{15-6}=\sum_{i=1}^{n} x_i")
        data.update(changes)
        math=dict(id=pic.shape_id,font_pt=20,font_family="STIX Two Math",
                  authority=binding(self.json("verified.json",data)))
        page=dict(page=1,title="分式示例",native_math=[math])
        return self.json("plan.json",dict(schema_version=1,input=binding(src),pages=[page]))

    @unittest.skipUnless(shutil.which("pandoc"),"native math needs a local Pandoc")
    def test_equation_reopen_and_shared_image_relationship(self):
        plan=self.equation_plan()
        src=Presentation(self.root/"src.pptx").slides[0].shapes[-1]
        out=self.root/"out.pptx"
        stats=se.run(plan,out,self.root/"report.json")["pages"][0]
        self.assertEqual(stats["verified_equations"],1)
        shapes=Presentation(out).slides[0].shapes
        self.assertEqual(src.image.blob,shapes[1].image.blob)
        self.assertEqual(shapes[-1].shape_id,src.shape_id)
        self.assertEqual(shapes[-1].width,src.width)
        for tag in ("f","nary","sSub"):
            self.assertEqual(len(list(shapes[-1]._element.iter(se.native_math.M+tag))),1)

    def test_unverified_or_wrong_image_does_not_convert(self):
        for extra in (dict(verification="guess"),dict(image_sha256="0"*64),dict(page=2)):
            with self.subTest(extra=extra):
                plan=self.equation_plan(**extra)
                with self.assertRaises(ValueError):
                    se.run(plan,self.root/"out.pptx",self.root/"report.json")
                self.assertFalse((self.root/"out.pptx").exists())

    def test_equation_rejects_unsupported_input_or_no_converter(self):
        with patch.object(se.native_math.shutil,"which",return_value=None):
            with self.assertRaisesRegex(ValueError,"Pandoc"):
                se.native_math.convert("x_i")
        for expr in (r"\input{file}","1$+2","x\n+y",r"\def\foo{x}",""):
            with self.assertRaisesRegex(ValueError,"TeX"):
                se.native_math.convert(expr)

    def test_bar_order_baselines_and_pie_domain(self):
        def graph(kind,values):
            data=dict(categories=["甲","乙"],series=[dict(name="差额",values=values)],
                      verification="verified",source_locator="fixture")
            return se.chart_from_data(self.s,dict(name="比较",type=kind,show_values=True,
                box_emu=[0,0,Inches(4),Inches(3)],authority=binding(self.json("axis.json",data)))).chart
        g=graph("bar",[.9,.93])
        self.assertTrue(g.category_axis.reverse_order)
        self.assertEqual(g.value_axis.minimum_scale,0)
        self.assertTrue(g.plots[0].data_labels.show_value)
        self.assertNotIn('crosses val="max"',g._chartSpace.xml)
        self.assertEqual(graph("column",[-6,-5]).value_axis.maximum_scale,0)
        self.assertIsNone(graph("column",[-6,5]).value_axis.minimum_scale)
        self.assertIsNone(graph("line",[.9,.93]).value_axis.minimum_scale)
        for values in ([-1,3],[0,0]):
            with self.assertRaisesRegex(ValueError,"pie"):
                graph("pie",values)

    def test_native_pipe_table_checks_position_not_delimiters(self):
        entry=dict(title="测算",table_text=["销量 | 利润","80 杯 | −180","120 杯 | +180"],
                   data={"path":"not-on-slide.json"})
        cells={f"table:8/r{i}/c{j}":v.strip() for i,row in enumerate(entry["table_text"],1)
               for j,v in enumerate(row.split("|"),1)}
        page=vd.SlideInfo(1,"","","测算\n销量 利润\n80 杯 −180\n120 杯 +180","测算",1,1,0,text_objects=cells)
        r={"errors":[]}
        vd.compare_slide_copy([page],[entry],r,"fixture")
        self.assertEqual(r["errors"],[])
        cells["table:8/r2/c2"],cells["table:8/r3/c2"]="+180","−180"
        vd.compare_slide_copy([page],[entry],r,"fixture")
        self.assertIn("cells or order",r["errors"][0])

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
