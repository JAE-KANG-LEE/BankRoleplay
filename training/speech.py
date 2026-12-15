"""Korean speech for the current fictional customer.

Each of the eight customers has a fixed Azure neural voice. Age sets a base
speaking rate and pitch; a session trait (simulation.TYPES) and a tense
situation nudge it a little. The total stays inside RATE_LIMIT / PITCH_LIMIT
so nobody sounds like a cartoon. The same profile also yields the settings the
browser uses when there is no server voice (Voice.device()).
"""

from dataclasses import dataclass
import logging
import os
import re
import socket
import urllib.error
import urllib.request
from xml.sax.saxutils import escape, quoteattr

from .catalog import CUSTOMERS

log = logging.getLogger("bankrole.speech")

RATE_LIMIT = 10  # percent, either way
PITCH_LIMIT = 5  # percent, either way
DEVICE_RATE = (0.90, 1.08)  # SpeechSynthesisUtterance.rate per customer
DEVICE_PITCH = (0.88, 1.12)  # SpeechSynthesisUtterance.pitch per customer
MAX_CHARS = 600  # one customer line; longer text is never a single turn

FEMALE = ("SunHi", "JiMin", "YuJin", "SoonBok", "SeoHyeon")
MALE = ("InJoon", "Hyunsu", "BongJin", "GookMin")

# Same order as catalog.CUSTOMERS.
# (Azure voice, own rate %, own pitch %, device pitch before traits)
CAST = (
    ("ko-KR-SoonBokNeural", 0, 0, 0.92),  # 윤정희 · 여성 어르신
    ("ko-KR-HyunsuNeural", 1, 0, 1.04),  # 강재민 · 남성 청년
    ("ko-KR-YuJinNeural", 0, 0, 1.06),  # 김현정 · 여성 청년(30대)
    ("ko-KR-BongJinNeural", 0, -1, 0.88),  # 박상호 · 남성 중장년
    ("ko-KR-SunHiNeural", -1, -1, 0.98),  # 김미영 · 여성 중장년
    ("ko-KR-GookMinNeural", 3, 0, 0.94),  # 오준석 · 남성 중장년(40대)
    ("ko-KR-JiMinNeural", 1, 1, 1.12),  # 서지안 · 여성 청년
    ("ko-KR-InJoonNeural", -2, 0, 1.00),  # 문도현 · 남성 청년(30대)
)

# (rate %, pitch %)
AGE = {"청년": (3, 2), "중장년": (-2, -2), "어르신": (-6, -2)}
TRAITS = {
    "skeptic": (-3, -1),  # 의심이 많음: 또박또박 끊어서
    "expert": (2, -1),  # 금융 전문가: 빠르고 건조하게
    "tipsy": (-7, -2),  # 술을 마심: 느리고 처지게
    "video": (4, 2),  # 유튜브 맹신: 들떠서
    "quiet": (-4, -2),  # 말이 적음: 작고 느리게
}
# Tension from the situation fades once the customer has calmed down.
SITUATIONS = {"transfer": (5, 2), "complaint": (3, 2), "conflict": (2, 1)}
CALM = "차분"

CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


class SpeechError(OSError):
    """Azure failure, classified for the desk; never carries the key or text.

    kind is one of: timeout, auth, quota, server, network, request, empty.
    """

    def __init__(self, kind, status=None):
        super().__init__(kind)
        self.kind = kind
        self.status = status


def clamp(value, low, high):
    return max(low, min(high, value))


