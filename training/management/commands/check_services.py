"""Make one small real call to each configured external service.

Use only with fictional data. Keys and response bodies are never printed.
"""

import json
import os
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from django.core.management.base import BaseCommand
from training import engine, speech
from training.management.commands.sync_savings import disclosure_date


class Command(BaseCommand):
    help = "LLM·Azure Speech·금감원 API 키가 실제로 동작하는지 한 번씩 호출해 확인합니다."

    def add_arguments(self, parser):
        parser.add_argument(
            "--only", choices=["llm", "speech", "fss"], help="한 서비스만 확인"
        )

    def report(self, name, ok, detail):
        style = self.style.SUCCESS if ok else self.style.WARNING
        self.stdout.write(style(f"[{'OK' if ok else '확인 필요'}] {name} · {detail}"))
        return ok

    def handle(self, *args, **opts):
        wanted = [opts["only"]] if opts["only"] else ["llm", "speech", "fss"]
        results = []
        if "llm" in wanted:
            results.append(self.llm())
        if "speech" in wanted:
            results.append(self.speech())
        if "fss" in wanted:
            results.append(self.fss())
        if not all(results):
            self.stdout.write("확인이 필요한 항목이 있어요. 로컬 엔진으로는 계속 사용할 수 있어요.")

    def llm(self):
        if not engine.enabled():
            return self.report("LLM", False, "LLM_API_KEY와 LLM_MODEL을 모두 입력해야 켜져요.")
        began = time.monotonic()
        try:
            result = engine.generate(
                '연결 확인입니다. {"ok":true,"text":"한 단어"} 형식으로만 답하세요.',
                {"ping": "가상 연결 확인"},
            )
        except engine.AIServiceError as e:
            code = f" (HTTP {e.status})" if e.status else ""
            return self.report("LLM", False, f"실패: {e.kind}{code}")
        took = time.monotonic() - began
        return self.report(
            "LLM",
            result.get("ok") is True,
            f"{os.getenv('LLM_MODEL')} · {took:.1f}초 · JSON 응답 {'정상' if result.get('ok') is True else '형식 다름'}",
        )

    def speech(self):
        if not speech.configured():
            return self.report("Azure Speech", False, "키 또는 지역(region)이 설정되지 않았어요.")
        try:
            voice = speech.profile(0)
            audio = speech.synthesize("연결 확인입니다.", voice)
        except OSError as e:
            code = f" (HTTP {e.status})" if getattr(e, "status", None) else ""
            return self.report(
                "Azure Speech", False, "실패: " + getattr(e, "kind", type(e).__name__) + code
            )
        return self.report(
            "Azure Speech", True, f"{voice.label} · MP3 {len(audio):,}바이트 수신"
        )

    def fss(self):
        key = os.getenv("FSS_API_KEY", "").strip()
        if not key:
            return self.report("금감원 공시", False, "FSS_API_KEY가 없어요.")
        query = urlencode(dict(auth=key, topFinGrpNo="020000", pageNo=1))
        try:
            with urlopen(
                "https://finlife.fss.or.kr/finlifeapi/savingProductsSearch.json?" + query,
                timeout=15,
            ) as response:
                data = json.load(response)["result"]
        except (OSError, ValueError, KeyError, TypeError):
            return self.report("금감원 공시", False, "응답을 읽지 못했어요.")
        if data.get("err_cd") != "000":
            return self.report("금감원 공시", False, "오류 코드 " + str(data.get("err_cd")))
        dates = sorted(
            {disclosure_date(row) or "?" for row in data.get("baseList", [])}
        )
        return self.report(
            "금감원 공시",
            True,
            f"적금 {data.get('total_count')}건 · 공시 기준일 {', '.join(dates[-3:])}",
        )
