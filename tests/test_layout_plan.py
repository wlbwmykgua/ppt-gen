"""Offline design-planning and real template composition checks (synthetic fixtures)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import brief_modes as bm
import compose_template_overview as composer
import layout_plan as lp
import slide_prompts as prompts
import validate_delivery as qa
import page_reuse as reuse
import source_adapter as adapter


class LayoutTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.deck = {"schema_version":1, "slides":[
            {"page":i, "id":f"s{i}", "title":"主题", "purpose":"比较",
             "layout":{"id":role, "reason":"相同阅读结构","focus":"应用","composition":"左图右文"}}
            for i,role in enumerate(["story","demo","story","path"],1)]}

    def save(self, filename, data):
        path = self.root / filename
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def visual(self):
        plan = lp.from_file(self.save("outline.json",self.deck), "airy", "s2")
        return self.save("visual.json",{"layout_plan":plan,"layouts":plan["layouts"]})

    def test_role_grouping_and_density(self):
        r = bm.plan(dict(self.deck, options={"quality":"premium","density":"rich","whitespace":"airy"},sample_id="s2"))
        self.assertEqual((r["sample"],r["layouts"],r["layout_ids"]),("s2",3,["story","demo","path"]))
        self.assertEqual((r["density"],r["whitespace"]),("rich","airy"))
        self.assertEqual(bm.plan(dict(self.deck,request_overview=True,legacy_six=True))["layouts"],6)
        self.assertEqual(bm.plan(dict(self.deck,stop_after="style-options",preview_count=3,options={"quality":"premium"}))["layouts"],0)
        self.assertEqual(bm.plan(dict(self.deck,reconstruction=True))["layout_status"],"preserve-design")
        self.assertEqual(bm.plan(dict(self.deck,options={"quality":"quick"}))["layout_ids"],r["layout_ids"])

    def test_json_outline_import(self):
        path = self.save("deck.json",self.deck)
        self.assertEqual(adapter.inspect_file(path)["kind"],"json-outline")
        self.assertEqual(adapter.inspect_file(self.save("not-deck.json",{"slides":[{}]}))["kind"],"unknown")

    def test_outline_with_reference_keeps_copy_not_external_approvals(self):
        rows = ["Task | Gain", "Summary | 0.1", "Debugging | 0.6"]
        for slide in self.deck["slides"]:
            slide.update(body_copy=["One upgrade."], table_text=rows, footer="Demo",
                         claim_ids=["old"], image_prompt="private", status="approved")
        self.deck["options"] = {"language":"en"}
        path = self.save("case.json",self.deck)
        record = dict(adapter.inspect_input("outline",str(path)), _input_index=0)
        logo = dict(kind="image",semantic_role="template",exists=True,role="brand",_input_index=1,
                    _images=[{"path":"logo","width":64,"height":64}])
        data = adapter.seed_slides([logo,record])
        self.assertEqual([p["id"] for p in data], ["s1","s2","s3","s4"])
        self.assertEqual([prompts.screen_copy(p) for p in data],
                         [prompts.screen_copy(p) for p in self.deck["slides"]])
        self.assertEqual(data[0]["claim_ids"], [])
        self.assertNotIn("image_prompt", data[0])
        self.assertNotIn("_outline", adapter.public_record(record))
        self.assertEqual(adapter.recommend_route([record],"editable-deck")["entry_phase"],"style-options")
        plan = lp.from_file(path,sample_id="s1")
        for preview in (True,False):
            self.assertIn("英文",prompts.compile_prompts(plan,preview=preview)[0]["prompt"].splitlines()[0])
        self.deck["slides"][0]["id"] = "s2"
        self.assertEqual(adapter.inspect_file(self.save("bad.json",self.deck))["kind"], "corrupt")

    def test_preview_conflict_and_accidental_rubric_substring(self):
        for task in (dict(request_previews=False,stop_after="style-options"),
                     dict(request_previews=False,preview_count=2),
                     dict(rubric=["样本"],slides=[dict(id="a",rubric_ids="样本量")])):
            with self.assertRaises(ValueError):
                bm.plan(task)

    def test_teaching_defaults_propagate_to_boards_pages_and_handouts(self):
        for s in self.deck["slides"]:
            s.update(body_copy=["计算中间量"], footer="模拟数据")
        cover, detail, case, closing = self.deck["slides"]
        cover["prompt_role"] = "cover"
        closing["layout"]["id"] = "closing"
        detail.update(table_text=["销量    利润", "99    −9"], required_text=["100 杯保本"])
        case["layout"]["whitespace"] = "airy"
        for brief in ("数据库课堂汇报", "论文讲解", "项目答辩", "Class presentation"):
            deck = dict(self.deck, brief=brief)
            resolved = bm.plan(deck)
            self.assertEqual((resolved["density"], resolved["whitespace"], resolved["sample"]),
                             ("rich", "compact", detail["id"]))
            plan = lp.from_file(self.save("course.json", deck), sample_id=detail["id"])
            self.assertEqual(plan["preview"], resolved["preview"])
            self.assertEqual(plan["density"], resolved["density"])
            self.assertEqual([p["whitespace"] for p in plan["pages"]], ["compact","compact","airy","compact"])
            board, = prompts.compile_prompts(plan, preview=True)
            pages = prompts.compile_prompts(plan)
            cue = prompts.type_direction(plan, deck, detail)
            self.assertTrue(cue)
            self.assertIn(cue, board["prompt"].splitlines()[0])
            self.assertIn("99    −9", board["prompt"])
            for entry, slide in zip(pages, deck["slides"]):
                header, copy = entry["prompt"].split("\n", 1)
                self.assertEqual(cue in header, slide in (detail, case))
                self.assertEqual(prompts.SPACE["compact"] in header, slide == detail)
                self.assertEqual(copy, prompts.screen_copy(slide))
            prompts.verify_handout(prompts.handout([p["prompt"] for p in pages]), deck["slides"])

    def test_density_overrides_are_independent_of_whitespace_and_quality(self):
        for settings, expected in [
            (dict(brief="产品路演"), ("standard", "balanced")),
            (dict(scene="course", options={"whitespace":"airy"}), ("rich", "airy")),
            (dict(scene="course", options={"density":"light"}), ("light", "balanced")),
            (dict(scene="course", options={"density":"standard","whitespace":"compact"}), ("standard", "compact")),
            (dict(scene="course", options={"density":"reading"}), ("reading", "balanced")),
        ]:
            deck = dict(self.deck, **settings)
            choices = bm.plan(deck)
            plan = lp.from_file(self.save("plan-input.json", deck))
            for result in (choices, plan):
                self.assertEqual((result["density"], result["whitespace"]), expected)
            self.assertEqual(choices["previews"], 2)
        self.assertEqual(bm.plan({"scene":"course"}, {"density":"standard"})["whitespace"], "balanced")
        for flag in ("fixed_design", "reconstruction"):
            deck = dict(self.deck, scene="course", **{flag:True})
            plan = lp.from_file(self.save("locked.json", deck))
            self.assertFalse(prompts.type_direction(plan, deck, deck["slides"][0]))
            self.assertEqual(plan["whitespace"], "balanced")
        with self.assertRaises(ValueError):
            lp.from_file(self.save("invalid.json", dict(self.deck, density="unknown")))

    def test_editorial_authority(self):
        self.assertEqual(bm.plan({})["outline_mode"], "smart")
        for flag in ("provided_outline", "outline_locked", "reconstruction"):
            data = {flag: True, "options": {"quality":"premium", "fidelity":"redesign"}}
            self.assertEqual(bm.plan(data)["outline_mode"], "preserve")
        for request in (dict(outline_locked=True, outline_mode="smart"),
                        dict(reconstruction=True, outline_mode="rebuild"), dict(outline_mode="other")):
            with self.assertRaises(ValueError):
                bm.plan(request)
        with self.assertRaises(ValueError):
            bm.profile({"outline_mode":"rebuild"})
        planned = bm.plan(dict(provided_outline=True, outline_mode="rebuild", stop_after="outline",
                               options={"quality":"premium"}, story="问题 → 验证"))
        self.assertEqual((planned["story"], planned["previews"], planned["layouts"]), ("问题 → 验证",0,0))

    def test_recut_traceability(self):
        data = dict(outline_mode="smart", source_page_count=3, slides=[
            dict(id="x",source_pages=[2,1]),dict(id="y",source_pages=[2])])
        with self.assertRaises(ValueError):
            bm.plan(data)
        data["omitted_pages"] = {"3":"删除已撤销的附录"}
        self.assertEqual(bm.plan(data)["source_to_slide_ids"], {"1":["x"],"2":["x","y"],"3":[]})
        with self.assertRaises(ValueError):
            bm.plan(dict(data, outline_mode="preserve"))
        data["slides"][1]["source_pages"] = []
        with self.assertRaises(ValueError):
            bm.plan(data)
        data["slides"][1]["addition_reason"] = "补充讨论题"
        self.assertEqual(bm.plan(data)["source_to_slide_ids"]["2"], ["x"])

    def test_prompt_bound_to_screen_copy_and_sample(self):
        for s in self.deck["slides"]:
            s.update(body_copy=["原案：2026 年目标 42%"], footer="来源：原案", critical_fields=["42%"],
                     image_prompt="别用这条旧提示",speaker_takeaway="不公开")
        plan = json.loads(self.visual().read_text())["layout_plan"]
        self.assertTrue(all("prompt" not in s for s in plan["pages"]))
        for style in ("水彩插画风","深色发布会风"):
            records = prompts.export(plan,self.root/style,sample_only=True,style=style)
            self.assertEqual([i["id"] for i in records],["s2"])
            f = Path(records[0]["prompt_file"])
            self.assertEqual(records[0]["prompt_sha256"],reuse.sha256(f))
            lines = f.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[1:],["主题","原案：2026 年目标 42%","来源：原案"])
            self.assertIn(style,lines[0])
            for private in ("不公开","别用这条旧提示","左图右文","相同阅读结构"):
                self.assertNotIn(private,lines[0])
        self.deck["slides"][-1]["title"]="改动"
        self.save("outline.json",self.deck)
        with self.assertRaises(ValueError):
            prompts.compile_prompts(plan,sample_only=True)

    def test_prompt_handout_and_numeric_boundaries(self):
        for n, s in enumerate(self.deck["slides"]):
            s.update(title=f"主题 {n}", body_copy=["计划招募 20 人", "试用期7 天"],
                     footer=None, critical_fields=["7 天","20"])
        plan = json.loads(self.visual().read_text())["layout_plan"]
        folder = self.root / "handout"
        prompts.export(plan, folder, handout_only=True)
        text = (folder / "prompts.md").read_text(encoding="utf-8")
        prompts.verify_handout(text, self.deck["slides"])
        for before, after in [("7 天","17 天"),("20 人","20.5 人"),("主题 2","主题 0")]:
            with self.assertRaises(ValueError):
                prompts.verify_handout(text.replace(before,after,1), self.deck["slides"])
        for field, raw in [("7 天","试用期17 天"),("7 天","1.7 天"),("20","200"),("20","20.5")]:
            with self.assertRaises(ValueError):
                prompts.screen_copy(dict(page=1,title=raw,body_copy=[],footer="",critical_fields=[field]))
        self.assertEqual(bm.plan({"request_previews":False})["previews"],0)
        self.assertEqual(bm.plan({"stop_after":"slide-prompts"})["previews"],0)

    def test_legacy_plan_does_not_leak_composition(self):
        for s in self.deck["slides"]:
            s.update(body_copy=[], footer="")
        plan = json.loads(self.visual().read_text())["layout_plan"]
        plan.pop("preview")
        plan["schema_version"] = 2
        self.assertEqual(len(prompts.compile_prompts(plan)), 4)
        plan["schema_version"] = 1
        for p in plan["pages"]:
            p["prompt"] = f"唯一视觉重心：应用。左图右文。{lp.SPACE['airy']}"
        entries = prompts.compile_prompts(plan)
        self.assertEqual(len(entries), 4)
        self.assertNotIn("左图右文",entries[0]["prompt"])
        plan["pages"][0]["prompt"] = "stale"
        with self.assertRaises(ValueError):
            prompts.compile_prompts(plan)

    def board_plan(self):
        roles = ["cover", "story", "story", "detail", "story", "story",
                 "case", "comparison", "chart", "process"]
        self.deck["slides"] = [
            dict(page=i, id=f"s{i}", title=f"主题 {i}", purpose="剧情",
                 layout=dict(id=role, reason="测试", focus="要点", composition="内部排版"),
                 body_copy=["课上演示", "其它信息"], footer="材料节选",
                 preview_copy=["课上演示"]) for i, role in enumerate(roles, 1)]
        return json.loads(self.visual().read_text())["layout_plan"]

    def test_new_design_exclusions(self):
        plan = self.board_plan()
        for style in ("深色科技风", "暗底蓝绿霓虹 HUD", "Dark Tech", "瑞士海报风",
                      "瑞士国际主义风格", "红黑国际主义招贴", "Swiss-style poster"):
            with self.subTest(style=style):
                for preview in (True, False):
                    with self.assertRaisesRegex(ValueError, "默认选样"):
                        prompts.compile_prompts(plan, style=style, preview=preview)
        requested, = prompts.compile_prompts(plan, style="瑞士海报风", preview=True, explicit_style=True)
        self.assertIn("瑞士海报风", requested["prompt"])

    def test_style_filter_preserves_content_and_alternatives(self):
        self.board_plan()
        self.deck["slides"][1]["body_copy"] = ["分析瑞士海报风与深色科技风的区别", "课上演示"]
        plan = json.loads(self.visual().read_text())["layout_plan"]
        for style in ("", "浅底学术期刊风", "清爽教材图解风", "蓝白科技图解", "红色标注、黑体标题", "深色纪实摄影"):
            entry, = prompts.compile_prompts(plan, preview=True, style=style)
            header, *slides = entry["prompt"].splitlines()
            self.assertIn(style or "浅底", header)
            self.assertIn("分析瑞士海报风与深色科技风的区别", slides[1])
            self.assertEqual(len(slides), 6)

    def test_fallback_uses_full_outline_without_rewriting_display_copy(self):
        self.board_plan()
        # Hold topic, preview pages and visible wording constant; vary a later task.
        self.deck["preview_ids"] = [s["id"] for s in self.deck["slides"][:6]]
        for slide in self.deck["slides"]:
            slide["layout"]["id"] = "story"
        last = self.deck["slides"][-1]

        def preview(style=""):
            plan = json.loads(self.visual().read_text())["layout_plan"]
            entry, = prompts.compile_prompts(plan, style=style, preview=True)
            return entry["prompt"].split("\n", 1)

        original, copy = preview()
        curated = preview("日系生活杂志，窗光摄影与细腻小标题")
        last["table_text"] = ["真实表格 2026"]
        mixed, same_copy = preview()
        self.assertNotEqual(mixed, original)
        self.assertEqual(same_copy, copy)
        self.assertNotIn("真实表格", mixed + same_copy)
        self.assertEqual(preview("日系生活杂志，窗光摄影与细腻小标题"), curated)
        last["appendix"] = True
        self.assertEqual(preview(), [original, copy])
        last["appendix"] = False
        last["preview_role"] = "process"
        self.assertNotIn(preview()[0], (original, mixed))

    def test_preview_default_and_overrides(self):
        plan = self.board_plan()
        spec = plan["preview"]
        self.assertEqual(spec["page_ids"], ["s1","s2","s7","s8","s9","s10"])
        self.assertEqual((spec["columns"], spec["rows"]), (3, 2))
        planned = bm.plan(dict(self.deck, sample_id="s2"))
        self.assertEqual((planned["previews"],planned["preview"],planned["layouts"]), (2,spec,0))
        self.deck["slides"][-1].update(appendix=True, data={"internal":"example"})
        self.assertNotIn("s10",bm.plan(self.deck)["preview"]["page_ids"])
        self.deck["slides"][-1].pop("data")
        self.deck["slides"][-1].pop("appendix")
        self.assertIsNone(bm.plan(dict(self.deck, stop_after="outline"))["preview"])
        self.assertIsNone(bm.plan(dict(self.deck, options={"quality":"quick"}))["preview"])
        chosen = ["s1","s2","s4","s7","s8","s9"]
        self.deck["preview_ids"] = chosen
        self.assertEqual(bm.plan(self.deck)["preview"]["page_ids"], chosen)
        for invalid in [chosen[::-1], chosen[1:], chosen[:-1]+["s1"], chosen[:-1]+["missing"]]:
            with self.assertRaises(ValueError):
                bm.plan(dict(self.deck, preview_ids=invalid))
        self.deck.pop("preview_ids")
        self.deck["preview_format"] = "single"
        single = json.loads(self.visual().read_text())["layout_plan"]
        self.assertEqual(prompts.compile_prompts(single, preview=True)[0]["id"], "s2")
        self.deck.pop("preview_format")
        for n in range(1, 6):
            short = bm.plan(dict(self.deck, slides=self.deck["slides"][:n]))["preview"]
            self.assertEqual(len(short["page_ids"]), n)
            self.assertEqual(short["format"], "single" if n == 1 else "board")

    def test_board_prompt_and_selection_qa(self):
        plan = self.board_plan()
        candidates = []
        data = dict(schema_version=1, layout_plan=plan, comparison_content_id="s2",
                    selected_id="B", selected_reason="用户选择", candidates=candidates)

        def check():
            result = {"errors":[], "warnings":[], "metrics":{}}
            qa.validate_style_options(self.save("options.json",data), result)
            return result["errors"]

        for style in ("A","B"):
            entry, = prompts.export(plan, self.root/style, preview=True, style=style)
            text = Path(entry["prompt_file"]).read_text()
            self.assertEqual(len(text.splitlines()), 7)
            self.assertIn("3列×2行",text)
            self.assertEqual(text.count("其它信息"), 6)  # old preview_copy cannot trim a page
            self.assertNotIn("内部排版",text)
            self.assertEqual(text.count("材料节选"),6)
            tiles = []
            path = self.root/f"{style}.png"
            board = Image.new("RGB",(960,540),"white")
            draw = ImageDraw.Draw(board)
            for i, sid in enumerate(entry["page_ids"]):
                x, y = 16+320*(i%3), 60+220*(i//3)
                draw.rectangle((x,y,x+287,y+161),fill=(20*i,40,ord(style)))
                draw.rectangle((x+10,y+10,x+60,y+50),fill="white")
                tile_path = self.root/style/f"{sid}.png"
                board.crop((x,y,x+288,y+162)).save(tile_path)
                tiles.append(dict(id=sid,box=[x,y,288,162],path=str(tile_path),sha256=reuse.sha256(tile_path)))
            board.save(path)
            candidates.append(dict(id=style, image=str(path), sha256=reuse.sha256(path),
                                   width=960,height=540,hard_gate="passed",parameters=dict(style=style),
                                   prompt_file=entry["prompt_file"],prompt_sha256=entry["prompt_sha256"],
                                   preview_tiles=tiles, preview_review=dict(board_sha256=reuse.sha256(path),
                                       tiles=[dict(id=t["id"], family=f, issues=[]) for t, f in zip(
                                           tiles, ("scene","focus","columns","table","chart","flow"))])))
        self.assertEqual(check(),[])
        # Two different frames or file encodings do not make different designs.
        original = candidates[1]
        alternate = self.root/"same-content.png"
        with Image.open(candidates[0]["image"]) as board:
            board.putpixel((0,0),(2,3,4))
            board.save(alternate)
        sha = reuse.sha256(alternate)
        candidates[1] = dict(original,image=str(alternate),sha256=sha,
                             preview_tiles=candidates[0]["preview_tiles"],
                             preview_review=dict(original["preview_review"],board_sha256=sha))
        self.assertIn("repeats the same set", str(check()))
        candidates[1] = original
        candidate = candidates[0]
        tiles = candidate.pop("preview_tiles")
        self.assertTrue(check())  # a single preview cannot pass as a whole board
        candidate["preview_tiles"] = tiles[::-1]
        self.assertTrue(check())
        candidate["preview_tiles"] = tiles
        tiles[0]["box"][2] -= 1
        self.assertTrue(check())
        tiles[0]["box"][2] += 1
        tiles[1]["box"][0] -= 100
        self.assertTrue(check())
        tiles[1]["box"][0] += 100
        self.assertEqual(check(),[])
        old = tiles[0].copy()
        del tiles[0]["path"]
        self.assertTrue(check())
        tiles[0].update(old,sha256="0"*64)
        self.assertTrue(check())
        tiles[0].update(path=tiles[1]["path"],sha256=tiles[1]["sha256"])
        self.assertTrue(check())  # real, correctly hashed file, wrong slide
        tiles[0].update(old)
        self.assertEqual(check(),[])
        single, = prompts.export(plan,self.root/"anchor",sample_only=True)
        candidate.update(prompt_file=single["prompt_file"],prompt_sha256=single["prompt_sha256"])
        self.assertTrue(check())
        self.deck["slides"][0]["preview_copy"] = ["编造数字"]
        with self.assertRaisesRegex(ValueError,"approved slide"):
            prompts.compile_prompts(json.loads(self.visual().read_text())["layout_plan"],preview=True)

    def test_preview_full_copy_and_empty_content(self):
        self.board_plan()
        slide = self.deck["slides"][1]
        slide.update(preview_copy=[], subtitle="分组试用", chart_text=["甲组 18 人", "乙组 32 人"],
                     table_text=["2025 年：50 人"], required_text=["仅为目标"], footer=["资料 A", "资料 B"],
                     critical_fields=["18 人", "32 人", "仅为目标"], speaker_takeaway="不公开")
        plan = json.loads(self.visual().read_text())["layout_plan"]
        line = prompts.compile_prompts(plan, preview=True)[0]["prompt"].splitlines()[2]
        self.assertTrue(line.endswith("主题 2；分组试用；课上演示；其它信息；甲组 18 人；乙组 32 人；2025 年：50 人；仅为目标；资料 A；资料 B"))
        self.assertNotIn("不公开", line)
        slide.update(body_copy=[], chart_text=[], table_text=[], required_text=[], critical_fields=[], labels=["仅标签"])
        with self.assertRaisesRegex(ValueError, "complete on-slide"):
            prompts.compile_prompts(json.loads(self.visual().read_text())["layout_plan"], preview=True)

    def test_preview_boards_two_to_six_and_saved_v3(self):
        self.board_plan()
        slides = self.deck["slides"]
        for count in range(2, 7):
            self.deck["slides"] = slides[:count]
            plan = json.loads(self.visual().read_text())["layout_plan"]
            cols, rows, (w, h) = lp.grid(count)
            spec = plan["preview"]
            entry, = prompts.export(plan, self.root/str(count), preview=True)
            board = Image.new("RGB", (1920, 1080), "white")
            image_path = self.root/"board.png"
            tiles = []
            for i, sid in enumerate(spec["page_ids"]):
                x, y = 56 + (w+28)*(i%cols), 132 + (h+48)*(i//cols)
                tile = Image.new("RGB", (w, h), (80, 20*i, 60))
                ImageDraw.Draw(tile).rectangle((5, 5, 80, 55), fill="white")
                src = self.root/f"{sid}.png"
                tile.save(src)
                board.paste(tile, (x,y))
                tiles.append(dict(id=sid, box=[x,y,w,h], path=str(src), sha256=reuse.sha256(src)))
            board.save(image_path)
            prompt = Path(entry["prompt_file"])
            digest = reuse.sha256(image_path)
            review = dict(board_sha256=digest, tiles=[dict(id=t["id"], family=f, issues=[])
                          for t, f in zip(tiles, ("scene","text","chart","columns","table","flow"))])
            candidate = dict(preview_tiles=tiles, sha256=digest, preview_review=review)
            qa.check_preview_board(plan, candidate, image_path, prompt)
            with self.assertRaisesRegex(ValueError, "preview_review"):
                qa.check_preview_board(plan, dict(preview_tiles=tiles), image_path, prompt)
            old_full = self.root / "saved-v4.txt"
            deck = json.loads(Path(plan["outline"]["path"]).read_bytes())
            old_full.write_text("设计一张16:9中文PPT模板总览图「旧稿」。" +
                                prompts.board_instructions(spec) + "\n" +
                                "\n".join(prompts.board_lines(deck, spec)))
            saved = dict(plan, schema_version=4)
            lp.check(saved)
            qa.check_preview_board(saved, dict(preview_tiles=tiles), image_path, old_full)
            old = self.root/"saved.txt"
            old.write_text("设计一张16:9中文PPT模板总览图「主题」，适当留白。" +
                           prompts.board_instructions(spec, legacy=True) + "\n" +
                           "\n".join(f"{j:02d} {'封面' if j == 1 else '要点'}｜主题 {j}；课上演示；材料节选"
                                     for j in range(1, count+1)))
            with self.assertRaisesRegex(ValueError, "board prompt"):
                qa.check_preview_board(plan, dict(preview_tiles=tiles), image_path, old)
            old_plan = dict(plan, schema_version=3)
            lp.check(old_plan)
            archived = [dict(id=t["id"], box=t["box"]) for t in tiles]
            qa.check_preview_board(old_plan, dict(preview_tiles=archived), image_path, old)

    def test_incomplete_or_reordered(self):
        with self.assertRaises(ValueError):
            lp.compile_pages(self.deck["slides"],"airy","unknown")
        del self.deck["slides"][2]["layout"]
        with self.assertRaises(ValueError):
            bm.plan(self.deck)
        self.deck["slides"].reverse()
        with self.assertRaises(ValueError):
            lp.compile_pages(self.deck["slides"],"airy")

    def test_stale_plan_or_fake_layout(self):
        obj = json.loads(self.visual().read_text())
        obj["layouts"].append("data-chart")
        with self.assertRaises(ValueError):
            lp.layout_ids(obj)
        self.deck["slides"][-1]["title"]="改动"
        self.save("outline.json", self.deck)
        with self.assertRaises(ValueError):
            lp.check(obj["layout_plan"])

    def test_real_adaptive_composer_and_validation(self):
        visual = self.visual()
        self.compose(visual,["story:叙事","demo:演示","path:路线"])
        self.deck["slides"][-1]["title"]="新"
        self.save("outline.json", self.deck)
        with self.assertRaises(ValueError):
            lp.layout_ids(json.loads(visual.read_text()))

    def test_actual_legacy_six(self):
        self.compose(self.save("legacy.json",{"layouts":list(lp.LEGACY)}),list(composer.DEFAULT_LABELS))

    def test_grid_extents(self):
        for n in range(1,31):
            cols, rows, (w,h) = lp.grid(n)
            self.assertLessEqual(w*cols+28*(cols-1),1808)
            self.assertLessEqual((h+30)*rows+18*(rows-1),708)
            self.assertEqual(w*9,h*16)
        self.assertEqual(lp.grid(6),(3,2,(560,315)))

    def compose(self, visual, labels):
        folder = self.root/"specimens"
        folder.mkdir()
        specs = []
        for n,label in enumerate(labels):
            source=folder/f"{n}.png"
            Image.new("RGB",(1280,720),(n*30,120,210)).save(source)
            specs.append(f"{label}={source}")
        args=SimpleNamespace(slide=specs, visual_system=visual, output=self.root/"board.png",
                             title=None, force=False, font_path=None)
        data = composer.run(args)
        report = self.save("manifest.json",data)
        result={"errors":[],"warnings":[],"metrics":{}}
        qa.validate_template_layouts(folder,result,1280,720,report,visual)
        qa.validate_template_overview(args.output,report,visual,result)
        self.assertFalse(result["errors"],result["errors"])
        data["inputs"][0]["layout_id"] = "unsupported"
        qa.validate_template_layouts(folder,result,1280,720,self.save("bad.json",data),visual)
        self.assertTrue(result["errors"])
        args.slide=specs[:-1]
        with self.assertRaisesRegex(ValueError,"specimens"):
            composer.run(args)

    def test_choice_move_is_not_a_palette_change(self):
        def design(version,tone):
            data=json.loads(self.visual().read_bytes())
            options=self.save(version+".json",dict(layout_plan=data["layout_plan"],selected_id="B",
                                                    candidates=[dict(id="B",color=tone)]))
            return self.save("v-"+version+".json",dict(data,selected_id="B",
                    source_style_options=str(options),source_style_options_sha256=reuse.sha256(options)))
        key=reuse.design_token(design("before","pine"),self.deck)
        self.assertEqual(key,reuse.design_token(design("after","pine"),self.deck))
        self.assertNotEqual(key,reuse.design_token(design("new","coral"),self.deck))

    def test_rebinding_preserves_other_slides(self):
        visual=self.visual()
        sample=self.root/"image.png"
        Image.new("RGB",(160,90),"white").save(sample)
        manifest={"slides":[dict(page=s["page"],id=s["id"],path=str(sample),sha256=reuse.sha256(sample))
                            for s in self.deck["slides"]]}
        report=self.save("qa.json",dict(mode="final-delivery",passed=True,errors=[]))
        index=reuse.make_index(self.deck,visual,manifest,report)
        self.deck["slides"][1]["layout"]["composition"]="纯文字"
        self.assertEqual(reuse.plan(self.deck,self.visual(),index)["impact"],{"regenerate":1,"reuse-candidate":3})
        self.assertEqual(reuse.plan(self.deck,self.save("new.json",dict(json.loads(visual.read_text()),palette="pink")),index)["impact"]["regenerate"],4)
        self.deck["options"] = {"density":"rich", "whitespace":"airy"}
        self.assertEqual(reuse.plan(self.deck,self.visual(),index)["impact"]["regenerate"],4)
