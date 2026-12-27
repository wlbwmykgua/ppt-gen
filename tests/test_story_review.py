import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from story_review import review


class RelationTests(unittest.TestCase):
    def test_visual_relation_is_advisory_and_uses_current_preview(self):
        page = {"id": "orders", "layout": {"id": "flow"}, "body_copy": ["对杯数求和。"]}
        self.assertIn("第1页(orders)", review([page])["warnings"][0])
        page["preview_role"] = "comparison"
        self.assertFalse(review([page])["warnings"])
        for body in ("两批人未逐一匹配", "Unpaired groups"):
            self.assertEqual(len(review([{"visual_type": "funnel", "title": body}])["warnings"]), 1)
        self.assertFalse(review([{"visual_type": "process", "title": "入组、回访、复购"}])["warnings"])


class StoryReviewTests(unittest.TestCase):
    def test_specialties_compose_without_changing_scene(self):
        deck = [{"title": "质量估计公式"}, {"story": {"role": "algorithm"}}]
        self.assertEqual(review(deck, "course", "论文答辩：实验结果")["checks"],
                         ["course", "research", "formula", "algorithm", "analysis", "defense"])
        for brief, check in (("产品路演", "pitch"), ("人物传记", "portrait"),
                             ("工作汇报", "work"), ("", "general")):
            self.assertEqual(review([], brief=brief)["checks"], [check])

    def test_order_uses_current_sequence_and_explicit_dependencies_only(self):
        first = {"id": "prune", "page": 6, "story": {"requires": ["支配", "代数"]}}
        second = {"id": "front", "page": 3, "story": {"introduces": ["支配"]}}
        warning, = review([first, second])["warnings"]
        self.assertIn("第1页(prune)", warning)
        self.assertIn("第2页(front)", warning)
        self.assertFalse(review([second, first])["warnings"])

    def test_course_can_also_require_denominator_and_formula_checks(self):
        deck = [{"title":"120 份问卷"}, {"body_copy":["900 ÷ 9 = 100 杯"]}]
        self.assertEqual(review(deck,"course")["checks"],["course","formula","analysis"])
        self.assertEqual(review([{"title":"2026-12-17"}],"course")["checks"],["course"])

    def test_changed_conditions_are_not_automatic_errors(self):
        deck = [{"story": {"case_id": "A", "conditions": s}} for s in ("1美元", "0.5美元")]
        result = review(deck)
        self.assertFalse(result["errors"])
        self.assertEqual(len(result["warnings"]), 1)
        for slide in deck:
            slide["body_copy"] = [slide["story"]["conditions"]]
        self.assertFalse(review(deck)["warnings"])
        deck[0]["body_copy"] = ["11美元"]
        self.assertEqual(len(review(deck)["warnings"]), 1)

    def test_rhythm_is_advisory_not_a_quota(self):
        deck = [{"title": f"问题{i}？", "story": {"role": "definition"}} for i in range(6)]
        before = copy.deepcopy(deck)
        result = review(deck)
        self.assertEqual(len(result["warnings"]), 2)
        self.assertFalse(result["errors"])
        self.assertEqual(before, deck)
        deck.insert(3, {"title": "课堂互动？", "story": {"role": "quiz"}})
        self.assertFalse(review(deck)["warnings"])

    def test_bad_metadata_has_diagnostics_but_optional_fields_stay_optional(self):
        self.assertFalse(review([{}, {"story": {"introduces": []}}])["errors"])
        for item in (None, 1, [], {"requires": "术语"}, {"introduces": [""]}, {"case_id": []}):
            self.assertTrue(review([{"story": item}])["errors"])
