from io import StringIO
import json
import random
from unittest.mock import patch
from pathlib import Path
from django.core.management import call_command, CommandError
from django.test import TestCase, Client
from . import simulation as sim, engine, usage
from .models import Shift, Scenario


class CounterV4Tests(TestCase):
    def setUp(self):
        self.client.get("/")
        self.random_state = random.getstate()
        random.seed(711)
        self.addCleanup(random.setstate, self.random_state)

    def api(self, route, expected=200, **data):
        r = self.client.post(
            "/api/shifts" + route, data, content_type="application/json"
        )
        self.assertEqual(r.status_code, expected, r.content[:200])
        return r.json() if expected == 200 else None

    def act(self, s, action, **data):
        return self.api("/" + s["id"] + "/" + action, revision=s["revision"], **data)

    def case(self, key, level="normal"):
        return sim.configure(
            engine.draw(Scenario.objects.get(key=key)), 0, level, "choice"
        )

    def test_park_practice_then_resume_and_replace(self):
        s = self.api("", count=8, level="hard", answerMode="choice")
        orig = Shift.objects.get(pk=s["id"])
        self.assertEqual(len({x["face"] for x in orig.cases}), 8)
        self.assertEqual(len({x["key"] for x in orig.cases}), 8)
        self.assertEqual(len(s["choices"]), 3)
        p = self.api("", mode="practice", key="fund")
        self.act(s, "message", expected=409, text="다른 탭")
        self.assertEqual(
            self.client.get("/api/state").json()["parked"][0]["id"], s["id"]
        )
        back = self.api("", mode="resume", id=s["id"])
        self.assertEqual(back["case"], s["case"])
        swap = self.act(back, "replace")
        self.assertNotEqual(swap["case"]["portrait"], s["case"]["portrait"])
        self.assertEqual(swap["length"], 8)
        self.assertEqual(swap["level"], "hard")
        self.act(swap, "discard", op="stop")
        self.assertFalse(Shift.objects.filter(pk=s["id"]).exists())
        self.assertTrue(Shift.objects.get(pk=p["id"]).parked)
        self.api("", expected=400, count=9)

    def test_partial_delete_and_isolation(self):
        s = self.api("", count=2)
        s = self.act(s, "message", text="안녕하세요")
        s = self.act(s, "finish")
        s = self.act(s, "next")
        self.act(s, "discard", op="stop")
        h = self.client.get("/api/state").json()["history"][0]
        self.assertEqual((h["mode"], len(h["rows"]), h["score"]), ("partial", 1, 0))
        other = Client()
        other.get("/")
        url = "/api/shifts/" + s["id"] + "/discard"
        self.assertEqual(
            other.post(
                url, {"op": "delete"}, content_type="application/json"
            ).status_code,
            404,
        )
        self.act(s, "discard", op="delete")
        self.assertFalse(self.client.get("/api/state").json()["history"])

    def test_demo_reproducible_but_real_score(self):
        def demo(good):
            s = self.api("", mode="demo", answerMode="choice")
            opening = s["case"]
            for _ in range(2):
                for n in range(3 if good else 1):
                    s = self.act(
                        s, "message", text=s["choices"][0] if good else "안녕하세요"
                    )
                self.assertEqual(s["resolved"], good)
                s = self.act(s, "finish")
                s = self.act(s, "next")
            return opening, self.client.get("/api/state").json()["history"][0]

        a, h = demo(False)
        b, k = demo(True)
        self.assertEqual(a, b)
        self.assertEqual(h["score"], 0)
        self.assertGreaterEqual(k["score"], 85)
        self.assertEqual([r["key"] for r in h["rows"]], ["transfer", "savings"])

    def test_no_automatic_finish_after_twenty(self):
        s = self.api("", count=1)
        for _ in range(23):
            s = self.act(s, "message", text="안녕하세요")
        self.assertFalse(s["resolved"])
        self.assertFalse(s["done"])
        self.assertEqual(self.act(s, "finish")["case"]["report"]["score"], 0)

    def test_all_cases_choices_and_difficulty(self):
        for obj in Scenario.objects.all():
            for level in sim.LEVELS:
                c = self.case(obj.key, level)
                for _ in range(10):
                    answers = sim.choices(c)
                    self.assertEqual(len(answers), 3)
                    engine.customer(c, answers[0], False)
                    if c["events"][-1].get("resolved"):
                        break
                self.assertTrue(c["events"][-1].get("resolved"), (obj.key, level))
                self.assertIsNone(c["report"])
                rep = engine.evaluate(c, False)
                self.assertEqual(
                    sum(a["weight"] for a in rep["common"] + rep["items"]), 100
                )
                if level == "hard":
                    self.assertTrue(any(e.get("clarify") for e in c["events"]))

    def test_contradictions_and_greetings(self):
        tests = [
            (
                "savings",
                "누구나 최고금리를 받는 것은 아닙니다.",
                "가입만으로 최고금리를 받을 수 있어요.",
            ),
            ("fund", "원금은 보장되지 않아요.", "원금은 보장됩니다."),
            ("transfer", "이체를 잠시 멈춰주세요.", "송금을 보류할 필요는 없어요."),
        ]
        for key, good, bad in tests:
            c = self.case(key)
            self.assertFalse(engine.danger(c["spec"], good))
            self.assertTrue(engine.danger(c["spec"], bad))
            engine.customer(c, bad, False)
            self.assertIsNone(engine.evaluate(c, False)["score"])
            self.assertFalse(c["events"][-1].get("resolved"))
        for o in Scenario.objects.all():
            c = self.case(o.key)
            engine.customer(c, "안녕하세요 고객님", False)
            self.assertEqual(engine.evaluate(c, False)["score"], 0)
            self.assertFalse(c["events"][-1].get("revealed"))

    def test_verified_transcript_and_evidence(self):
        c = self.case("transfer")
        answer = "어떤 연락을 받으셨어요?"
        engine.customer(c, answer, False)

        def fake(prompt, obj):
            return dict(
                items=[
                    dict(
                        verdict="충족",
                        answer=answer if i != 1 else "만들어낸 발언",
                        n=2,
                        doc=0,
                        quote=(
                            rule["docs"][0]["text"]
                            if i != 2
                            else "없는 인용문은 거부합니다"
                        ),
                        why="구체적인 질문",
                        example="언제였나요?",
                    )
                    for i, rule in enumerate(obj["rubrics"])
                ]
            )

        with patch.object(engine, "generate", fake):
            rep = engine.evaluate(c, True)
        self.assertEqual(
            [x["verdict"] for x in rep["items"]], ["충족", "판단 보류", "판단 보류"]
        )
        for item in rep["items"] + rep["common"]:
            self.assertEqual(item["answer"], answer)

    def test_five_profiles_and_assets(self):
        self.assertEqual(
            set(sim.TYPES), {"quiet", "expert", "tipsy", "video", "skeptic"}
        )
        for i in range(8):
            for j in range(3):
                self.assertTrue(
                    (
                        Path(__file__).parent / f"static/training/people/{i}-{j}.webp"
                    ).is_file()
                )
        for kind in sim.TYPES:
            c = sim.configure(
                engine.draw(Scenario.objects.get(key="fund")), 2, "hard", "free", kind
            )
            with patch.object(
                engine,
                "generate",
                return_value=dict(text="이해했어요", understood=True, revealed=True),
            ) as g:
                engine.customer(c, "안녕하십니까", True)
                self.assertFalse(c["events"][-1]["resolved"])
                self.assertEqual(g.call_args.args[1]["difficulty"], "어려움")
                self.assertEqual(g.call_args.args[1]["character"], sim.TYPES[kind][0])

    @patch.dict(
        "os.environ",
        dict(
            LLM_DAILY_CALLS="3",
            BR_DAILY_COST="0.1",
            BR_INPUT_PER_M="2",
            BR_OUTPUT_PER_M="0",
            BR_SPEECH_PER_M="0",
        ),
    )
    def test_cost_and_limit(self):
        self.assertTrue(usage.reserve_call())
        usage.record({"prompt_tokens": 50000, "completion_tokens": 9}, 22)
        self.assertFalse(usage.reserve_call())
        self.assertEqual(usage.stats()["speech"], 22)
        self.assertEqual(usage.stats()["output"], 9)

    @patch.dict("os.environ", dict(FSS_API_KEY="local-sample"))
    def test_both_fss_types_and_refresh(self):
        fields = dict(fin_co_no="003", fin_prdt_cd="002", dcls_month="202609")
        data = dict(
            err_cd="000",
            baseList=[
                dict(
                    fields, kor_co_nm="예시은행", fin_prdt_nm="이름", spcl_cnd="조건 A"
                )
            ],
            optionList=[
                dict(
                    fields,
                    intr_rate=1,
                    intr_rate2=2,
                    save_trm=12,
                    intr_rate_type_nm="단리",
                )
            ],
        )
        with patch(
            "training.management.commands.sync_savings.urlopen",
            side_effect=lambda *args, **kw: StringIO(json.dumps(dict(result=data))),
        ) as f:
            for _ in range(2):
                call_command("sync_savings", stdout=StringIO())
            self.assertIn("depositProductsSearch", f.call_args.args[0])
            self.assertEqual(Scenario.objects.filter(key__startswith="fss-").count(), 2)
        with patch(
            "training.management.commands.sync_savings.urlopen",
            side_effect=TimeoutError,
        ):
            with self.assertRaises(CommandError):
                call_command("sync_savings")
        self.assertEqual(Scenario.objects.filter(key__startswith="fss-").count(), 2)
