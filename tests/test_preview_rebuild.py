"""Isolated preview tile replacement tests; no image backend or live deck."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layout_plan
import slide_prompts
import slide_references
from local_runtime import sha256
from preview_rebuild import _paper_ink, normalize, rebuild
from validate_delivery import check_preview_board


class RebuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.out = self.root / "new"
        slides = [dict(page=i, id=f"s{i}", title=f"标题 {i}", purpose="对照", body_copy=["证据"],
                       footer="", layout=dict(id="case", focus="增益", reason="分析", composition="对读"))
                  for i in range(1, 8)]
        deck = dict(schema_version=1, slides=slides, preview_ids=["s1","s2","s4","s5","s6","s7"])
        outline = self.root / "outline.json"
        outline.write_text(json.dumps(deck), encoding="utf-8")
        self.plan = layout_plan.from_file(outline, sample_id="s4")
        entry, = slide_prompts.export(self.plan, self.root / "prompts", preview=True, style="浅色")
        board = Image.new("RGB", (960, 540), "#fdfdfd")
        tiles = []
        for i, sid in enumerate(entry["page_ids"]):
            x, y = 12 + 320 * (i % 3), 60 + 220 * (i // 3)
            path = self.root / f"{sid}.png"
            # s4 deliberately duplicates s2: this must be repairable before final QA.
            tile = Image.new("RGB", (288, 162), (30, 20 if i == 2 else 20*i, 70))
            tile.paste("white", (5, 5, 35, 35))
            tile.save(path)
            board.paste(tile, (x, y))
            tiles.append(dict(id=sid, box=[x, y, 288, 162], path=str(path), sha256=sha256(path)))
        path = self.root / "board.png"
        board.save(path)
        self.c = dict(id="B", width=960, height=540, image=str(path), sha256=sha256(path),
                      prompt_file=entry["prompt_file"], prompt_sha256=entry["prompt_sha256"],
                      preview_tiles=tiles, parameters=dict(style="浅色"), score=90, hard_gate="passed",
                      review="rejected", preview_review={})
        self.art = self.root / "replacement.png"
        tile = Image.new("RGB", (288, 162), "gold")
        tile.paste("blue", (4, 5, 40, 80))
        tile.save(self.art)

    def test_replace_by_page_id_preserves_every_other_pixel(self):
        before = copy.deepcopy(self.c)
        result = rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        self.assertEqual(before, self.c)
        self.assertEqual(result["hard_gate"], "pending")
        self.assertFalse({"score", "preview_review", "review"} & result.keys())
        self.assertEqual(result["parameters"], before["parameters"])
        check_preview_board(self.plan, result, Path(result["image"]), Path(result["prompt_file"]), pending=True)
        frames, image, digest = slide_references.artwork(result, self.plan["preview"])
        self.assertEqual((image, digest), (result["image"], result["sha256"]))
        with Image.open(before["image"]) as original, Image.open(image) as actual, Image.open(self.art) as new:
            original.paste(new, tuple(before["preview_tiles"][2]["box"][:2]))
            self.assertEqual(original.convert("RGBA").tobytes(), actual.convert("RGBA").tobytes())
            self.assertEqual(frames["s4"].tobytes(), new.convert("RGBA").tobytes())
        step, = result["rebuild_history"]
        self.assertEqual(step["replaced_ids"], ["s4"])
        self.assertEqual(step["replacements"][0]["sha256"], sha256(self.art))
        self.assertEqual(step["sha256"], sha256(Path(before["image"])))
        with self.assertRaises(FileExistsError):
            rebuild(self.plan, self.c, {"s4": self.art}, self.out)

    def test_small_ratio_drift_is_padded_bad_input_does_not_publish(self):
        for replacements in ({}, {"s3": self.art}):
            with self.assertRaises(ValueError):
                rebuild(self.plan, self.c, replacements, self.out)
        self.art.write_bytes(b"broken")
        with self.assertRaises(OSError):
            rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        Image.new("RGB", (400, 300)).save(self.art)
        with self.assertRaises(ValueError):
            rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        self.assertFalse(self.out.exists())
        near = Image.new("RGB", (284, 162), "green")
        near.paste("red", (0, 5, 284, 15))
        near.save(self.art)
        result = rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        with Image.open(result["preview_tiles"][2]["path"]) as frame:
            self.assertEqual(frame.size, (288, 162))
            self.assertEqual(frame.crop((2, 0, 286, 162)).convert("RGB").tobytes(), near.tobytes())

    def test_bad_geometry_and_stale_input(self):
        for field, value in [("sha256", "0"*64), ("prompt_sha256", "0"*64), ("height", 42),
                             ("preview_tiles", self.c["preview_tiles"][::-1])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                rebuild(self.plan, dict(self.c, **{field: value}), {"s4": self.art}, self.out)
        self.c["preview_tiles"][0]["sha256"] = "0"*64
        with self.assertRaises(ValueError):
            rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        self.assertFalse(self.out.exists())

    def raw(self):
        c = copy.deepcopy(self.c)
        c["original_boxes"] = {t["id"]: [*t["box"][:2], 287, 163] for t in c.pop("preview_tiles")}
        return c

    def test_measured_board_keeps_all_pixels_and_needs_fresh_review(self):
        import preview_review
        raw = self.raw()
        raw["preview_review"] = {"board_sha256": raw["sha256"]}
        file = self.root / "options.json"
        file.write_text(json.dumps(dict(layout_plan=self.plan, candidates=[raw])))
        self.assertIsNone(preview_review.run(file, "B", output=self.out, normalize=True))
        result, = json.loads((self.out/"style-options.json").read_bytes())["candidates"]
        self.assertEqual(result["hard_gate"], "pending")
        self.assertFalse({"score", "review", "preview_review"} & result.keys())
        self.assertEqual(result["original_sha256"], self.c["sha256"])
        frames, _, _ = slide_references.artwork(result, self.plan["preview"])
        self.assertEqual(list(frames), ["s1","s2","s4","s5","s6","s7"])
        for t in result["preview_tiles"]:
            w, h = t["box"][2:]
            self.assertEqual(w*9, h*16)
            x,y = (w-287)//2, (h-163)//2
            with Image.open(t["path"]) as im:
                region = im.convert("RGBA").crop((x,y,x+287,y+163))
                self.assertEqual(region.tobytes(), frames[t["id"]].tobytes())
        self.assertEqual(Path(result["preview_tiles"][2]["path"]).name, "04.png")
        with self.assertRaises(ValueError):
            normalize(self.plan, result, self.root/"repeat")

    def test_complete_redraw_binds_high_resolution_art_and_rethemes_only_the_margins(self):
        c = normalize(self.plan, self.raw(), self.root/"padded")
        c["parameters"] = dict(name="账页", type="宋体", palette=["#64102B", "#FFF7DD", "#BB8040"])
        before = copy.deepcopy(c)
        images = {}
        for i, sid in enumerate(self.plan["preview"]["page_ids"]):
            path = images[sid] = self.root / f"redrawn-{sid}.png"
            Image.new("RGB", (1120, 630), (21*i, 63, 49)).save(path)
        result = rebuild(self.plan, c, images, self.out)
        self.assertEqual(before, c)
        self.assertEqual(result["hard_gate"], "pending")
        check_preview_board(self.plan, result, Path(result["image"]), Path(result["prompt_file"]), pending=True)
        frames, _, _ = slide_references.artwork(result, self.plan["preview"])
        paper, ink = _paper_ink(c["parameters"])
        self.assertEqual(ink, (100, 16, 43))
        with Image.open(result["image"]) as proof:
            self.assertEqual(proof.getpixel((0, 0))[:3], paper)
            self.assertEqual(proof.width*9, proof.height*16)
        for i, tile in enumerate(result["preview_tiles"]):
            self.assertEqual(tile["box"][2:], [1024, 576])
            self.assertEqual(frames[tile["id"]].size, (1120, 630))
            with Image.open(tile["path"]) as im:
                self.assertEqual(im.getcolors(), [(1024*576, (21*i, 63, 49, 255))])

    def test_board_key_readable_with_incomplete_palette(self):
        for palette in (None, 1, ["杏黄"], ["#FFFFEB", "#FFFFFF"], ["#021116"]):
            bg, ink = _paper_ink({"palette": palette})
            self.assertGreater(min(bg), max(ink) + 100)

    def test_raw_board_must_be_fresh_non_overlapping_and_complete(self):
        c = self.raw()
        b = c["original_boxes"]
        for bad in [dict(c, sha256="x"), dict(c, prompt_sha256="x"),
                    {k: v for k, v in c.items() if k != "original_boxes"}, dict(c, original_boxes=None),
                    dict(c, original_boxes=dict(b,s4=b["s1"])), dict(c, original_boxes={}),
                    dict(c, original_boxes=dict(b,s4=[720,45,300,200])),
                    dict(c, original_boxes=dict(b,s4=[652,60,168,100]))]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                normalize(self.plan, bad, self.out)
        self.assertFalse(self.out.exists())

    def test_high_resolution_across_repairs_and_legacy_replay(self):
        raw = normalize(self.plan, self.raw(), self.root/"padded")
        spec = self.plan["preview"]
        first = rebuild(self.plan, raw, {"s4": self.art}, self.out)
        next_art = self.root/"large.png"
        Image.new("RGB", (1600, 900), "brown").save(next_art)
        final = rebuild(self.plan, first, {"s4": next_art}, self.root/"second")
        self.art.write_bytes(b"retired")
        frames, style, sha = slide_references.artwork(final, spec)
        self.assertEqual((style, sha), (final["image"], final["sha256"]))
        self.assertEqual(frames["s4"].size, (1600, 900))
        self.assertEqual(frames["s1"].size, (287, 163))
        archived = copy.deepcopy(final)
        for step in archived["rebuild_history"]:
            del step["frame_sources"]
        self.assertEqual(slide_references.artwork(archived,spec)[0]["s4"].size,
                         tuple(final["preview_tiles"][2]["box"][2:]))
        next_art.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            slide_references.artwork(final, spec)

    def test_wrong_outline_cannot_leave_a_partial_board(self):
        raw = self.raw()
        prompt = Path(raw["prompt_file"])
        prompt.write_text(prompt.read_text().replace("标题 1", "旧标题 1"))
        raw["prompt_sha256"] = sha256(prompt)
        with self.assertRaisesRegex(ValueError, "approved outline"):
            normalize(self.plan, raw, self.out)
        self.assertFalse(self.out.exists())

    def test_other_art_with_valid_hash_must_match_preview(self):
        result = rebuild(self.plan, self.c, {"s4": self.art}, self.out)
        wrong = result["preview_tiles"][0]
        result["rebuild_history"][0]["replacements"][0].update(path=wrong["path"], sha256=wrong["sha256"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            slide_references.artwork(result, self.plan["preview"])

    def test_short_board_has_no_placeholder_or_label_over_art(self):
        for n in (2, 3, 4, 5):
            deck = json.loads((self.root / "outline.json").read_bytes())
            deck.pop("preview_ids")
            deck["slides"] = deck["slides"][:n]
            outline = self.root / f"deck-{n}.json"
            outline.write_text(json.dumps(deck))
            plan = layout_plan.from_file(outline, sample_id="s2")
            prompt, = slide_prompts.export(plan, self.root / f"prompt{n}", preview=True)
            cols, rows, _ = layout_plan.grid(n)
            raw = Image.new("RGB", (cols*320, rows*190), "white")
            boxes = {}
            for i, sid in enumerate(plan["preview"]["page_ids"]):
                x, y = (i % cols)*320, (i // cols)*190
                boxes[sid] = [x, y, 299, 177]
                raw.paste((20*i, 70, 90), (x, y, x+299, y+177))
            image = self.root / f"short-{n}.png"
            raw.save(image)
            c = dict(self.raw(), image=str(image), sha256=sha256(image), original_boxes=boxes,
                     parameters=dict(name="课堂选样", palette=["#FCF9EF", "#034440"]),
                     prompt_file=prompt["prompt_file"], prompt_sha256=prompt["prompt_sha256"])
            proof = normalize(plan, c, self.root / f"board{n}")
            self.assertEqual(len(proof["preview_tiles"]), n)
            for tile in proof["preview_tiles"]:
                with Image.open(tile["path"]) as f:
                    self.assertEqual(len(f.getcolors()), 1)
