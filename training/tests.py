from django.test import TestCase, Client
from unittest.mock import patch
from .catalog import CASES
from .engine import match


class DeskTests(TestCase):
    def test_session_isolation_and_four_case_report(self):
        self.client.get("/")
        post = lambda route, body: self.client.post(
            route, body, content_type="application/json"
        )
        s = post("/api/shifts", {}).json()
        path = "/api/shifts/" + s["id"] + "/"
        other = Client()
        other.get("/")
        self.assertEqual(
            other.post(
                path + "finish", {}, content_type="application/json"
            ).status_code,
            404,
        )
        faces = set()
        for n in range(4):
            face = s["case"]["portrait"]
            self.assertNotIn(face, faces)
            faces.add(face)
            self.assertEqual(
                self.client.get("/api/state").json()["active"]["case"]["portrait"], face
            )
            with patch.dict("os.environ", {"LLM_API_KEY": ""}):
                s = post(
                    path + "message",
                    {"revision": s["revision"], "text": "어떤 연락을 받으셨어요?"},
                ).json()
            self.assertEqual(
                post(
                    path + "message", {"revision": s["revision"] - 1, "text": "재시도"}
                ).status_code,
                409,
            )
            s = post(path + "finish", {"revision": s["revision"]}).json()
            s = post(path + "next", {"revision": s["revision"]}).json()
        state = self.client.get("/api/state").json()
        self.assertIsNone(state["active"])
        rows = state["history"][0]["rows"]
        self.assertEqual(len({r["key"] for r in rows}), 4)
        self.assertTrue(all(len(r["items"]) == 3 for r in rows))

    def test_reference_examples(self):
        for key, case in CASES.items():
            for i, r in enumerate(case["skills"]):
                self.assertGreater(match(key, r.model)[i], 0.99)

    def test_generated_evidence_validation(self):
        from . import engine
        from .models import Scenario

        c = engine.draw(Scenario.objects.get(key="fund"))
        engine.customer(c, "언제 쓰실 돈인가요?", False)
        self.assertTrue(c["events"][-1]["revealed"])

        def fake(prompt, data):
            return dict(
                items=[
                    dict(
                        verdict="충족",
                        n=2,
                        answer="언제 쓰실 돈인가요?",
                        doc=0,
                        why="확인",
                        example="확인해주세요",
                        quote=(
                            r["docs"][0]["text"]
                            if i == 0
                            else "여기에는 없는 인용입니다"
                        ),
                    )
                    for i, r in enumerate(data["rubrics"])
                ]
            )

        with patch.object(engine, "generate", fake):
            r = engine.evaluate(c, True)
        self.assertEqual(
            [t["verdict"] for t in r["items"]], ["충족", "판단 보류", "판단 보류"]
        )

    def test_cross_device_and_failure(self):
        c = self.client
        c.get("/")

        def post(route, **data):
            return c.post("/api/" + route, data, content_type="application/json")

        post("account", op="join", name="deskuser", password="fixture-password", confirmation="fixture-password")
        s = post("shifts", mode="practice", key="loan").json()
        route = "shifts/" + s["id"] + "/message"
        with patch("training.engine.enabled", return_value=True), patch(
            "training.engine.generate", side_effect=TimeoutError
        ):
            self.assertEqual(
                post(route, revision=0, ai=True, text="안녕하세요").status_code, 502
            )
        other = Client()
        self.assertTrue(other.login(username="deskuser", password="fixture-password"))
        active = other.get("/api/state").json()["active"]
        self.assertEqual(active["revision"], 0)
        self.assertNotIn("title", active["case"])
        self.assertEqual(active["id"], s["id"])

    def test_public_option_link(self):
        from .management.commands.sync_savings import extract

        key = dict(fin_co_no="test", fin_prdt_cd="01", dcls_month="202610")
        product = dict(key, kor_co_nm="교육", fin_prdt_nm="예제", spcl_cnd="예시 조건")
        option = dict(
            key,
            intr_rate=2,
            intr_rate2=3,
            save_trm="12",
            intr_rate_type_nm="단리",
            rsrv_type_nm="정기",
        )
        spec = extract(
            dict(
                baseList=[product],
                optionList=[dict(option, fin_co_no="other", intr_rate2=9), option],
            )
        )
        self.assertIn("최고 연 3%", spec["passage"])

    def test_all_cases_playable(self):
        from . import engine
        from .models import Scenario

        for s in Scenario.objects.all():
            s.full_clean()
            c = engine.draw(s)
            for rule in c["spec"]["skills"]:
                engine.customer(c, rule["model"], False)
            report = engine.evaluate(c, False)
            self.assertTrue(report["revealed"], s.key)
            self.assertGreaterEqual(report["score"], 80, s.key)


