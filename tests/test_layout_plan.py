"""Offline design-planning and real template composition checks (synthetic fixtures)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from PIL import Image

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
        plan["schema_version"] = 1
        for p in plan["pages"]:
            p["prompt"] = f"唯一视觉重心：应用。左图右文。{lp.SPACE['airy']}"
        entries = prompts.compile_prompts(plan)
        self.assertEqual(len(entries), 4)
        self.assertNotIn("左图右文",entries[0]["prompt"])
        plan["pages"][0]["prompt"] = "stale"
        with self.assertRaises(ValueError):
            prompts.compile_prompts(plan)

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
