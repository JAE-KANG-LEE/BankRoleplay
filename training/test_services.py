"""External LLM/speech paths: real-call wiring and failure classes."""

import io
import json
import socket
import urllib.error
from io import StringIO
from unittest.mock import patch
from django.core.checks import run_checks
from django.core.management import call_command
from django.test import TestCase
from . import engine, speech, usage
from .models import Scenario, Shift

AI_ENV = dict(LLM_API_KEY="test-key", LLM_MODEL="test-model", LLM_BASE_URL="https://llm.example/v1")


def reply(content, usage_block=None):
    body = dict(choices=[dict(message=dict(content=content))], usage=usage_block or {})
    return io.BytesIO(json.dumps(body).encode())


def http_error(code):
    return urllib.error.HTTPError("https://llm.example", code, "x", {}, io.BytesIO(b"{}"))


@patch.dict("os.environ", AI_ENV)
class GenerateTests(TestCase):
    def test_real_call_wiring_and_fenced_json(self):
        with patch("training.engine.urllib.request.urlopen") as call:
            call.return_value = reply('설명입니다.\n```json\n{"text": "네"}\n```', dict(prompt_tokens=3))
            self.assertEqual(engine.generate("지시", {"a": 1}), {"text": "네"})
        req = call.call_args.args[0]
        self.assertEqual(req.full_url, "https://llm.example/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(json.loads(req.data)["model"], "test-model")
        self.assertNotIn("response_format", json.loads(req.data))
        self.assertEqual(call.call_args.kwargs["timeout"], 35.0)
        self.assertEqual(usage.stats()["input"], 0)  # no budget row yet: record is a no-op

    def test_failures_are_classified(self):
        cases = [
            (http_error(401), "auth"),
            (http_error(429), "quota"),
            (http_error(503), "server"),
            (http_error(400), "request"),
            (TimeoutError(), "timeout"),
            (socket.timeout(), "timeout"),
            (urllib.error.URLError(TimeoutError()), "timeout"),
            (urllib.error.URLError(OSError("dns")), "network"),
        ]
        for exc, kind in cases:
            with patch("training.engine.urllib.request.urlopen", side_effect=exc):
                with self.assertRaises(engine.AIServiceError) as ctx:
                    engine.generate("지시", {})
            self.assertEqual(ctx.exception.kind, kind, exc)
        for content in ("[1, 2]", "JSON 없음", None):
            with patch("training.engine.urllib.request.urlopen", return_value=reply(content)):
                with self.assertRaises(engine.AIServiceError) as ctx:
                    engine.generate("지시", {})
            self.assertEqual(ctx.exception.kind, "format")

    def test_timeout_setting_is_clamped(self):
        for value, expected in (("abc", 35.0), ("1", 5.0), ("200", 50.0), ("20", 20.0), ("nan", 35.0)):
            with patch.dict("os.environ", dict(LLM_TIMEOUT=value)):
                self.assertEqual(engine.timeout(), expected)


@patch.dict("os.environ", AI_ENV)
class DeskFailureTests(TestCase):
    def setUp(self):
        self.client.get("/")
        self.s = self.post("/api/shifts", mode="practice", key="savings").json()
        self.path = "/api/shifts/" + self.s["id"] + "/"

    def post(self, url, **data):
        return self.client.post(url, data, content_type="application/json")

    def test_ai_message_uses_external_engine(self):
        content = json.dumps(dict(understood=False, text="자동이체가 뭔가요?", mood="집중", revealed=False))
        with patch("training.engine.urllib.request.urlopen", return_value=reply(content)):
            r = self.post(self.path + "message", revision=0, ai=True, text="어떤 금리를 보셨어요?")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["case"]["events"][-1]["engine"], "AI")
        self.assertEqual(r.json()["case"]["events"][-1]["text"], "자동이체가 뭔가요?")

    def test_failure_message_keeps_draft_and_state(self):
        for kind, status in (("timeout", 504), ("auth", 503), ("quota", 503), ("network", 502), ("format", 502)):
            with patch("training.engine.generate", side_effect=engine.AIServiceError(kind)):
                r = self.post(self.path + "message", revision=0, ai=True, text="설명 드릴게요")
            self.assertEqual(r.status_code, status, kind)
            self.assertIn("작성한 답변은 그대로", r.json()["error"])
            self.assertIn("로컬로 계속하기", r.json()["error"])
        shift = Shift.objects.get(pk=self.s["id"])
        self.assertEqual(shift.revision, 0)
        self.assertEqual(len(shift.cases[0]["events"]), 1)
        # Local mode still works right after the failures.
        r = self.post(self.path + "message", revision=0, ai=False, text="설명 드릴게요")
        self.assertEqual(r.status_code, 200)

    def test_finish_failure_mentions_transcript(self):
        r = self.post(self.path + "message", revision=0, text="어떤 금리를 보셨어요?").json()
        with patch("training.engine.generate", side_effect=engine.AIServiceError("server")):
            f = self.post(self.path + "finish", revision=r["revision"], ai=True)
        self.assertEqual(f.status_code, 502)
        self.assertIn("대화 기록은 그대로", f.json()["error"])

    def test_hint_falls_back_on_service_error(self):
        self.post(self.path + "message", revision=0, text="어떤 금리를 보셨어요?")
        with patch("training.engine.generate", side_effect=engine.AIServiceError("timeout")):
            r = self.post(self.path + "hint", revision=1, ai=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["source"], "기본 코치")


