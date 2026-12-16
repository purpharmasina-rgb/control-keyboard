"""اختبار التدفق الكامل بموديل وهمي: بدون مفتاح، وبدون أي استدعاء شبكة.

الفحوصات:
1. ترتيب الاستدعاءات: 3 آراء عمياء، ثم 3 ردود، ثم حكم واحد.
2. عزل الجولة الأولى: لا نص لأي عضو آخر يظهر في طلب أي عضو.
3. جولة الرد ترى رأي صاحبها وآراء الآخرين في الجولة الأولى فقط، ولا ترى الردود ولا الحكم.
4. الحكم يرى كل الآراء والردود، ولا شيء غيرها.
5. ملف JSON يسجل كل نص منفصلًا بالترتيب (المرحلة، الدور، الموديل، النص).
6. الماركداون يُبنى بالترتيب وينتهي بعلامة الاكتمال، ويحفظ السؤال والمعيار.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import council_runner as cr  # noqa: E402

COUNCIL_TEXT = """# غرفة المجلس العليا

## السؤال
هل نبني في الإصدار القادم ميزة تنبؤ بالسياق النحوي على الجهاز، أم نكتفي بتصحيح إملائي وتنبؤ بالكلمة التالية محسّنين؟ اختر واحدًا وبرر.

## معيار الحكم
1. الصلة المباشرة بالسؤال: هل يجيب الرأي عن السؤال صراحة؟
2. دليل قابل للتحقق: هل يستند إلى رقم أو قيد يمكن فحصه؟
3. تعامل مع الاعتراض الأقوى.

