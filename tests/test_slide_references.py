"""Offline checks for drawing from the selected original, not the reflowed preview."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layout_plan
import slide_prompts
import slide_references
from local_runtime import sha256


class SlideReferenceTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        roles = ("cover", "table", "case", "table", "chart", "case", "chart", "closing")
        self.slides = [
            dict(page=i, id=f"s{i}", title=f"标题 {i}", purpose="比较", body_copy=[f"成本 {i}.00"],
                 footer="示例", layout=dict(id=role, focus="成本", reason="比较", composition="内部说明"))
            for i, role in enumerate(roles, 1)]
        deck = dict(schema_version=1, slides=self.slides, preview_ids=["s1", "s2", "s3", "s6", "s7", "s8"])
        outline = self.root / "outline.json"
        outline.write_text(json.dumps(deck), encoding="utf-8")
        self.plan = layout_plan.from_file(outline, "balanced", "s2")
        self.options = dict(schema_version=1, layout_plan=self.plan, comparison_content_id="s2",
                            generation_provenance=dict(data_handling="standard", backend="builtin-imagegen"),
                            selected_id="B", selected_reason="用户选择", candidates=[self.board(k) for k in "AB"])

    def board(self, style):
        folder = self.root / style
        entry, = slide_prompts.export(self.plan, folder, preview=True, style=style)
        preview, original = folder / "preview.png", folder / "original.png"
        board = Image.new("RGB", (960, 540), "white")
        raw = Image.new("RGB", (960, 540), "white")
        tiles, boxes = [], {}
        for i, sid in enumerate(entry["page_ids"]):
            x, y = 16 + 320 * (i % 3), 60 + 220 * (i // 3)
            tile = Image.new("RGB", (288, 162), (20 * i, ord(style), 100))
            ImageDraw.Draw(tile).rectangle((8, 8, 60, 50), fill="white")
            path = folder / f"{sid}.png"
            tile.save(path)
            board.paste(tile, (x, y))
            tiles.append(dict(id=sid, box=[x, y, 288, 162], path=str(path), sha256=sha256(path)))
            # The raw artwork has different bounds, aspect and pixels from the verified board.
            boxes[sid] = [x + 3, y - 2, 290, 170]
            ImageDraw.Draw(raw).rectangle((x + 3, y - 2, x + 292, y + 167), fill=(ord(style), 20 * i, 200))
            ImageDraw.Draw(raw).rectangle((x + 10, y + 10, x + 80, y + 40), fill="black")
        board.save(preview)
        raw.save(original)
        return dict(id=style, hard_gate="passed", parameters=dict(style=style), score=90,
                    image=str(preview), sha256=sha256(preview), width=960, height=540, preview_tiles=tiles,
                    preview_review=dict(board_sha256=sha256(preview), tiles=[
                        dict(id=t["id"], family=kind, issues=[]) for t, kind in
                        zip(tiles, ("scene", "table", "columns", "flow", "chart", "focus"))]),
                    prompt_file=entry["prompt_file"], prompt_sha256=entry["prompt_sha256"],
                    original_source=str(original), original_sha256=sha256(original), original_boxes=boxes)

    def export(self, **kwargs):
        options = self.root / "style-options.json"
        options.write_text(json.dumps(self.options), encoding="utf-8")
        output = Path(tempfile.mkdtemp(dir=self.root)) / "prompts"
        slide_prompts.export(self.plan, output, style_options=options, **kwargs)
        self.index = output / "index.json"
        return json.loads((output / "index.json").read_text(encoding="utf-8"))["pages"]

    def test_body_never_inherits_custom_cover_or_outro(self):
        pages=self.plan["pages"]
        self.slides[0]["prompt_role"]="cover"
        self.slides[-1]["prompt_role"]="closing"
        for item in (pages[0],pages[3],pages[-1]):
            item["layout_id"]="journey"
        self.slides[3]["visual_type"]="table"
        frames={"s1","s2","s6","s8"}
        anchor=slide_references.anchor_for
        self.assertEqual(anchor(pages[3],self.plan,frames,{},self.slides),"s2")
        self.assertEqual(anchor(pages[3],self.plan,frames,{}),"s1")  # archived indexes
        self.assertEqual(anchor(pages[3],self.plan,frames,{"s4":"s6"},self.slides),"s6")
        with self.assertRaisesRegex(ValueError,"anchor"):
            anchor(pages[3],self.plan,{"s1","s8"},{},self.slides)

    def test_original_pixels_and_page_copy(self):
        pages = self.export()
        candidate = self.options["candidates"][1]
        self.assertEqual([p["id"] for p in pages], [s["id"] for s in self.slides])
        with Image.open(candidate["original_source"]) as original:
            for page, slide in zip(pages, self.slides):
                sid = slide["id"]
                anchor = {"s4": "s2", "s5": "s7"}.get(sid, sid)
                with self.subTest(page=sid):
                    self.assertEqual(page["anchor_id"], anchor)
                    self.assertEqual(page["route"], "redraw" if sid == anchor else "adapt")
                    ref, = page["references"]
                    self.assertEqual(ref["role"], "source" if sid == anchor else "style")
                    self.assertEqual(ref["sha256"], sha256(Path(ref["path"])))
                    x, y, w, h = candidate["original_boxes"][anchor]
                    with Image.open(ref["path"]) as frame:
                        self.assertEqual(frame.size, (w, h))
                        self.assertEqual(frame.convert("RGB").tobytes(), original.crop((x, y, x+w, y+h)).tobytes())
                    prompt = Path(page["prompt_file"]).read_text(encoding="utf-8")
                    self.assertEqual(prompt.split("\n", 1)[1], slide_prompts.screen_copy(slide))

    def test_paired_only_adds_style_board_for_matching_page(self):
        pages = self.export(reference_mode="paired")
        source, style = pages[5]["references"]
        self.assertEqual((source["role"], style["role"]), ("source", "style"))
        self.assertEqual(style["sha256"], self.options["candidates"][1]["original_sha256"])
        self.assertEqual(sha256(Path(style["path"])), style["sha256"])
        self.assertEqual([r["role"] for r in pages[3]["references"]], ["style"])

    def test_reject_unsafe_or_unbound_input(self):
        chosen = self.options["candidates"][1]
        for obj, key, value in [(self.options, "selected_id", None),
                                (self.options["generation_provenance"], "data_handling", "local-only"),
                                (chosen, "hard_gate", "failed"),
                                (chosen, "original_boxes", {k: v for k, v in chosen["original_boxes"].items() if k != "s6"})]:
            with self.subTest(field=key):
                original = obj[key]
                obj[key] = value
                with self.assertRaises(ValueError):
                    self.export()
                obj[key] = original
        Path(chosen["original_source"]).write_bytes(Path(chosen["image"]).read_bytes())
        with self.assertRaises(ValueError):
            self.export()

    def test_no_reference_mode_for_boards_or_text_handouts(self):
        for flag in ("preview", "handout_only"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                self.export(**{flag: True})

    def test_explicit_preview_selection_and_geometry(self):
        chosen = self.options["candidates"][1]
        chosen["reference_basis"] = "approved-preview"
        page = self.export(reference_mode="paired")[5]
        self.assertEqual(page["references"][1]["sha256"], chosen["sha256"])
        with Image.open(page["references"][0]["path"]) as tile:
            self.assertEqual(tile.size, (288, 162))
        chosen["height"] += 1
        with self.assertRaises(ValueError):
            self.export()

    def test_recheck_request_and_anchor(self):
        pages = self.export(reference_mode="paired", anchors=["s4=s6"])
        self.assertEqual(pages[3]["anchor_id"], "s6")
        payload = slide_references.request(self.index, "s4")
        self.assertEqual(payload["referenced_image_paths"], [pages[5]["references"][0]["path"]])
        self.assertTrue(payload["prompt"].endswith(slide_prompts.screen_copy(self.slides[3])))
        with self.assertRaises(ValueError):
            self.export(anchors=["s6=s1"])
        Path(pages[3]["references"][0]["path"]).write_bytes(b"new design")
        with self.assertRaises(ValueError):
            slide_references.request(self.index, "s4")

    def refresh(self, **settings):
        path = Path(self.plan["outline"]["path"])
        deck = json.loads(path.read_bytes())
        deck["slides"][3].update(settings)
        path.write_text(json.dumps(deck), encoding="utf-8")
        self.plan = layout_plan.from_file(path, "airy", "s2")
        self.options["layout_plan"] = self.plan

    def test_subject_continuity_is_explicit(self):
        self.refresh(reference_kind="subject", visual_cue="表现同一盏灯收纳前后的区别")
        with self.assertRaises(ValueError):
            self.export()
        pages = self.export(anchors=["s4=s1"], reference_mode="paired")
        page = pages[3]
        self.assertEqual((page["route"], page["anchor_id"]), ("continuity", "s1"))
        self.assertEqual([r["role"] for r in page["references"]], ["subject"])
        req = slide_references.request(self.index, "s4")
        header, copy = req["prompt"].split("\n", 1)
        self.assertIn("表现同一盏灯收纳前后的区别", header)
        self.assertEqual(copy, slide_prompts.screen_copy(self.slides[3]))

    def test_rich_adaptation_and_seed_preserve_copy_and_selected_redraw(self):
        outline = Path(self.plan["outline"]["path"])
        deck = dict(json.loads(outline.read_bytes()), scene="course")
        outline.write_text(json.dumps(deck), encoding="utf-8")
        self.plan = layout_plan.from_file(outline, sample_id="s2")
        self.options.update(layout_plan=self.plan, candidates=[self.board(k) for k in "CD"], selected_id="C")
        self.export(reference_mode="paired")
        cue = slide_prompts.type_direction(self.plan, deck, self.slides[3])
        self.assertTrue(cue)
        for sid in ("s2", "s4"):
            payload = slide_references.request(self.index, sid)
            header, body = payload["prompt"].split("\n", 1)
            self.assertEqual(cue in header, sid == "s4")
            self.assertEqual(body, slide_prompts.screen_copy(self.slides[int(sid[1:])-1]))
        path = self.root / "no-board.json"
        path.write_text(json.dumps(layout_plan.from_file(outline)), encoding="utf-8")
        seed = Path(self.options["candidates"][0]["preview_tiles"][1]["path"])
        req = slide_references.seed_request(path, "s4", seed, "standard")
        self.assertIn(cue, req["prompt"].splitlines()[0])

    def test_old_bound_plan_does_not_change_reference_payload(self):
        outline = Path(self.plan["outline"]["path"])
        deck = dict(json.loads(outline.read_bytes()), scene="course")
        outline.write_text(json.dumps(deck), encoding="utf-8")
        old = layout_plan.from_file(outline, "balanced", "s2")
        cue = slide_prompts.type_direction(old, deck, self.slides[3])
        old.pop("design_mode")
        old.pop("density")
        old.pop("scene")
        self.plan = old
        self.options["layout_plan"] = old
        self.export()
        payload = slide_references.request(self.index, "s4")
        self.assertNotIn(cue, payload["prompt"])
        self.assertTrue(payload["prompt"].startswith(slide_references.ADAPT + "，只呈现以下原文："))

    def test_rich_references_replay_previous_policy_without_changing_copy(self):
        from unittest.mock import patch
        outline = Path(self.plan["outline"]["path"])
        deck = dict(json.loads(outline.read_bytes()), scene="course")
        outline.write_text(json.dumps(deck), encoding="utf-8")
        self.plan = layout_plan.from_file(outline, sample_id="s2")
        self.options.update(layout_plan=self.plan, candidates=[self.board(k) for k in "CD"], selected_id="C")
        bind = slide_references.bind
        with patch.object(slide_references, "bind", side_effect=lambda *a: bind(*a, policy=2)):
            self.export()
        old = self.index
        self.export()
        for sid in ("s2", "s4"):
            past = slide_references.request(old, sid)["prompt"].split("\n", 1)
            current = slide_references.request(self.index, sid)["prompt"].split("\n", 1)
            self.assertEqual(past[1], current[1])
            self.assertEqual(past[0] == current[0], sid == "s2")

    def test_academic_comparison_respects_actual_selection_and_replays_policy_three(self):
        from unittest.mock import patch
        outline = Path(self.plan["outline"]["path"])
        rows = ["范围 | 覆盖率 | 出处 | 证据", "全选 | 8/9 | 27 页 | 解释", "撤下一讲 | 8/9 | 48 页 | 标注"]
        s = self.slides[1]
        s.update(table_text=rows, body_copy=[], footer="覆盖率不是准确率",
                 visual_cue="用旧布局分列", layout=dict(s["layout"], id="comparison"))
        for mode in ("single", "board"):
            with self.subTest(mode=mode):
                deck = dict(schema_version=1, slides=self.slides, scene="course", preview_format=mode)
                outline.write_text(json.dumps(deck))
                self.plan = layout_plan.from_file(outline, sample_id="s2")
                if mode == "board":
                    candidate = self.board("M")
                else:
                    tile = self.options["candidates"][0]["preview_tiles"][1]
                    entry, = slide_prompts.export(self.plan, self.root/"single", preview=True)
                    candidate = dict(id="S", hard_gate="passed", image=tile["path"], sha256=tile["sha256"],
                                     original_source=tile["path"], original_sha256=tile["sha256"],
                                     width=288, height=162, prompt_file=entry["prompt_file"],
                                     prompt_sha256=entry["prompt_sha256"])
                self.options.update(layout_plan=self.plan, candidates=[candidate], selected_id=candidate["id"])
                bind = slide_references.bind
                with patch.object(slide_references, "bind", side_effect=lambda *a: bind(*a, policy=3)):
                    self.export()
                old = self.index
                self.export()
                prior = slide_references.request(old, "s2")
                current = slide_references.request(self.index, "s2")
                self.assertIn(s["visual_cue"], prior["prompt"])
                header, copy = current["prompt"].split("\n", 1)
                self.assertNotIn(s["visual_cue"], header)
                self.assertNotIn("只用原表", header)
                self.assertEqual(copy, slide_prompts.screen_copy(s))
                self.assertEqual(copy.count("8/9"), 2)
                self.assertEqual(sha256(Path(prior["referenced_image_paths"][0])),
                                 sha256(Path(current["referenced_image_paths"][0])))

    def test_seed_requires_no_board_and_remote_permission(self):
        path = self.root / "seed-plan.json"
        seed = Path(self.options["candidates"][0]["preview_tiles"][0]["path"])
        path.write_text(json.dumps(self.plan), encoding="utf-8")
        with self.assertRaises(ValueError):
            slide_references.seed_request(path, "s4", seed, "standard")
        self.refresh(reference_kind="subject")
        outline = Path(self.plan["outline"]["path"])
        plan = layout_plan.from_file(outline, "airy", None)
        path.write_text(json.dumps(plan), encoding="utf-8")
        for privacy in (None, "local-only"):
            with self.assertRaises(ValueError):
                slide_references.seed_request(path, "s4", seed, privacy)
        req = slide_references.seed_request(path, "s4", seed, "standard")
        self.assertEqual(req["referenced_image_paths"], [str(seed)])
        self.assertTrue(req["prompt"].endswith(slide_prompts.screen_copy(self.slides[3])))

    def test_visual_intent_is_separate_from_copy(self):
        self.refresh(table_text=["来源   样本数", "北京   531"])
        table = slide_prompts.compile_prompts(self.plan)[3]["prompt"]
        self.refresh(chart_text=["北京   531"])
        both = slide_prompts.compile_prompts(self.plan)[3]["prompt"]
        self.assertNotEqual(table.splitlines()[0], both.splitlines()[0])
        self.refresh(visual_cue="这是构图建议\n额外一行")
        with self.assertRaises(ValueError):
            slide_prompts.compile_prompts(self.plan)


if __name__ == "__main__":
    unittest.main()