@dataclass(frozen=True)
class Voice:
    face: int
    name: str  # Azure voice name
    gender: str  # female | male
    rate: int  # percent, already limited
    pitch: int  # percent, already limited
    device_pitch: float

    @property
    def label(self):
        return self.name.split("-")[2].removesuffix("Neural")

    def ssml(self, text):
        prosody = f"<prosody rate='{self.rate:+d}%' pitch='{self.pitch:+d}%'>"
        return (
            "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' "
            f"xml:lang='ko-KR'><voice name={quoteattr(self.name)}>"
            f"{prosody}{escape(spoken(text))}</prosody></voice></speak>"
        )

    def device(self):
        """Browser fallback: no voice name, only how this person should sound."""
        return dict(
            gender=self.gender,
            rate=round(clamp(1 + self.rate / 100, *DEVICE_RATE), 2),
            pitch=round(clamp(self.device_pitch, *DEVICE_PITCH), 2),
            server=self.label,
        )


def spoken(text):
    text = CONTROL.sub("", str(text))[:MAX_CHARS]
    return re.sub(r"%\s*p(?![a-z])", " 퍼센트포인트", text, flags=re.I)


def profile(face, trait="", situation="", mood=""):
    face = face % len(CAST) if isinstance(face, int) else 0
    name, own_rate, own_pitch, device_pitch = CAST[face]
    age_rate, age_pitch = AGE[CUSTOMERS[face].age]
    extra_rate, extra_pitch = TRAITS.get(trait, (0, 0))
    if mood != CALM:
        tense_rate, tense_pitch = SITUATIONS.get(situation, (0, 0))
        extra_rate += tense_rate
        extra_pitch += tense_pitch
    return Voice(
        face=face,
        name=name,
        gender="female" if CUSTOMERS[face].gender == "여성" else "male",
        rate=clamp(age_rate + own_rate + extra_rate, -RATE_LIMIT, RATE_LIMIT),
        pitch=clamp(age_pitch + own_pitch + extra_pitch, -PITCH_LIMIT, PITCH_LIMIT),
        # The device voice already sounds its age; only the session's
        # trait and tension move it, by the same percentage.
        device_pitch=device_pitch * (1 + extra_pitch / 100),
    )


def for_case(c, face):
    """The voice of the customer in case c, as they sound right now."""
    last = c["events"][-1] if c.get("events") else {}
    return profile(face, c.get("personality", ""), c.get("key", ""), last.get("mood", ""))


def configured():
    return bool(
        os.getenv("AZURE_SPEECH_KEY", "").strip()
        and re.fullmatch("[a-z0-9]+", os.getenv("AZURE_SPEECH_REGION", "").strip())
    )


def synthesize(text, voice=0):
    if not isinstance(voice, Voice):
        voice = profile(voice)
    region = os.environ["AZURE_SPEECH_REGION"].strip()
    request = urllib.request.Request(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        data=voice.ssml(text).encode(),
        headers={
            "Ocp-Apim-Subscription-Key": os.environ["AZURE_SPEECH_KEY"].strip(),
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
            "User-Agent": "BankRoleplay",
        },
    )
    # Every failure is a SpeechError (an OSError); the view answers with a
    # device-voice fallback. An empty body would otherwise play silence.
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            audio = response.read()
    except urllib.error.HTTPError as e:
        kind = (
            "auth"
            if e.code in (401, 403)
            else "quota"
            if e.code == 429
            else "server"
            if e.code >= 500
            else "request"
        )
        log.warning("Speech call failed: %s (HTTP %s, %s)", kind, e.code, voice.label)
        raise SpeechError(kind, e.code) from None
    except (TimeoutError, socket.timeout):
        log.warning("Speech call timed out (%s)", voice.label)
        raise SpeechError("timeout") from None
    except urllib.error.URLError as e:
        timed_out = isinstance(e.reason, (TimeoutError, socket.timeout))
        kind = "timeout" if timed_out else "network"
        log.warning("Speech call failed: %s (%s)", kind, voice.label)
        raise SpeechError(kind) from None
    except OSError:
        log.warning("Speech call failed: network (%s)", voice.label)
        raise SpeechError("network") from None
    if not audio:
        log.warning("Speech call returned no audio (%s)", voice.label)
        raise SpeechError("empty")
    return audio