class SettingsChecksTests(TestCase):
    def ids(self, **env):
        with patch.dict("os.environ", env):
            return {w.id for w in run_checks() if w.id.startswith("bankrole.")}

    def test_half_configured_services_warn(self):
        self.assertIn("bankrole.W001", self.ids(LLM_API_KEY="k", LLM_MODEL=""))
        self.assertIn("bankrole.W002", self.ids(LLM_API_KEY="", LLM_MODEL="m"))
        self.assertIn("bankrole.W003", self.ids(LLM_BASE_URL="http://api.example/v1"))
        self.assertNotIn("bankrole.W003", self.ids(LLM_BASE_URL="http://localhost:11434/v1"))
        self.assertIn("bankrole.W004", self.ids(AZURE_SPEECH_KEY="k", AZURE_SPEECH_REGION="Korea Central"))
        self.assertIn("bankrole.W005", self.ids(LLM_DAILY_CALLS="백"))
        with patch.dict("os.environ", dict(LLM_DAILY_CALLS="백")):
            self.assertEqual(usage.stats()["limit"], 100)

    def test_empty_speech_is_an_error(self):
        env = dict(AZURE_SPEECH_KEY="k", AZURE_SPEECH_REGION="koreacentral")
        with patch.dict("os.environ", env), patch(
            "training.speech.urllib.request.urlopen", return_value=io.BytesIO(b"")
        ):
            with self.assertRaises(OSError):
                speech.synthesize("확인", 0)


@patch.dict("os.environ", AI_ENV)
class TrialCommandTests(TestCase):
    def test_trial_runs_both_conversations_without_printing_secrets(self):
        from io import StringIO
        from django.core.management import call_command

        def fake(prompt, data):
            if "rubrics" in data:
                return dict(items=[
                    dict(title=r["title"], verdict="부분 충족", n=data["history"][1]["n"],
                         answer=data["history"][1]["text"], doc=0, quote=r["docs"][0]["text"][:12],
                         why="모의 판정", example="모의 예시")
                    for r in data["rubrics"]])
            if "history" in data and "request" not in data:
                return dict(tip="조건을 물어보세요", reason="모의", example="어떤 조건인가요?")
            return dict(understood=False, text="모의 고객 답변", mood="집중", revealed=False)

        out = StringIO()
        with patch("training.engine.generate", side_effect=fake):
            call_command("trial_ai", stdout=out)
        text = out.getvalue()
        self.assertIn("■ 좋은 설명", text)
        self.assertIn("■ 잘못된 설명", text)
        self.assertIn("외부 호출", text)
        self.assertNotIn("test-key", text)
        self.assertNotIn("llm.example", text)
