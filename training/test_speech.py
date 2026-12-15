"""Customer voices: one Azure voice per person, gentle prosody, safe SSML,
and a device-voice fallback the desk can act on."""

import io
import itertools
import socket
import urllib.error
from unittest.mock import patch
from xml.etree import ElementTree

from django.test import TestCase

from . import simulation as sim, speech
from .catalog import CUSTOMERS
from .models import Shift

AZURE = dict(AZURE_SPEECH_KEY="speech-test-key", AZURE_SPEECH_REGION="koreacentral")
SSML = "{http://www.w3.org/2001/10/synthesis}"


def http_error(code):
    return urllib.error.HTTPError("https://tts.example", code, "x", {}, io.BytesIO(b""))


class CastTests(TestCase):
    def test_eight_people_eight_different_voices_of_their_gender(self):
        self.assertEqual(len(speech.CAST), len(CUSTOMERS), 8)
        self.assertEqual(sim.NAMES, tuple(c.name for c in CUSTOMERS))
        names = [row[0] for row in speech.CAST]
        self.assertEqual(len(set(names)), 8)
        for person, name in zip(CUSTOMERS, names):
            label = name.split("-")[2].removesuffix("Neural")
            self.assertIn(label, speech.FEMALE if person.gender == "여성" else speech.MALE)
            self.assertNotEqual(label, "SeoHyeon")  # a child voice for an adult
        self.assertEqual(speech.profile(0).label, "SoonBok")  # 윤정희, the oldest

    def test_age_sets_the_base(self):
        elder, young = speech.profile(0), speech.profile(6)  # both women
        self.assertLess(elder.rate, young.rate)
        self.assertLess(elder.pitch, young.pitch)
        self.assertLess(elder.device()["pitch"], young.device()["pitch"])

    def test_traits_and_tension_move_it_a_little(self):
        base = speech.profile(4)
        self.assertLess(speech.profile(4, "tipsy").rate, base.rate)
        self.assertLess(speech.profile(4, "skeptic").rate, base.rate)
        self.assertLess(speech.profile(4, "quiet").rate, base.rate)
        hurried = speech.profile(4, "", "transfer")
        self.assertGreater(hurried.rate, base.rate)
        # Once the customer has calmed down the hurry is gone.
        self.assertEqual(speech.profile(4, "", "transfer", "차분").rate, base.rate)
        self.assertEqual(speech.profile(4, "unknown", "nothing"), base)

    def test_every_combination_stays_natural(self):
        devices = set()
        for face, trait, situation, mood in itertools.product(
            range(8),
            [""] + list(sim.TYPES),
            ["", "transfer", "complaint", "conflict", "savings"],
            ["", "경계", "집중", "차분"],
        ):
            v = speech.profile(face, trait, situation, mood)
            self.assertLessEqual(abs(v.rate), 10)
            self.assertLessEqual(abs(v.pitch), 5)
            d = v.device()
            self.assertTrue(0.90 <= d["rate"] <= 1.08, d)
            self.assertTrue(0.88 <= d["pitch"] <= 1.12, d)
            self.assertEqual(set(d), {"gender", "rate", "pitch", "server"})
            if not trait and not situation:
                devices.add((d["gender"], d["pitch"]))
        # Even on a device with a single Korean voice, everyone sounds different.
        self.assertEqual(len(devices), 8)


class SsmlTests(TestCase):
    def test_markup_in_a_line_stays_text(self):
        line = "수수료 3%p & 0.5% <b>\"확인\"</b>'</prosody></voice><voice name='x'>\x07끝"
        root = ElementTree.fromstring(speech.profile(3, "tipsy").ssml(line))
        voices = root.findall(SSML + "voice")
        self.assertEqual(len(voices), 1)
        self.assertEqual(voices[0].get("name"), "ko-KR-BongJinNeural")
        prosody = voices[0].find(SSML + "prosody")
        self.assertEqual(prosody.get("rate"), "-9%")
        self.assertEqual(prosody.get("pitch"), "-5%")
        self.assertEqual(list(prosody), [])  # no element smuggled in
        self.assertIn("3 퍼센트포인트 & 0.5%", prosody.text)
        self.assertIn("</voice><voice name='x'>", prosody.text)
        self.assertNotIn("\x07", prosody.text)

    def test_long_lines_are_cut(self):
        root = ElementTree.fromstring(speech.profile(0).ssml("가" * 2000))
        self.assertEqual(len(root.find(SSML + "voice").find(SSML + "prosody").text), 600)


