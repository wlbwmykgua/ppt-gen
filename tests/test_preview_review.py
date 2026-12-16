"""Check review-driven selection against observed layouts, never inferred from titles."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layout_plan
import preview_review
import slide_prompts


class PreviewReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outline = Path(tmp.name) / "outline.json"
        self.ids = ["s1", "s2", "s4", "s5", "s6", "s7"]
        slides = [dict(id=f"s{n}", page=n, title=f"题目 {n}", body_copy=[f"数据 {n}.50"],
                       purpose="内部解读", footer="仅为假设",
                       layout=dict(id=f"task{n}", reason="内部", focus="内部", composition="内部构图"))
                  for n in range(1, 8)]
        slides[3]["preview_cue"] = "分清目标与约束"
        self.deck = dict(schema_version=1, scene="course", slides=slides, preview_ids=self.ids)
        self.plan = self.compile()
        self.tiles = [dict(id=s, family=f, issues=[]) for s, f in
                      zip(self.ids, ("scene", "columns", "formula", "table", "flow", "band"))]
        self.review = dict(board_sha256="a"*64, tiles=self.tiles)
        self.candidate = dict(sha256="a"*64, preview_review=self.review)

    def compile(self):
        self.outline.write_text(json.dumps(self.deck))
        return layout_plan.from_file(self.outline, sample_id="s4")

    def targets(self):
        return preview_review.repair_ids(self.plan, self.candidate)

    def test_skip_and_repair_only_defects(self):
        self.assertEqual(self.targets(), [])
        self.tiles[2].update(family="columns", issues=["copy", "type"], fix="让目标函数独立可读")
        self.assertEqual(self.targets(), ["s4"])
        one, = preview_review.repair_prompts(self.plan, self.candidate, context="中文课堂", style="印刷期刊")
        self.assertEqual((one["page"], one["id"]), (4, "s4"))
        self.assertEqual(one["prompt"].split("\n", 1)[1], slide_prompts.screen_copy(self.deck["slides"][3]))
        self.assertNotIn("内部", one["prompt"])
        self.assertIn(self.tiles[2]["fix"], one["prompt"].splitlines()[0])
        self.tiles[2]["fix"] = "换一种方式\n泄漏备注"
        with self.assertRaises(ValueError):
            preview_review.repair_prompts(self.plan, self.candidate, context="课堂", style="期刊")

    def test_same_silhouette_despite_different_page_roles(self):
        for t in self.tiles[:5]:
            t["family"] = "side-art"
        self.assertEqual(len(self.targets()), 3)
        self.tiles[1]["issues"] = ["data"]
        self.assertIn("s2", self.targets())
        self.review["repeat_reason"] = "用户要求沿用同一组图文并排版式"
        self.assertEqual(self.targets(), ["s2"])

    def test_alternating_and_short_decks(self):
        for t, family in zip(self.tiles, ["columns", "table"] * 3):
            t["family"] = family
        self.assertEqual(len(self.targets()), 2)
        self.deck["slides"] = self.deck["slides"][:2]
        self.deck.pop("preview_ids")
        self.outline.write_text(json.dumps(self.deck))
        self.plan = layout_plan.from_file(self.outline, sample_id="s2")
        del self.tiles[2:]
        self.assertEqual(self.targets(), [])
        self.tiles[1]["family"] = "columns"
        self.assertEqual(len(self.targets()), 1)

    def test_hash_and_completeness(self):
        self.tiles.reverse()
        with self.assertRaises(ValueError):
            self.targets()
        self.tiles.reverse()
        self.candidate["sha256"] = "b"*64
        with self.assertRaises(ValueError):
            self.targets()
        self.candidate["sha256"] = self.review["board_sha256"]
        del self.tiles[2]["issues"]
        with self.assertRaises(ValueError):
            self.targets()

    def test_regroup_simple_table_keeps_headers_values_and_footer(self):
        row = self.deck["slides"][1]
        row["table_text"] = ["Task | Cost (USD) | Gain", "Notes | 0.8 | +0.1", "Debug | 0.3 | +0.6"]
        self.tiles[1].update(issues=["art"], group_rows=True, fix="任务分别写在两封信里")

        def retry():
            entry, = preview_review.repair_prompts(self.compile(), self.candidate, context="课堂", style="黏土")
            return entry["prompt"].split("\n", 1)[1]

        copy = retry()
        self.assertIn("Task  Notes\nCost (USD)  0.8\nGain  +0.1", copy)
        self.assertIn("Task  Debug\nCost (USD)  0.3\nGain  +0.6", copy)
        self.assertTrue(copy.endswith(row["footer"]))
        row["table_text"][-1] = "Debug | 0.3"
        with self.assertRaises(ValueError):
            retry()

    def test_current_board_uses_page_number_and_only_reviewed_cue(self):
        board, = slide_prompts.compile_prompts(self.plan, preview=True)
        line = board["prompt"].splitlines()[3]
        self.assertTrue(line.startswith("04 "))
        self.assertIn(self.deck["slides"][3]["preview_cue"], line)
        self.assertNotIn("内部构图", board["prompt"])
        self.assertNotIn("数据 3.50", board["prompt"])
        self.deck["fixed_design"] = True
        self.assertEqual(self.compile()["schema_version"], 4)
        self.deck["fixed_design"] = False
        self.deck["reconstruction"] = True
        self.assertEqual(self.compile()["schema_version"], 4)
        self.deck["reconstruction"] = False
        self.deck["preview_format"] = "single"
        self.deck.pop("preview_ids")
        self.assertEqual(self.compile()["schema_version"], 4)
