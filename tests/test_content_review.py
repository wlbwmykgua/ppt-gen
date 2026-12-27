import json
import subprocess
import sys
from types import SimpleNamespace

from test_regressions import LocalCase, SCRIPTS, op, result, vd
import content_review as cr
import layout_plan


class ContentTests(LocalCase):
    def setUp(self):
        super().setUp()
        self.src = self.write("source.txt", "全文 1,018.3 → 检索 587.0 tokens，少 42.4%。小样本。")
        self.manifest = dict(schema_version=1, primary_source_id="src", source_policy="faithful",
                             data_handling="standard", ocr_policy="offline", ask_for_ocr_token=False,
                             external_ocr_allowed=False, sources=[dict(id="src", **op.binding(self.src))])
        self.manifest_path = self.write("source-manifest.json", self.manifest)
        self.point = dict(id="sample", meaning="减少输入的比较基准", source_id="src",
                          locator="表1", level="required", channel="screen",
                          anchors=["1,018.3", "587.0", "42.4%", "小样本"], avoid=["全量实验"])
        self.base = dict(schema_version=1, status="locked", points=[self.point],
                         source_hashes={"src": op.binding(self.src)["sha256"]})
        self.path = self.write("baseline.json", self.base)
        self.slide = dict(id="case", title="检索比较", page=1, purpose="说明输入的变化",
                          body_copy=[self.src.read_text()], footer="", point_ids=["sample"],
                          claim_ids=["c"], source_ids=["src"], visual_type="comparison",
                          speaker_takeaway="小样本结果", critical_fields=["42.4%"],
                          layout=dict(id="compare", focus="输入", reason="比较", composition="对照"))
        self.deck = dict(schema_version=1, slides=[self.slide], content_baseline=op.binding(self.path))

    def test_same_numeric_claim_across_report_slide_and_notes(self):
        for actual, target, correct in (("1100 杯","100 杯",False), ("100杯","100 杯",True),
                                        ("比例 ４２．４ ％","42.4%",True), ("净值 − 0.66","0.66",False),
                                        ("50e2","50",False), ("0.6620","0.662",False),
                                        ("9 00","900",False), ("1,200 元","200 元",False)):
            with self.subTest(actual=actual):
                claims=dict(claims=[dict(id="c",statement=target,used_in_report=True,used_on_slides=[1])])
                r=result()
                vd.validate_report_claim_coverage(vd.DocxInfo(self.src,[],actual),claims,r)
                vd.validate_claim_references(claims,[dict(claim_ids=["c"],body_copy=[actual])],
                                             [dict(claim_ids=["c"],script=actual)],r)
                self.assertEqual(len(r["errors"]),0 if correct else 3,r)

    def test_visible_copy_not_metadata_or_claims(self):
        self.assertFalse(cr.audit(self.base, self.deck)["errors"])
        self.slide.update(body_copy=["平均减少 42.4%"], critical_fields=self.point["anchors"],
                          speaker_takeaway=self.src.read_text(), data=self.src.read_text())
        with self.assertRaisesRegex(ValueError, "1,018.3"):
            layout_plan.from_file(self.write("slide-copy.json", self.deck))
        self.assertTrue(cr.audit(self.base, self.deck, notes=[{"script":self.src.read_text()}])["errors"])

    def test_mapping_and_hash(self):
        self.assertTrue(cr.audit(self.base, self.deck, visible=["平均减少 42.4%"])["errors"])
        self.slide["point_ids"] = ["new"]
        errors = " ".join(cr.audit(self.base, self.deck)["errors"])
        self.assertIn("unknown point new", errors)
        self.assertIn("sample 未安排", errors)
        self.slide.update(point_ids=[], point_exemption="cover")
        self.deck["omitted_points"] = {"sample":"没空间"}
        self.assertTrue(cr.audit(self.base, self.deck)["errors"])
        self.deck["content_baseline"]["sha256"] = "a"*64
        with self.assertRaises(ValueError):
            cr.check_ledger(self.deck)
        self.base["source_hashes"]["src"] = "e"*64
        with self.assertRaises(ValueError):
            cr.inventory(self.base, self.manifest)

    def test_stale_notes_and_exact_numbers(self):
        self.assertFalse(cr.contains("10587.00", "587.0"))
        self.assertFalse(cr.contains("−587.0", "587.0"))
        self.assertFalse(cr.contains("5³", "53"))
        self.assertEqual(len(cr.note_alerts(["封面", "致谢"], ["8 条", "8 条"],
                                           [("8 条", "125 条", "8 条")])), 2)
        self.assertTrue(cr.audit(self.base, self.deck, embedded=["全量实验"])["errors"])

    def test_critical_numbers_agree_across_copy_prompts_and_delivery(self):
        import slide_prompts
        for text, field, ok in (("− 2.5%", "2.5%", False), ("-2.5%", "2.5%", False),
                                ("共120份","120",True), ("净变动−2.5%","−2.5%",True),
                                ("1,200 元","200",False), ("5³","53",False), ("0.4e3","0.4",False)):
            self.assertEqual(cr.contains(text,field),ok)
            self.assertEqual(vd.text_contains_exact_field(text,field),ok)
            page = dict(self.slide, body_copy=[text], critical_fields=[field])
            if ok:
                slide_prompts.screen_copy(page)
            else:
                with self.assertRaises(ValueError):
                    slide_prompts.screen_copy(page)
        self.assertEqual(vd.entry_text({"data":[0, "5³", "53"]}, ("data",)), ["0","5³","53"])

    def test_channels_and_pending(self):
        self.point.update(level="support", channel="notes")
        report = cr.audit(self.base, self.deck)
        self.assertEqual(report["pending"], ["case:sample"])
        self.assertTrue(cr.audit(self.base, self.deck, allow_pending=False)["errors"])
        self.assertTrue(cr.audit(self.base, self.deck, notes=[dict(goal=self.src.read_text())])["errors"])
        self.assertFalse(cr.audit(self.base, self.deck, notes=[dict(script=self.src.read_text())])["errors"])
        self.point["channel"] = "defense"
        self.assertTrue(cr.audit(self.base, self.deck, notes=[dict(script=self.src.read_text())])["errors"])
        self.assertFalse(cr.audit(self.base, self.deck, notes=[dict(defense=self.src.read_text())])["errors"])

    def test_bound_pre_design_gate_does_not_expand_other_routes(self):
        for flag, target, required in [("--outline", "outline", True),
                                       ("--style-options", "style-options", True),
                                       ("--editable-pptx", "editable-deck", False),
                                       ("--speaker-notes", "speaker-notes", False),
                                       ("--report", "report", False),
                                       ("--style-options", "qa-package", False)]:
            args = vd.build_parser().parse_args([flag, "file"])
            state = dict(content_review_version=1, targets=[target])
            report = result()
            vd.validate_outline_content(args, state, self.manifest, None, None, None, None, None, None, report)
            self.assertEqual(bool(report["errors"]), required, flag)
        self.deck.pop("content_baseline")
        with self.assertRaisesRegex(ValueError, "content_baseline"):
            layout_plan.from_file(self.write("unbound.json", self.deck))

    def test_optional_omission_only_with_reason(self):
        self.base["points"].append(dict(self.point, id="proof", level="optional"))
        self.assertTrue(cr.audit(self.base, self.deck)["errors"])
        self.deck["omitted_points"] = {"proof":"已同意略去证明"}
        self.assertFalse(cr.audit(self.base, self.deck)["errors"])

    def test_revision_uses_native_text_and_stable_id(self):
        args = vd.build_parser().parse_args(["--revised-pptx","revised.pptx"])
        state = dict(inputs={"content-baseline":op.binding(self.path)})
        rev = dict(schema_version=2, content_baseline=op.binding(self.path), slide_map=[
            dict(id="case", point_ids=["sample"], body_copy=[self.src.read_text()])])
        fixture = (rev, {1: ()}, [], [""])
        native = SimpleNamespace(title="小样本", visible_text="42.4%")
        for ok in (False, True):
            if ok:
                native.visible_text = self.src.read_text()
            report = result()
            vd.validate_outline_content(args, state, self.manifest, None, None,
                                        SimpleNamespace(slides=[]), SimpleNamespace(slides=[native]),
                                        None, fixture, report)
            self.assertEqual(not report["errors"], ok, report)

    def test_final_delivery_binds_the_input(self):
        project = self.root / "project"
        self.state_command("init", project, "--start-at", "outline", "--stop-after", "outline",
                           "--deliverable", "outline", "--source-policy", "faithful")
        statement = self.src.read_text()
        claim = dict(id="c", statement=statement, kind="user-provided", verification="user-authority",
                     source_ids=["src"], source_locator="表1", used_in_report=False, used_on_slides=[1])
        claims = self.write("claims.json", dict(schema_version=1, source_cutoff="2026-12-10", claims=[claim]))
        path = self.write("copy.json", self.deck)
        for name, source in (("primary", self.src), ("content-baseline", self.path),
                             ("claims", claims), ("manifest", self.manifest_path)):
            self.state_command("add-input", project, f"{name}={source}")
        self.state_command("set-stage", project, "outline", "--status", "running",
                           "--deliverable", f"outline={path}", "--artifact", f"slide-copy-ledger={path}")
        self.state_command("verify", project)
        qa = self.root / "qa.json"
        cmd = [sys.executable, "-B", SCRIPTS/"validate_delivery.py",
               "--project-state", project/"ppt-gen-state.json", "--claim-ledger", claims,
               "--source-manifest", self.manifest_path, "--outline", path,
               "--slide-copy-ledger", path, "--json-out", qa]
        run = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        payload = json.loads(qa.read_text())
        self.assertEqual(payload["metrics"]["content_copy"]["links"], {"sample":["case"]})
        self.assertIn("content-baseline", [a["role"] for a in payload["artifacts"]])
        self.state_command("set-stage", project, "outline", "--status", "completed",
                           "--qa", payload["status"], "--artifact", f"qa-report={qa}")