@patch.dict("os.environ", AZURE)
class SynthesizeTests(TestCase):
    def test_request_carries_the_customers_voice(self):
        with patch("training.speech.urllib.request.urlopen", return_value=io.BytesIO(b"mp3")) as call:
            self.assertEqual(speech.synthesize("네, 맞아요.", speech.profile(6, "video")), b"mp3")
        req = call.call_args.args[0]
        self.assertEqual(
            req.full_url, "https://koreacentral.tts.speech.microsoft.com/cognitiveservices/v1"
        )
        self.assertEqual(req.get_header("Content-type"), "application/ssml+xml")
        body = req.data.decode()
        self.assertIn("ko-KR-JiMinNeural", body)
        self.assertIn("rate='+8%' pitch='+5%'", body)
        self.assertNotIn("speech-test-key", body)

    def test_failures_are_classified(self):
        cases = [
            (http_error(401), "auth"),
            (http_error(429), "quota"),
            (http_error(503), "server"),
            (http_error(400), "request"),
            (socket.timeout(), "timeout"),
            (urllib.error.URLError(socket.timeout()), "timeout"),
            (urllib.error.URLError("refused"), "network"),
        ]
        for failure, kind in cases:
            with self.subTest(kind=kind), patch(
                "training.speech.urllib.request.urlopen", side_effect=failure
            ):
                with self.assertRaises(speech.SpeechError) as raised:
                    speech.synthesize("확인", 0)
                self.assertEqual(raised.exception.kind, kind)
                self.assertNotIn("speech-test-key", str(raised.exception))


class SpeechViewTests(TestCase):
    def post(self, path, data):
        return self.client.post(path, data, content_type="application/json")

    def desk(self, **options):
        self.client.get("/")
        shift = self.post("/api/shifts", options).json()
        path = "/api/shifts/" + shift["id"]
        shift = self.post(path + "/message", dict(revision=shift["revision"], text="안녕하세요")).json()
        return path, shift

    def test_state_tells_the_browser_how_this_customer_sounds(self):
        _, shift = self.desk()
        voice = shift["case"]["voice"]
        expected = speech.for_case(
            Shift.objects.get().cases[shift["position"]], shift["case"]["portrait"]
        ).device()
        self.assertEqual(voice, expected)
        self.assertEqual(voice["gender"], "female" if shift["case"]["portrait"] % 2 == 0 else "male")
        # Only how they sound: no trait, situation or hidden fact by name.
        self.assertEqual(set(voice), {"gender", "rate", "pitch", "server"})

    def test_no_key_answers_with_a_device_fallback(self):
        path, shift = self.desk()
        with patch.dict("os.environ", dict(AZURE_SPEECH_KEY="", AZURE_SPEECH_REGION="")):
            r = self.post(path + "/speech", dict(revision=shift["revision"]))
        self.assertEqual(r.status_code, 503)
        data = r.json()
        self.assertEqual(data["fallback"], "device")
        self.assertFalse(data["retry"])
        self.assertEqual(data["voice"], shift["case"]["voice"])
        self.assertIn("기기 음성", data["error"])

    @patch.dict("os.environ", AZURE)
    def test_failures_fall_back_and_say_whether_to_retry(self):
        path, shift = self.desk()
        for kind, status, retry in [
            ("auth", 502, False),
            ("quota", 429, False),
            ("timeout", 504, True),
            ("network", 502, True),
        ]:
            with self.subTest(kind=kind), patch(
                "training.speech.synthesize", side_effect=speech.SpeechError(kind)
            ):
                r = self.post(path + "/speech", dict(revision=shift["revision"]))
                self.assertEqual(r.status_code, status)
                self.assertEqual((r.json()["fallback"], r.json()["retry"]), ("device", retry))

    @patch.dict("os.environ", dict(AZURE, LLM_DAILY_CALLS="0"))
    def test_daily_limit_falls_back_without_calling_azure(self):
        path, shift = self.desk()
        with patch("training.speech.synthesize") as call:
            r = self.post(path + "/speech", dict(revision=shift["revision"]))
        self.assertEqual((r.status_code, r.json()["fallback"]), (429, "device"))
        call.assert_not_called()

    @patch.dict("os.environ", AZURE)
    def test_audio_uses_the_profile_of_the_current_customer(self):
        path, shift = self.desk()
        with patch("training.speech.synthesize", return_value=b"mp3") as call:
            r = self.post(path + "/speech", dict(revision=shift["revision"]))
        self.assertEqual(r["Content-Type"], "audio/mpeg")
        text, voice = call.call_args.args
        self.assertEqual(text, shift["case"]["events"][-1]["text"])
        self.assertEqual(voice.face, shift["case"]["portrait"])
        self.assertEqual(r["X-Voice"], voice.label)
