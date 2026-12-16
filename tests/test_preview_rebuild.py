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
from preview_rebuild import rebuild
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
