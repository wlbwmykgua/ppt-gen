"""Revision QA: synthetic inventories, with the renderer and Office reader stubbed."""
from pathlib import Path
from unittest.mock import patch

from test_regressions import LocalCase, op, result, vd


def slide(title):
    return vd.SlideInfo(0, "", title, title, title, 1, 1, 0, semantic_fingerprint="fp-" + title,
                        text_objects={"title": title})


class RevisionMapTests(LocalCase):
    def fixture(self, old, new, ancestry):
        self.root = self.root.resolve()
        self.before = vd.PptxInfo(self.write("before.fixture", "original"), list(map(slide, old)), 16, 9)
        self.after = vd.PptxInfo(self.write("after.fixture", "revised"), list(map(slide, new)), 16, 9)
        self.notes = [[""] * len(old), [""] * len(new)]
        self.images = [[self.write(f"{prefix}-{i}.png", name) for i, name in enumerate(titles, 1)]
                       for prefix, titles in (("original", old), ("revised", new))]
        self.data = dict(schema_version=2, original=op.binding(self.before.path), revised=op.binding(self.after.path),
                         original_ids=list(old), slide_map=[{"id": k, "from": list(src)} for k, src in ancestry],
                         allow_slide_count_change=True, allow_structure_change=True, change_reason="Approved edits",
                         contact_sheet=op.binding(self.write("overview.png", "all")), pages=[], unchanged_checks=[])

    def check(self, index, kind="composition", **extra):
        title = self.after.slides[index - 1].title
        record = dict(page=index, slide_id=self.data["slide_map"][index - 1]["id"], status="passed",
                      evidence=[op.binding(self.images[1][index - 1])])
        if kind == "unchanged":
            record.update(fields=[title])
            self.data["unchanged_checks"].append(record)
        else:
            record.update(id=f"change-{index}", object_id="title", requested_changes=["Apply revision"],
                          claim_ids=[], claim_not_applicable_reason="Fixture title", change_type=kind,
                          expected_after=title, title_changed=True,
                          after_slide_fingerprint=self.after.slides[index - 1].semantic_fingerprint)
            self.data["pages"].append(record)
        record.update(extra)
        return record

    def audit(self, error=None):
        report = result()
        # Simulate identical perceptual hashes for different slides, not identical pixels.
        def decode(path):
            return 1600, 900, vd.sha256_file(Path(path)), 0
        with patch.object(vd, "decode_image_path", side_effect=decode), \
             patch.object(vd, "independently_render_artifact_pages", side_effect=self.images), \
             patch.object(vd, "embedded_notes_texts", side_effect=self.notes), \
             patch.object(vd, "validate_contact_sheet_contains") as sheet:
            self.bound = vd.validate_revision_checkpoints(
                self.write("revision.json", self.data), self.before.path, self.after.path,
                self.before, self.after, {}, report)
        if error:
            self.assertIn(error, "\n".join(report["errors"]))
        else:
            self.assertEqual(report["errors"], [])
            self.assertEqual(sheet.call_args.args[1], self.images[0] + self.images[1])
        return report

    def test_insert_split_merge_delete_and_move(self):
        self.fixture("ABCDEF", "FGHJKL", [("F","F"), ("G","AB"), ("H","C"), ("J","C"), ("D","D"), ("L","")])
        self.data["deleted"] = {"E": "Approved removal"}
        self.check(1, "unchanged")
        for i in (2, 3, 4, 6):
            self.check(i)
        self.check(5, "text", expected_before="D")
        metrics = self.audit()["metrics"]
        self.assertEqual(metrics["revision_checkpoint_pages"], [2, 3, 4, 5, 6])
        self.assertEqual(metrics["revision_unchanged_pages"], [1])
        self.assertEqual(metrics["revision_deleted_ids"], ["E"])
        self.assertEqual(self.bound[1], {1:(6,), 2:(1,2), 3:(3,), 4:(3,), 5:(4,), 6:()})
        self.data["deleted"] = {}
        self.audit("approved reason")

    def test_12_to_26_all_slots_required_and_wrong_pixels_fail(self):
        old = list("ABCDEFGHIJKL")
        new = [f"slide-{i}" for i in range(26)]
        self.fixture(old, new, [(key, old[i // 2] if i < 24 else "") for i, key in enumerate(new)])
        for i in range(1, 13):
            self.check(i)
        self.audit("missing composition checkpoints")
        for i in range(13, 27):
            self.check(i)
        self.assertEqual(self.audit()["metrics"]["revision_checkpoint_pages"], list(range(1, 27)))
        self.data["pages"][-1]["evidence"] = [op.binding(self.images[0][0])]
        self.audit("must match the independent revised render exactly")
        self.images[1].pop()
        self.audit("render page counts")

    def test_unchanged_screen_can_have_an_exact_notes_revision(self):
        self.fixture("AB", "AB", [("A", "A"), ("B", "B")])
        self.check(1, "unchanged")
        change = self.check(2, "unchanged", notes_changed=True, expected_notes="两次都有引用。")
        self.notes = [["", "显而易见。"], ["", "两次都有引用。"]]
        for key in ("original_ids", "slide_map", "allow_structure_change", "change_reason",
                    "allow_slide_count_change"):
            self.data.pop(key)
        self.data["schema_version"] = 1
        self.assertEqual(self.audit()["metrics"]["revision_notes_only_pages"], [2])
        with patch.dict(change, expected_notes="两次都答对了。"):
            self.audit("do not match expected_notes")
        with patch.dict(change, evidence=[op.binding(self.images[1][0])]):
            self.audit("must match the independent revised render exactly")
        with patch.object(self.after.slides[1], "visible_text", "挪动了正文"):
            self.audit("unrequested page 2 native visible text changed")
        self.notes[0][1] = self.notes[1][1]
        self.audit("speaker notes did not change")
        change.pop("notes_changed")
        self.audit("nonempty pages array")

    def test_reordered_notes_and_per_page_evidence(self):
        self.fixture("AB", "BA", [("B","B"), ("A","A")])
        self.notes = [["intro", "end"], ["end", "intro"]]
        self.check(1, "unchanged")
        self.audit("missing unchanged_checks")
        record = self.check(2, "unchanged")
        self.audit()
        self.assertEqual(self.bound[2:], tuple(self.notes))
        with patch.dict(record, evidence=[op.binding(self.images[1][0])]):
            self.audit("must match the independent revised render exactly")
        self.notes[1][1] = "discussion"
        self.audit("notes_changed=true")
        record.update(notes_changed=True, expected_notes="discussion")
        self.audit()
        record.update(expected_notes="stale")
        self.audit("do not match expected_notes")

    def test_composition_titles_claims_and_copied_notes(self):
        self.fixture("A", "BC", [("B","A"), ("C","A")])
        self.notes = [["intro"], ["intro", "intro"]]
        first = self.check(1, notes_changed=True, title_changed=False)
        second = self.check(2)
        self.audit("notes_changed=true")
        second.update(notes_changed=True)
        self.audit("title_changed=true")
        first.update(title_changed=True)
        self.assertIn("repeat speaker notes", str(self.audit()["warnings"]))
        second.update(expected_after="missing")
        self.audit("expected_after must match")
        second.update(expected_after="C", claim_ids=["unknown"])
        self.audit("unknown claim IDs")

    def test_invalid_map_or_permission(self):
        self.fixture("AB", "BA", [("B","B"), ("A","A")])
        self.check(1, "unchanged")
        self.check(2, "unchanged")
        for attr, value, err in [
            ("allow_structure_change", False, "allow_structure_change"),
            ("change_reason", "", "change_reason"),
            ("original_ids", ["A", "A"], "original_ids"),
            ("original_ids", [[], "B"], "original_ids"),
            ("slide_map", [{"id":"B", "from":["B"]}], "cover each revised slide"),
            ("slide_map", [{"id":"B", "from":["B"]}] * 2, "unique stable id"),
            ("slide_map", [{"id":"B", "from":["C"]}] * 2, "distinct original IDs"),
            ("slide_map", [{"id":"B", "from":["A"]}] * 2, "unrelated original ID"),
        ]:
            with self.subTest(attr=attr, value=value), patch.dict(self.data, {attr:value}):
                self.audit(err)
        self.data["unchanged_checks"][0]["slide_id"] = "A"
        self.audit("invalid page 1 or slide_id")

    def test_v1_same_length_and_no_untracked_insertions(self):
        self.fixture("A", "B", [("A","A")])
        self.check(1, "text", expected_before="A").pop("slide_id")
        self.data.update(schema_version=1)
        self.data.pop("original_ids")
        self.data.pop("slide_map")
        self.audit()
        self.after.slides.append(slide("C"))
        self.audit("require schema_version: 2")
        self.data["additional_pages"] = [{"page":2}]
        self.audit("merge additional_pages")

    def test_deletion_rechecks_last_original_and_keeps_global_gate(self):
        self.fixture("ABC", "C", [("C","C")])
        self.data["deleted"] = {"A": "Approved", "B": "Approved"}
        self.check(1, "unchanged")
        self.audit()
        with patch.dict(self.data, allow_slide_count_change=False):
            self.audit("without explicit approval")
        self.after.global_fingerprint = "page-count-change"
        self.audit("global presentation settings")
        self.data.update(allow_global_changes=True,
                         global_change_evidence=op.binding(self.write("global.json", {"passed":True})))
        self.audit()
        self.before.slides[-1].semantic_fingerprint = "stale"
        self.audit("unrequested page 1")

    def test_merge_preserves_critical_fields_across_sources(self):
        self.fixture(["Title", "125"], ["New 125"], [("total", ["Title", "125"])])
        record = self.check(1, unchanged_critical_fields=["125"])
        self.audit()
        record.update(unchanged_critical_fields=["5"])
        self.audit("did not preserve critical field")
        record.update(unchanged_critical_fields=[], after_slide_fingerprint="old")
        self.audit("after slide fingerprint")