## السياق والقيود
- لا خوادم، ولا ميزانية لخدمات مدفوعة.
"""


def tokens(stage):
    return {role["key"]: f"[[{stage}:{role['key']}]]" for role in cr.ROLES}


class CouncilFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.council = self.dir / "council.md"
        self.council.write_text(COUNCIL_TEXT, encoding="utf-8")
        self.json_out = self.dir / "council_output.json"
        self.backend = cr.StubBackend()
        self.cfg = cr.parse_council(self.council.read_text(encoding="utf-8"))
        self.run = cr.run_council(
            self.cfg, self.backend, log=lambda *a, **k: None, sleep=lambda s: None
        )

    def tearDown(self):
        self._tmp.cleanup()

    def calls(self, stage):
        return [call for call in self.backend.calls if call["stage"] == stage]

    # 1) الترتيب
    def test_call_order_is_blind_then_rebuttal_then_verdict(self):
        order = [(call["stage"], call["role_key"]) for call in self.backend.calls]
        expected = (
            [(cr.STAGE_BLIND, role["key"]) for role in cr.ROLES]
            + [(cr.STAGE_REBUTTAL, role["key"]) for role in cr.ROLES]
            + [(cr.STAGE_VERDICT, cr.JUDGE["key"])]
        )
        self.assertEqual(order, expected)
        self.assertEqual(len(self.backend.calls), 7)

    # 2) الجولة الأولى عمياء فعلًا
    def test_blind_round_sees_no_other_answer(self):
        blind_tokens = tokens(cr.STAGE_BLIND)
        for call in self.calls(cr.STAGE_BLIND):
            prompt = call["prompt"]
            for role_key, token in blind_tokens.items():
                self.assertNotIn(token, prompt, f"{role_key} leaked into blind prompt")
            self.assertNotIn("الجولة الثانية", prompt)
            self.assertNotIn("[[rebuttal", prompt)
            self.assertNotIn("[[verdict", prompt)
            self.assertIn(self.cfg.question, prompt)
            self.assertIn(self.cfg.criterion, prompt)

    # 3) جولة الرد ترى الجولة الأولى فقط
    def test_rebuttal_sees_own_and_peers_blind_answers_only(self):
        blind_tokens = tokens(cr.STAGE_BLIND)
        rebuttal_tokens = tokens(cr.STAGE_REBUTTAL)
        for call in self.calls(cr.STAGE_REBUTTAL):
            prompt = call["prompt"]
            self.assertIn(blind_tokens[call["role_key"]], prompt)
            for other_key, token in blind_tokens.items():
                if other_key != call["role_key"]:
                    self.assertIn(token, prompt)
            for other_key, token in rebuttal_tokens.items():
                if other_key != call["role_key"]:
                    self.assertNotIn(token, prompt, "rebuttal leaked into a peer prompt")
            self.assertNotIn("[[verdict", prompt)
            self.assertIn("الموقف:", prompt)

    # 4) الحكم يرى كل شيء
    def test_verdict_sees_all_rounds(self):
        (call,) = self.calls(cr.STAGE_VERDICT)
        prompt = call["prompt"]
        for stage in (cr.STAGE_BLIND, cr.STAGE_REBUTTAL):
            for token in tokens(stage).values():
                self.assertIn(token, prompt)
        self.assertIn(self.cfg.question, prompt)
        self.assertIn(self.cfg.criterion, prompt)
        self.assertIn("غيّر رأيه", prompt)
        self.assertIn("تمسك برأيه", prompt)

    # 5) الحالة والمواقف
    def test_run_completes_and_records_stances(self):
        self.assertTrue(self.run.complete)
        stances = {item.role_key: item.stance for item in self.run.rebuttals}
        self.assertEqual(stances["engineer"], cr.STANCE_CHANGED)
        self.assertEqual(stances["architect"], cr.STANCE_HELD)
        self.assertEqual(stances["strategist"], cr.STANCE_HELD)

    # 6) ملف JSON منفصل لكل نص
    def test_json_payload_has_one_segment_per_text_in_order(self):
        payload = cr.build_payload(self.cfg, self.run, "stub")
        segments = payload["segments"]
        self.assertEqual(len(segments), 7)
        self.assertEqual([s["order"] for s in segments], list(range(1, 8)))
        self.assertEqual(
            [s["stage"] for s in segments],
            [cr.STAGE_BLIND] * 3 + [cr.STAGE_REBUTTAL] * 3 + [cr.STAGE_VERDICT],
        )
        for segment in segments:
            self.assertTrue(segment["text"].strip())
            self.assertTrue(segment["model"])
            self.assertTrue(segment["role"])
        self.assertEqual(payload["question"], self.cfg.question)
        self.assertEqual(payload["criterion"], self.cfg.criterion)
        self.assertTrue(payload["complete"])
        self.assertEqual(payload["failures"], [])

    # 7) الماركداون بالترتيب ويحفظ المدخلات
    def test_markdown_sections_in_order(self):
        markdown = cr.render_markdown(self.cfg, self.run)
        positions = [
            markdown.index("## السؤال"),
            markdown.index(cr.OUTPUT_MARKER),
            markdown.index("## الجولة الأولى: آراء عمياء"),
            markdown.index("## الجولة الثانية: الردود"),
            markdown.index("## الحكم"),
            markdown.index(cr.DONE_MARKER),
        ]
        self.assertEqual(positions, sorted(positions))
        self.assertIn(self.cfg.question, markdown)
        self.assertIn(self.cfg.criterion, markdown)
        self.assertNotIn(cr.PARTIAL_PREFIX, markdown)

    # 8) إعادة التشغيل لا تكرر الأقسام
    def test_rerun_is_idempotent(self):
        first = cr.render_markdown(self.cfg, self.run)
        again = cr.parse_council(first)
        second = cr.render_markdown(again, self.run)
        self.assertEqual(first, second)
        self.assertEqual(second.count(cr.OUTPUT_MARKER), 1)
        self.assertEqual(second.count("## الجولة الأولى: آراء عمياء"), 1)

    # 9) لا شبكة ولا مفتاح: حتى لو اختفت حزمة requests
    def test_stub_backend_needs_no_network_library(self):
        saved = cr.requests
        cr.requests = None
        try:
            run = cr.run_council(
                self.cfg, cr.StubBackend(), log=lambda *a, **k: None, sleep=lambda s: None
            )
        finally:
            cr.requests = saved
        self.assertTrue(run.complete)

    # 10) سؤال بلا معيار حكم يُرفض
    def test_missing_criterion_is_rejected(self):
        bad = COUNCIL_TEXT.split("## معيار الحكم")[0]
        with self.assertRaises(cr.CouncilInputError):
            cr.parse_council(bad)

    # 11) ذكر علامة الإخراج داخل الشرح لا يقطع الملف
    def test_marker_mentioned_in_prose_does_not_truncate(self):
        text = COUNCIL_TEXT.replace(
            "# غرفة المجلس العليا",
            "# غرفة المجلس العليا\n\n> كل ما بعد السطر " + cr.OUTPUT_MARKER + " يُعاد بناؤه تلقائيًا.",
        )
        cfg = cr.parse_council(text)
        self.assertIn("هل نبني في الإصدار القادم", cfg.question)
        rendered = cr.render_markdown(cfg, self.run)
        self.assertEqual(rendered.count(cr.OUTPUT_MARKER), 2)  # واحدة في الشرح وواحدة هي العلامة
        self.assertIn(cr.DONE_MARKER, rendered)

    # 12) سؤال عام قصير يُرفض
    def test_short_question_is_rejected(self):
        bad = COUNCIL_TEXT.replace(
            "هل نبني في الإصدار القادم ميزة تنبؤ بالسياق النحوي على الجهاز، أم نكتفي بتصحيح إملائي وتنبؤ بالكلمة التالية محسّنين؟ اختر واحدًا وبرر.",
            "إيه رأيكم؟",
        )
        with self.assertRaises(cr.CouncilInputError):
            cr.parse_council(bad)

    # 13) فشل عضو لا يفسد الجولة الأولى ولا يمنع الحكم
    def test_failed_role_is_reported_not_hidden(self):
        backend = cr.StubBackend(
            overrides={(cr.STAGE_BLIND, "strategist"): "قصير جدًا"}
        )
        run = cr.run_council(self.cfg, backend, log=lambda *a, **k: None, sleep=lambda s: None)
        self.assertFalse(run.complete)
        self.assertFalse(run.blind[2].text)
        self.assertTrue(run.blind[2].error)
        # العضو الذي فشل لا يُخترع له رد، والبقية تكمل، والحكم يصدر من العضوين الباقيين
        self.assertTrue(run.rebuttals[0].text and run.rebuttals[1].text)
        self.assertFalse(run.rebuttals[2].text)
        self.assertTrue(run.rebuttals[2].error)
        self.assertTrue(run.verdict and run.verdict.text)
        markdown = cr.render_markdown(self.cfg, run)
        self.assertIn(cr.PARTIAL_PREFIX, markdown)

    # 14) CLI كامل بالوضع الوهمي
    def test_cli_stub_run_writes_both_files(self):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "council_runner.py"),
                "--backend",
                "stub",
                "--council-file",
                str(self.council),
                "--json-out",
                str(self.json_out),
            ],
            cwd=str(self.dir),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("COUNCIL_COMPLETE", result.stdout)
        payload = json.loads(self.json_out.read_text(encoding="utf-8"))
        self.assertEqual(len(payload["segments"]), 7)
        self.assertIn(cr.DONE_MARKER, self.council.read_text(encoding="utf-8"))

    # 15) العضو يحتفظ بموديله بين الجولتين، والحكم يتجنب موديلات الأعضاء
    def test_members_keep_their_model_and_judge_avoids_them(self):
        blind_models = {item.role_key: item.model for item in self.run.blind}
        rebuttal_models = {item.role_key: item.model for item in self.run.rebuttals}
        self.assertEqual(blind_models, rebuttal_models)
        self.assertNotIn(self.run.verdict.model, set(blind_models.values()))

    # 16) البتر يعيد المحاولة بميزانية إخراج أكبر
    def test_truncated_answer_is_retried_with_bigger_budget(self):
        class TruncatingBackend(cr.StubBackend):
            def __init__(self):
                super().__init__()
                self.budgets = []

            def complete_once(self, model_id, prompt, meta):
                self.budgets.append(meta["max_tokens"])
                if meta["max_tokens"] < 2000:
                    self.calls.append({"model": model_id, "prompt": prompt, **meta})
                    return "", model_id, "Output truncated at max_tokens; retrying another free endpoint"
                return super().complete_once(model_id, prompt, meta)

        backend = TruncatingBackend()
        run = cr.run_council(self.cfg, backend, log=lambda *a, **k: None, sleep=lambda s: None)
        self.assertTrue(run.complete)
        self.assertIn(3000, backend.budgets)

    # 17) الموديل الحقيقي بلا مفتاح يفشل بوضوح
    def test_openrouter_without_key_fails_cleanly(self):
        with self.assertRaises(cr.CouncilBackendError):
            cr.OpenRouterBackend("")


if __name__ == "__main__":
    unittest.main()
