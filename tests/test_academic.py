"""Routing, typography and editorial evidence regressions. No live OCR required."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import academic_review as ar
import brief_modes as bm
import layout_plan as lp
import slide_defaults as sd
import slide_prompts as sp
import validate_delivery as vd


def page(role="case"):
    return dict(id="p1",page=1,title="两次都是 8/9，证据相同吗？",visual_type=role,purpose="比较引用页",footer="",
                body_copy=["六讲全选引用解释页","移除一讲引用标签页","两次都附引用"],
                layout=dict(id=role,focus="引用对照",reason="检验差异",composition="比较证据"))


def boxes(height=.09):
    return [dict(text=t,box_normalized_bottom_left=[.1,cy-height/2,.67,height])
            for cy,t in zip((.69,.5,.33),page()["body_copy"])]


class LectureTests(unittest.TestCase):
    def test_scene_routes(self):
        for brief in ("小组课堂汇报", "统计方法论文精读", "开题答辩", "博士组会", "算法课件",
                      "Research presentation", "journal club", "Management science lecture"):
            with self.subTest(brief=brief):
                p=bm.plan({"brief":brief})
                self.assertEqual((p["design_mode"],p["density"],p["whitespace"]),("academic","rich","compact"))
        for brief in ("课堂产品路演", "季度复盘", "团队小组会议", "人物传记", "pitch deck"):
            self.assertEqual(bm.plan({"brief":brief})["design_mode"],"expressive")

    def test_pitch_as_exclusion_or_case_is_not_a_pitch_request(self):
        for brief in ("课堂汇报，不要做成产品路演", "研究汇报，避免像路演一样", "课堂讲解，保留一个路演的案例",
                      "Research presentation, not a pitch deck"):
            self.assertEqual(bm.plan({"brief":brief})["design_mode"],"academic")
        for brief in ("课堂上的融资演练","课堂上模拟产品路演","课堂产品路演，不要太花"):
            self.assertEqual(bm.plan({"brief":brief})["design_mode"],"expressive")

    def test_academic_needs_more_than_a_keyword_on_page(self):
        slides=[page("method"),dict(page("experiment"),id="p2",page=2)]
        self.assertEqual(sd.scene_for(dict(slides=slides)), "research")
        self.assertEqual(sd.scene_for(dict(slides=[dict(page(),title="课堂课件与论文")])), "general")
        self.assertEqual(sd.scene_for(dict(slides=[slides[0],dict(slides[1],appendix=True)])), "general")
        self.assertEqual(sd.scene_for(dict(slides=slides,scene="work")), "work")

    def test_different_intents(self):
        self.assertTrue(sd.dense_academic(dict(brief="季度",design_mode="academic")))
        for extra in (dict(fixed_design=True),dict(reconstruction=True),dict(design_mode="expressive"),
                      dict(density="light"),dict(options=dict(density="standard"))):
            self.assertFalse(sd.dense_academic(dict(brief="组会",**extra)))
        with self.assertRaises(ValueError):
            bm.plan(dict(design_mode="other"))

    def test_sparse_does_not_rewrite(self):
        slide=page()
        items=[slide]
        def flagged(p):
            return any("提要" in v for v in bm.plan(dict(slides=[p],brief="组会"))["story_review"]["warnings"])
        self.assertTrue(flagged(slide))
        self.assertTrue(flagged(dict(slide,visual_type="table",assets=["decoration"])))
        self.assertFalse(flagged(dict(slide,table_text=["甲|乙","3|4"])))
        self.assertEqual(items,[page()])

    def test_lecture_roles_and_light_pages(self):
        plan={"design_mode":"academic","density":"rich","scene":"course"}
        for role,cue in [("case","案例"),("formula","上下标"),("comparison","对齐"),("chart","单位")]:
            self.assertIn(cue,sp.page_direction(plan,{},page(role),{"whitespace":"compact"}))
        for role in ("cover","transition","section","closing","discussion","quiz","qa"):
            self.assertFalse(sd.lecture_detail(page(role)))
            self.assertFalse(sp.type_direction(plan,{},page(role)))
        self.assertFalse(sd.lecture_detail(dict(page(),story={"role":"closing"})))
        self.assertTrue(sd.lecture_detail(dict(page(),layout="case")))

    def test_teaching_layouts_keep_one_copy_and_protect_original_table(self):
        s = page("comparison")
        s.update(table_text=["样本 | 来源 | 数值", "甲 | 记录一 | 3", "乙 | 记录二 | 3"])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"lesson.json"
            for role in ("table", "annotated-example", "source-pair", "evidence-trace"):
                s["layout"]["id"] = role
                path.write_text(json.dumps(dict(schema_version=1, scene="course", slides=[s])))
                plan = lp.from_file(path, sample_id=s["id"])
                text = sp.compile_prompts(plan)[0]["prompt"]
                header, exact = text.split("\n", 1)
                self.assertEqual(exact, sp.screen_copy(s))
                self.assertNotIn(role, header)
                if role in ("source-pair","evidence-trace"):
                    self.assertNotIn("只用原表", header)
                if role == "table":
                    repair = {s["id"]: dict(fix="核对原表", group_rows=True)}
                    with self.assertRaisesRegex(ValueError, "group_rows"):
                        sp.compile_prompts(plan, repair_tiles=repair)
                sp.verify_handout(sp.handout([text]), [s])

    def test_ledger_mode_and_archive(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/"copy.json"
            data=dict(schema_version=1,brief="课堂",slides=[page()],design_mode="academic")
            file.write_text(json.dumps(data))
            plan=lp.from_file(file)
            self.assertEqual(plan["design_mode"],"academic")
            prompt=sp.compile_prompts(plan)[0]["prompt"]
            self.assertIn("正文约3%",prompt)
            self.assertIn(sp.screen_copy(page()),prompt)
            plan.pop("design_mode")
            with self.assertRaisesRegex(ValueError,"design mode"):
                lp.check(plan)
            data.pop("design_mode")
            file.write_text(json.dumps(data))
            prior=lp.from_file(file,archived=True)
            lp.check(prior)
            self.assertNotIn("正文约3%",sp.compile_prompts(prior)[0]["prompt"])

    def test_archive_alias_keeps_hash_guard(self):
        with tempfile.TemporaryDirectory() as d:
            original,alias=Path(d)/"copy.json",Path(d)/"old.json"
            original.write_text(json.dumps(dict(schema_version=1,slides=[page()])))
            plan=lp.from_file(original,archived=True)
            alias.symlink_to(original)
            plan["outline"]["path"]=str(alias)
            lp.check(plan,original)
            original.write_text(original.read_text()+"\n")
            with self.assertRaises(ValueError):
                lp.check(plan,alias)

    def test_multiple_big_rows_not_one_number_or_table_cells(self):
        self.assertTrue(ar.inspect(page(),boxes())["issues"])
        small=boxes(.045)
        self.assertFalse(ar.inspect(page(),[boxes()[0],*small[1:]])["issues"])
        one=[dict(boxes()[0],text="同一个横排单元格") for _ in range(4)]
        audit=ar.inspect(page(),one)
        self.assertTrue(audit["manual_review"])
        self.assertFalse(audit["issues"])

    def test_two_big_prose_lines_but_not_a_single_statistic(self):
        pair=boxes(.10)[:2]
        self.assertTrue(ar.inspect(page(), pair)["issues"])
        self.assertFalse(ar.inspect(page(), pair[:1])["issues"])
        self.assertFalse(ar.inspect(page(), boxes(.05)[:2])["issues"])
        self.assertFalse(ar.inspect(page(), [dict(x,text="1,280.50") for x in pair])["issues"])

    def test_repeated_prose_not_repeated_values(self):
        foot="引用覆盖率=附引用的题数÷测试总题数，不能当作准确率。"
        row={"text":foot.replace("÷","-")}
        self.assertTrue(ar.inspect(dict(page(),footer=foot),[row,row])["issues"])
        self.assertFalse(ar.inspect(dict(page(),body_copy=[foot,foot]),[row,row])["issues"])
        self.assertFalse(ar.inspect(page(),[{"text":"8/9"}]*3)["issues"])
        self.assertTrue(vd.image_text_gaps(row["text"],[foot],[],""))

    def test_override_is_image_bound_and_cannot_change_copy(self):
        img=vd.ImageRecord(Path("x"),1600,900,"a"*64,"b"*64,42)
        s=page()
        texts=[s["title"],*s["body_copy"]]
        def qa(digest,actual):
            record=dict(title=s["title"],observed_text=texts,type_review=dict(sha256=digest,reason="核实字号"))
            result={"warnings":[],"errors":[]}
            with patch.object(vd,"recognize_image",return_value=dict(lines=actual,blocks=boxes())):
                vd.compare_image_manifest_copy([img],[record],[s],None,result,academic=True)
            return result
        self.assertTrue(qa("bad",texts)["errors"])
        self.assertFalse(qa(img.raw_sha256,texts)["errors"])
        self.assertTrue(qa(img.raw_sha256,texts)["warnings"])
        self.assertTrue(qa(img.raw_sha256,texts[:-1])["errors"])

    def test_no_minus_sign_replacement_without_both_proofs(self):
        line="比率=命中数一题数"
        manual="比率=命中数÷题数"
        raw={"lines":[line],"symbols":[dict(line=line,index=line.index("一"),box=[.3,.3,.2,.2])]}
        with patch.object(vd,"recognize_image",return_value=raw):
            with patch.object(vd,"division_glyph",return_value=False):
                self.assertEqual(vd.offline_ocr_lines(None,manual),[line])
            with patch.object(vd,"division_glyph",return_value=True):
                self.assertEqual(vd.offline_ocr_lines(None),[line])
                self.assertEqual(vd.offline_ocr_lines(None,"命中数÷题数"),[line])
                self.assertEqual(vd.offline_ocr_lines(None,manual),[manual])

    def test_only_the_three_bands_of_division_qualify(self):
        # Binary glyph masks, not presentation images.
        for dots,ok in (((),False),((6,),False),((6,12,18),False),((6,18),True)):
            with self.subTest(dots=dots),patch.object(vd.Image,"open") as read:
                im=read.return_value.__enter__.return_value
                im.width=im.height=120
                piece=im.crop.return_value.convert.return_value
                piece.width=38
                def black(p):
                    x,y=p
                    bar=13<=x<=25 and 11<=y<=12
                    dot=18<=x<=20 and any(abs(y-r)<2 for r in dots)
                    return 0 if bar or dot else 255
                piece.getpixel.side_effect=black
                self.assertEqual(vd.division_glyph(None,[.3,.4,.2,.2]),ok)
