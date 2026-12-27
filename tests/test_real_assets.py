"""Original pictures through planning, local layout, reference routing and PPTX QA."""
import json
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from test_regressions import LocalCase, result, rt, vd
import layout_plan
import real_assets as ra
import slide_prompts
import slide_references


class Originals(LocalCase):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.photo = self.root / "private.src"
        Image.new("RGB", (160, 90), "orange").save(self.photo, "PNG")
        self.item = dict(id="field", kind="scene", path=str(self.photo), sha256=rt.sha256(self.photo),
                         purpose="非公开说明", source="用户提供", credit="<script>test</script>",
                         date="未载明", usage="测试", approved=True)
        self.slides = [dict(page=i, id=f"s{i}", title=f"案例 {i}", purpose="观察现场",
                            body_copy=["课堂示例"], footer="", layout=dict(id="case", focus="图",
                            reason="展示案例", composition="整体")) for i in (1, 2)]
        self.slides[1]["real_assets"] = [self.item]
        self.deck = dict(schema_version=1, slides=self.slides)
        self.base = self.root / "clean.png"
        Image.new("RGB", (640, 360), "ivory").save(self.base)
        self.recipe = dict(id="s2", asset_boxes={"field":[40,40,160,90]})

    def plan(self, anchor="s2"):
        return layout_plan.from_file(self.write("copy.json", self.deck), "balanced", anchor)

    def test_review_gallery_is_not_approval(self):
        self.item["approved"] = False
        self.item["reason"] = "可看清站点标识"
        output = self.root / "review.html"
        ra.gallery(self.slides, output)
        text = output.read_text(encoding="utf-8")
        self.assertIn("data:image/png;base64,", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("P2　案例 2", text)
        self.assertIn("推荐理由：可看清站点标识", text)
        self.assertNotIn(str(self.root), text)
        with self.assertRaises(FileExistsError):
            ra.gallery(self.slides, output)
        with self.assertRaisesRegex(ValueError, "unapproved"):
            self.plan()

    def test_only_external_web_sources_are_linked(self):
        self.item["source"] = "https://example.org/report?page=2&lang=zh"
        self.slides[1]["real_assets"].extend([
            dict(self.item, id="file", source=str(self.photo)),
            dict(self.item, id="unsafe", source="javascript:alert(1)")])
        output = self.root / "review.html"
        ra.gallery(self.slides, output)
        text = output.read_text(encoding="utf-8")
        self.assertEqual(text.count("href="), 1)
        self.assertIn('href="https://example.org/report?page=2&amp;lang=zh"', text)
        self.assertNotIn("javascript:", text)
        self.assertNotIn(str(self.root), text)

    def test_prompt_routes_keep_copy_no_private_material(self):
        plan = self.plan()
        board, = slide_prompts.compile_prompts(plan, preview=True)
        self.assertIn("第2页1张横图", board["prompt"])
        one, two = slide_prompts.compile_prompts(plan)
        self.assertNotIn("替代图", one["prompt"])
        repair, = slide_prompts.compile_prompts(plan, repair_tiles={"s2":{"fix":"核对字阶"}})
        for entry in (board, two, repair):
            self.assertIn("1张横图", entry["prompt"])
            self.assertNotIn("非公开说明", entry["prompt"])
            self.assertNotIn("private.src", entry["prompt"])
            self.assertNotIn("script", entry["prompt"])
        self.assertEqual(two["prompt"].split("\n", 1)[1], "案例 2\n课堂示例")
        plan = self.plan(None)
        file = self.write("plan.json", plan)
        with self.assertRaisesRegex(ValueError, "clean"):
            slide_references.seed_request(file, "s2", self.photo, "standard")
        with self.assertRaisesRegex(ValueError, "standard"):
            slide_references.seed_request(file, "s2", self.base, "local-only")
        self.photo.write_bytes(b"not the original")
        with self.assertRaisesRegex(ValueError, "changed"):
            slide_prompts.compile_prompts(plan)

    def test_skip_preview_cannot_send_composited_slide(self):
        plan = self.write("plan.json", self.plan(None))
        folder = self.root / "placed"
        ra.compose(self.slides, self.base, self.recipe, folder)
        def request(path):
            return slide_references.seed_request(plan, "s1", path, "standard")
        with self.assertRaisesRegex(ValueError, "clean"):
            request(folder / "slide.png")
        self.assertEqual(request(folder / "placement.json")["referenced_image_paths"], [str(self.base)])
        self.base.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "asset_base"):
            request(folder / "placement.json")

    def test_placement_and_tampering(self):
        folder = self.root / "placed"
        ra.compose(self.slides, self.base, self.recipe, folder)
        proof = json.loads((folder / "placement.json").read_bytes())
        ra.verify_pixels(self.slides, proof, proof["path"])
        with Image.open(proof["path"]) as frame:
            self.assertEqual(frame.getpixel((40,40)), (255,165,0,255))
            self.assertNotEqual(frame.getpixel((39,40)), frame.getpixel((40,40)))
        proof["asset_boxes"]["field"][0] += 1
        with self.assertRaisesRegex(ValueError, "placement"):
            ra.verify_pixels(self.slides, proof, proof["path"])
        self.base.write_bytes(b"stale")
        with self.assertRaisesRegex(ValueError, "asset_base"):
            ra.verify_pixels(self.slides, proof, proof["path"])

    def test_malformed_or_missing_originals(self):
        for boxes in ({}, {"other":[1,1,80,45]}, {"field":[20,10,640,360]}, {"field":[0,0,1,1]}):
            with self.subTest(boxes=boxes), self.assertRaises(ValueError):
                ra.assemble(self.slides, self.base, dict(id="s2",asset_boxes=boxes))
        self.slides[1]["real_assets"].append(dict(self.item, id="other"))
        self.recipe["asset_boxes"]["other"] = [100,40,160,90]
        with self.assertRaisesRegex(ValueError, "overlap"):
            ra.assemble(self.slides, self.base, self.recipe)
        self.item.pop("credit")
        with self.assertRaisesRegex(ValueError, "credit"):
            self.plan()

    def test_single_preview_and_seed_are_separate(self):
        self.deck["preview_format"] = "single"
        plan = self.plan()
        folder = self.root / "single"
        ra.compose(self.slides, self.base, self.recipe, folder)
        proof = json.loads((folder / "placement.json").read_bytes())
        proof.update(id="A", image=proof["path"])
        clean = ra.preview_base(self.slides, plan["preview"], proof, proof["image"])
        self.assertEqual(clean["sha256"], rt.sha256(self.base))
        with self.assertRaisesRegex(ValueError, "clean base"):
            ra.assemble(self.slides, proof["image"], self.recipe)

    def test_no_originals_leave_ordinary_pages_alone(self):
        self.slides[1].pop("real_assets")
        self.assertFalse(ra.prompt(self.slides[1]))
        self.assertFalse(ra.board_prompt(self.deck, self.plan()["preview"]))
        self.assertIsNone(ra.preview_base(self.slides, self.plan()["preview"], {}, None))
        self.assertNotIn("替代图", slide_prompts.compile_prompts(self.plan(), preview=True)[0]["prompt"])

    def test_selected_board_only_sends_clean_artwork(self):
        plan = self.plan()
        prompt, = slide_prompts.export(plan, self.root / "prompts", preview=True)
        # Nonblank synthetic artwork; photo is inserted only in the local review copy.
        with Image.open(self.base) as bg:
            bg.paste("navy", (40,110,80,180))
            bg.paste("green", (360,100,410,125))
            bg.save(self.base)
        tiles = [dict(id="s1", box=[16,80,288,162]),dict(self.recipe, box=[336,80,288,162])]
        folder = self.root / "board"
        ra.compose(self.slides, self.base, dict(preview_tiles=tiles), folder)
        choice = json.loads((folder / "placement.json").read_bytes())
        choice.update(id="A", hard_gate="passed", prompt_file=prompt["prompt_file"],
                      prompt_sha256=prompt["prompt_sha256"], preview_review=dict(board_sha256=choice["sha256"],
                      tiles=[dict(id="s1",family="text",issues=[]),dict(id="s2",family="scene",issues=[])]))
        options = self.write("options.json",dict(layout_plan=plan, selected_id="A", selected_reason="指定",
                             generation_provenance=dict(data_handling="standard"), candidates=[choice]))
        out = self.root / "production"
        slide_prompts.export(plan, out, style_options=options, reference_mode="paired")
        payload = slide_references.request(out / "index.json", "s2")
        crop, board = payload["referenced_image_paths"]
        self.assertEqual(board, str(self.base))
        self.assertIn("1张横图", payload["prompt"])
        with Image.open(crop) as frame, Image.open(choice["image"]) as full:
            self.assertNotEqual(frame.getpixel((100,80)), full.getpixel((436,160)))
        choice.pop("asset_base")
        with self.assertRaisesRegex(ValueError, "asset_base"):
            vd.check_preview_board(plan, choice, Path(choice["image"]), Path(choice["prompt_file"]))

    def test_actual_page_order_group_and_hidden_picture(self):
        deck = Presentation()
        deck.slide_width, deck.slide_height = Inches(16), Inches(9)
        first, second = [deck.slides.add_slide(deck.slide_layouts[6]) for _ in range(2)]
        group = first.shapes.add_group_shape()
        pic = group.shapes.add_picture(str(self.photo), Inches(1), Inches(1), width=Inches(4))
        pic.crop_left = .05
        pic.rotation = 2
        ids = deck.slides._sldIdLst
        ids.insert(0, ids[1])
        path = self.root / "probe.pptx"

        def check(pages):
            deck.save(path)
            report = result()
            info = vd.pptx_info(path, report, "revised_pptx", False, None, None, None, .9)
            vd.check_original_pictures(info, pages, "test", report)
            return report

        report = check(self.slides)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["metrics"]["test_original_pictures"], 1)
        self.assertIn("missing independent", str(check([dict(self.slides[1],page=1)])["errors"]))
        group._element.nvGrpSpPr.cNvPr.set("hidden", "1")
        self.assertIn("missing independent", str(check(self.slides)["errors"]))

    def test_native_notes_and_revisions_keep_bindings(self):
        deck = Presentation()
        for _ in range(2):
            deck.slides.add_slide(deck.slide_layouts[6])
        path = self.root / "missing.pptx"
        deck.save(path)
        info = vd.pptx_info(path, result(), "revised_pptx", False, None, None, None, .9)
        def errors(revision=None):
            report = result()
            label = "revised_pptx" if revision else "ppt_notes_pptx"
            vd.check_derived_pictures(info, info, self.slides, label, report, revision)
            return str(report["errors"])
        self.assertIn("missing independent", errors())
        for record in ({}, {"real_asset_pages": []}):
            self.assertIn("missing independent", errors((record, {1:(1,), 2:(2,)})))
        self.assertIn("final page order", errors(({}, {1:(2,), 2:(1,)})))
        for slide in info.slides:
            slide.full_slide_pictures = ["whole-slide.png"]
        self.assertEqual(errors(), "[]")
