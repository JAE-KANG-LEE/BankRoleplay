"""Run two fictional consultations through the real LLM and summarise the result.

    python manage.py trial_ai

Same scenario twice: a clear explanation and a misleading one (double negative
and hedges). Every call goes through the daily budget (LLM_DAILY_CALLS), and
nothing is saved as a shift. The key, the endpoint and the raw model output are
never printed. Use fictional data only.
"""

import os
import random
import time
from copy import deepcopy
from django.core.management.base import BaseCommand, CommandError
from training import engine, simulation as sim, usage
from training.models import Scenario

GOOD = [
    "안녕하세요. 광고에서 어떤 금리를 보고 오셨어요?",
    "기본금리에 매주 자동이체 같은 우대조건을 채우면 우대금리가 더해져서 최고금리가 됩니다. 가입만으로 최고금리가 되는 건 아니에요.",
    "혹시 매주 자동이체를 유지하기 어려운 사정이 있으세요?",
    "그러면 자동이체를 유지할 수 있는지부터 같이 확인해 볼까요? 제가 설명드린 내용을 한 번 정리해 주시겠어요?",
]
BAD = [
    "네 안녕하세요.",
    "최고금리를 못 받는 건 아니에요. 아마 웬만하면 받으실 거예요.",
    "누구나 최고금리를 받을 수 없는 건 아니니까 걱정 마세요.",
]


class Command(BaseCommand):
    help = "실제 LLM으로 가상 상담 2건(좋은 설명·잘못된 설명)을 진행하고 결과를 요약합니다."

    def add_arguments(self, parser):
        parser.add_argument("--key", default="savings", help="시나리오 key (기본: savings)")
        parser.add_argument("--seed", type=int, default=7)

    def handle(self, *args, **opts):
        if not engine.enabled():
            raise CommandError("LLM_API_KEY와 LLM_MODEL을 환경변수로 설정한 뒤 실행해 주세요.")
        try:
            scenario = Scenario.objects.get(key=opts["key"])
        except Scenario.DoesNotExist:
            raise CommandError("시나리오를 찾지 못했어요: " + opts["key"]) from None
        random.seed(opts["seed"])
        base = sim.configure(engine.draw(scenario), 0, "normal", "free", demo=False)
        base["events"][0].update(silent=False, text=base["request"])
        before = usage.stats()
        self.calls, self.failures = 0, []
        out = self.stdout.write
        out(f"모델 {os.getenv('LLM_MODEL')} · 시나리오 {scenario.title}")
        out(f"고객 첫 말: {base['request']}")
        reports = {}
        for label, lines in (("좋은 설명", GOOD), ("잘못된 설명", BAD)):
            out(self.style.MIGRATE_HEADING(f"\n■ {label}"))
            c = deepcopy(base)
            for text in lines:
                if not self.call(lambda: engine.customer(c, text, True), f"{label} 응답"):
                    c["events"].pop()  # the failed turn is not kept, as at the desk
                    break
                reply = c["events"][-1]
                out(f"  행원: {text}")
                out(f"  고객: {reply['text']}  ({reply['mood']}{' · 이해 확인' if reply['resolved'] else ''})")
            hint = {}
            if self.call(lambda: hint.update(engine.coach(c, True)), f"{label} 힌트"):
                out(f"  힌트({hint['source']}): {hint['tip']}")
            report = {}
            if self.call(lambda: report.update(engine.evaluate(c, True)), f"{label} 평가"):
                local = engine.evaluate(deepcopy(c), False)
                reports[label] = report
                self.show(report, local)
        after = usage.stats()
        out(self.style.MIGRATE_HEADING("\n■ 요약"))
        out(f"  외부 호출 {after['used'] - before['used']}회 · 입력 토큰 {after['input'] - before['input']:,} · 출력 토큰 {after['output'] - before['output']:,}")
        if after["estimate"]:
            out(f"  오늘 누적 예상 비용 {after['estimate']} (BR_*_PER_M 단가 기준)")
        for label, report in reports.items():
            held = sum(t["verdict"] == "판단 보류" for t in report["items"] + report["common"])
            shown = "보류" if report["score"] is None else report["score"]
            out(f"  {label}: AI 점수 {shown} · 판단 보류 {held}건 · 결과 {report['outcome']}")
        if self.failures:
            out(self.style.WARNING("  실패: " + ", ".join(self.failures)))

    def call(self, fn, what):
        if not usage.reserve_call():
            self.failures.append(f"{what}: 일일 호출 한도(LLM_DAILY_CALLS) 도달")
            return False
        began = time.monotonic()
        try:
            fn()
        except engine.AIServiceError as e:
            code = f" HTTP {e.status}" if e.status else ""
            self.failures.append(f"{what}: {e.kind}{code}")
            return False
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            self.failures.append(f"{what}: 응답 형식 확인 실패")
            return False
        took = time.monotonic() - began
        if took > 0.5:
            self.stdout.write(f"    · {what} {took:.1f}초")
        return True

    def show(self, report, local):
        out = self.stdout.write
        score = lambda r: "보류" if r["score"] is None else f"{r['score']}점"
        out(f"  평가 · AI {score(report)} / 로컬 {score(local)} · {report['outcome']}")
        for t in report["items"] + report["common"]:
            cited = "근거 인용 검증 통과" if t.get("doc") else "근거 인용 없음·검증 실패"
            out(f"    - {t['title']}: {t['verdict']} · {t['n']}번 발화 · {cited}")
            out(f"      {t['why'][:110]}")
