"""Related-term suggestions: on request only, from visible customer speech only."""

from django.test import TestCase, Client
from . import engine
from .models import FinancialTerm, Shift


def entries():
    return list(
        FinancialTerm.objects.values(
            "key", "title", "description", "topic", "organization", "source_id", "as_of"
        )
    )


def case(*events, hidden="대포통장으로 보내라고 했어요."):
    return dict(
        hidden=hidden,
        events=[dict(role=r, text=t, silent=s) for r, t, s in events],
    )


class SuggestTermsTests(TestCase):
    def titles(self, c):
        return [t["title"] for t in engine.suggest_terms(c, entries())["terms"]]

    def test_matches_the_last_customer_line(self):
        found = engine.suggest_terms(
            case(("customer", "펀드 환매하면 돈은 언제 들어와요?", False)), entries()
        )
        self.assertEqual([t["title"] for t in found["terms"]], ["펀드", "환매"])
        self.assertTrue(found["latest"])
        self.assertTrue(all(t["organization"] and t["as_of"] for t in found["terms"]))
        self.assertLessEqual(
            len(self.titles(case(("customer", "예금자보호가 되나요? 펀드 환매 대출 금리", False)))), 3
        )

    def test_never_uses_hidden_fact_or_banker_words(self):
        c = case(
            ("customer", "펀드 환매하면 돈은 언제 들어와요?", False),
            ("banker", "보이스피싱이나 대포통장일 수 있어요.", False),
        )
        titles = self.titles(c)
        self.assertNotIn("대포통장", titles)
        self.assertNotIn("보이스피싱", titles)

    def test_silent_customer_and_fallback(self):
        silent = engine.suggest_terms(
            case(("customer", "고객이 번호표를 내밀고 기다립니다.", True)), entries()
        )
        self.assertEqual(silent["terms"], [])
        self.assertIn("방문 이유", silent["note"])
        back = engine.suggest_terms(
            case(
                ("customer", "이거 만기 지나면 예전 금리 그대로 다시 들어가는 거죠?", False),
                ("banker", "자동 재예치 조건을 볼게요.", False),
                ("customer", "네… 조금 더 설명해 주세요.", False),
            ),
            entries(),
        )
        self.assertFalse(back["latest"])
        self.assertIn("금리", [t["title"] for t in back["terms"]])
        none = engine.suggest_terms(case(("customer", "네… 조금 더 설명해 주세요.", False)), entries())
        self.assertEqual(none["terms"], [])
        self.assertIn("직접 검색", none["note"])

    def test_glued_short_words_and_everyday_words_are_ignored(self):
        self.assertEqual(self.titles(case(("customer", "지금 보이는 버튼 이름부터 확인할까요?", False))), [])
        self.assertEqual(self.titles(case(("customer", "밀린 업무가 빨리 끝날까요?", False))), [])


class SuggestEndpointTests(TestCase):
    def setUp(self):
        self.client.get("/")
        self.s = self.client.post(
            "/api/shifts", dict(mode="practice", key="fund"), content_type="application/json"
        ).json()
        self.url = "/api/read/" + self.s["id"] + "/terms"

    def test_owner_only_read_only_and_closed_after_report(self):
        before = Shift.objects.get(pk=self.s["id"])
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertLessEqual(len(r.json()["terms"]), 3)
        self.assertEqual(r.json()["revision"], before.revision)
        after = Shift.objects.get(pk=self.s["id"])
        self.assertEqual((after.revision, after.cases), (before.revision, before.cases))
        self.assertNotIn(before.cases[0]["hidden"], r.content.decode())
        self.assertEqual(self.client.post(self.url).status_code, 405)
        other = Client()
        other.get("/")
        self.assertEqual(other.get(self.url).status_code, 404)
        path = "/api/shifts/" + self.s["id"] + "/"
        s = self.client.post(
            path + "message", dict(revision=0, text="언제 쓰실 돈인가요?"), content_type="application/json"
        ).json()
        self.client.post(path + "finish", dict(revision=s["revision"]), content_type="application/json")
        self.assertEqual(self.client.get(self.url).status_code, 409)
