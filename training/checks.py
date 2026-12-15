"""Warn at startup when external services are only half configured.

A half-filled .env silently falls back to the local engine, which is easy to
mistake for a working AI path during a demo. Values are never printed.
"""

import math
import os
import re
from urllib.parse import urlparse
from django.core.checks import Warning, register


def filled(name):
    return bool(os.getenv(name, "").strip())


@register()
def external_services(app_configs, **kwargs):
    found = []
    if filled("LLM_API_KEY") and not filled("LLM_MODEL"):
        found.append(
            Warning(
                "LLM_API_KEY는 있지만 LLM_MODEL이 비어 있어 AI가 꺼진 상태입니다.",
                hint="사용할 모델 이름을 LLM_MODEL에 입력하세요. 지금은 로컬 엔진만 동작합니다.",
                id="bankrole.W001",
            )
        )
    if filled("LLM_MODEL") and not filled("LLM_API_KEY"):
        found.append(
            Warning(
                "LLM_MODEL은 있지만 LLM_API_KEY가 비어 있어 AI가 꺼진 상태입니다.",
                id="bankrole.W002",
            )
        )
    base = os.getenv("LLM_BASE_URL", "").strip()
    if base:
        url = urlparse(base)
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if url.scheme != "https" and not (url.scheme == "http" and local):
            found.append(
                Warning(
                    "LLM_BASE_URL은 https 주소여야 합니다.",
                    hint="키가 암호화되지 않은 연결로 전송될 수 있습니다.",
                    id="bankrole.W003",
                )
            )
    if filled("AZURE_SPEECH_KEY") and not re.fullmatch(
        "[a-z0-9]+", os.getenv("AZURE_SPEECH_REGION", "").strip()
    ):
        found.append(
            Warning(
                "AZURE_SPEECH_REGION이 비었거나 형식이 달라 서버 음성이 꺼진 상태입니다.",
                hint="예: koreacentral (소문자, 공백 없음)",
                id="bankrole.W004",
            )
        )
    for name in ("LLM_DAILY_CALLS",):
        value = os.getenv(name, "").strip()
        if value and not value.isdigit():
            found.append(
                Warning(name + "는 0 이상의 정수여야 합니다. 기본값 100을 사용합니다.", id="bankrole.W005")
            )
    value = os.getenv("LLM_TIMEOUT", "").strip()
    if value:
        try:
            ok = math.isfinite(float(value)) and 5 <= float(value) <= 50
        except ValueError:
            ok = False
        if not ok:
            found.append(
                Warning("LLM_TIMEOUT은 5~50초 사이 숫자여야 합니다.", id="bankrole.W006")
            )
    return found