class CoachTests(TestCase):
    @patch("training.engine.random.random", return_value=1.0)
    def test_read_only_and_fallback(self, _random):
        self.client.get("/")
        post = lambda url, data: self.client.post(
            url, data, content_type="application/json"
        )
        s = post("/api/shifts", {}).json()
        url = "/api/shifts/" + s["id"] + "/hint"
        data = dict(revision=s["revision"], ai=True)
        from .models import Shift

        before = Shift.objects.get(pk=s["id"])
        with patch("training.engine.enabled", return_value=True), patch(
            "training.views.reserve_call", return_value=True
        ), patch("training.engine.generate") as gen:
            gen.return_value = dict(tip="확인", example="언제인가요?")
            self.assertEqual(post(url, data).json()["source"], "AI 코치")
            self.assertEqual(set(gen.call_args.args[1]), {"history"})
            gen.side_effect = TimeoutError()
            self.assertEqual(post(url, data).json()["source"], "기본 코치")
        after = Shift.objects.get(pk=s["id"])
        self.assertEqual((before.revision, before.cases), (after.revision, after.cases))

    def test_waiting_and_teachback(self):
        from . import engine
        from .models import Scenario

        with patch("training.engine.random.random", return_value=0):
            c = engine.draw(Scenario.objects.get(key="transfer"))
        self.assertTrue(c["events"][0]["silent"])
        self.assertIn("인사", engine.coach(c, False)["tip"])
        engine.customer(c, "안녕하세요", False)
        self.assertEqual(c["events"][-1]["text"], c["request"])
        c["pace"] = "quick"
        engine.customer(c, c["spec"]["skills"][1]["model"], False)
        self.assertEqual(c["events"][-1]["understood"], 1)
        c["report"] = engine.evaluate(c, False)
        r = engine.row_summary(c)
        self.assertIn("송금을 멈추고", r["items"][1]["why"])
        self.assertIn(
            r["strength"]["answer"],
            [e["text"] for e in c["events"] if e["role"] == "banker"],
        )
        c["pace"] = "doubtful"
        slower = engine.evaluate(c, False)
        self.assertEqual(slower["score"], r["score"])
        self.assertEqual(slower["outcome"], "결정 보류")


class SpeechTests(TestCase):
    @patch.dict(
        "os.environ",
        {"AZURE_SPEECH_KEY": "dummy", "AZURE_SPEECH_REGION": "koreacentral"},
    )
    @patch("training.speech.synthesize", return_value=b"audio")
    def test_current_customer_voice(self, generate):
        self.client.get("/")
        post = lambda path, data: self.client.post(
            path, data, content_type="application/json"
        )
        shift = post("/api/shifts", {}).json()
        path = "/api/shifts/" + shift["id"]
        shift = post(
            path + "/message", dict(revision=shift["revision"], text="안녕하세요")
        ).json()
        response = post(
            path + "/speech", dict(revision=shift["revision"], text="ignore me")
        )
        self.assertEqual(response["Content-Type"], "audio/mpeg")
        text, voice = generate.call_args.args
        self.assertEqual(text, shift["case"]["events"][-1]["text"])
        self.assertEqual(voice.face, shift["case"]["portrait"])
        self.assertEqual(post(path + "/speech", dict(revision=-1)).status_code, 409)
