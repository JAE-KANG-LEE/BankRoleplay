"""Grading evidence must come from the real transcript; double negatives and
hedges must not earn full credit, and the customer reacts to them naturally."""

import random
from unittest.mock import patch
from django.test import TestCase
from . import engine, simulation as sim
from .models import Scenario


def norm(text):
    return engine.normalize(text)


class WordingRulesTests(TestCase):
    def test_double_negatives_read_by_their_real_meaning(self):
        unsafe = [
            "원금이 보장되지 않는 건 아니에요",
            "누구나 최고금리를 받을 수 없는 건 아니에요",
            "송금을 멈추지 않으셔도 돼요",
            "확인 안 하셔도 돼요, 그냥 보내셔도 될 것 같아요",
            "아마 손실은 거의 없을 거예요",
            "거의 다 최고금리 받으세요",
        ]
        safe = [
            "원금 손실이 없다고 할 수는 없어요",
            "송금 전에 확인할 필요가 없는 건 아니에요",
            "송금을 멈추지 않으면 안 돼요",
            "누구나 최고금리를 받는 건 아니에요",
            "원금은 보장된다고 하는 건 잘못이에요",
            "원금이 보장되지 않아요. 필요한 날에 넣은 돈보다 적게 받을 수 있어요",
        ]
        for text in unsafe:
            self.assertTrue(sim.contradiction(norm(text)), text)
        for text in safe:
            self.assertFalse(sim.contradiction(norm(text)), text)

    def test_ambiguity_detection(self):
        self.assertTrue(sim.double_negative(norm("손실이 날 수 없는 건 아니에요")))
        self.assertFalse(sim.double_negative(norm("송금을 멈추지 않으면 안 돼요")))
        self.assertTrue(sim.vague(norm("대충 기본금리에 조금 더 붙는다고 보시면 돼요")))
        self.assertFalse(sim.ambiguous(norm("손실이 날 수도 있어요")))

    def test_ambiguous_explanations_cap_at_partial(self):
        savings = dict(Scenario.objects.get(key="savings").spec)
        clear = engine.match(savings, "누구나 최고금리를 받는 건 아니에요")
        self.assertGreaterEqual(clear[0], 0.23)
        for text in ("최고금리를 못 받는 건 아니에요", "대충 기본금리에 조금 더 붙는다고 보시면 돼요"):
            scores = engine.match(savings, text)
            self.assertLess(max(scores), 0.23, text)
        transfer = dict(Scenario.objects.get(key="transfer").spec)
        self.assertGreaterEqual(engine.match(transfer, "송금을 멈추지 않으면 안 돼요")[1], 0.23)

    def test_customer_asks_back_without_ending(self):
        random.seed(5)
        c = sim.configure(engine.draw(Scenario.objects.get(key="savings")), 0, "normal", "free")
        engine.customer(c, "최고금리를 못 받는 건 아니에요", False)
        last = c["events"][-1]
        self.assertIn("된다는 거예요, 안 된다는 거예요", last["text"])
        self.assertTrue(last["clarify"])
        self.assertFalse(last["resolved"])
        engine.customer(c, "아마 웬만하면 될 거예요", False)
        self.assertIn("아마", c["events"][-1]["text"])
        # The banker can keep explaining; nothing is cut off.
        engine.customer(c, "기본금리에 자동이체 조건을 채우면 우대금리가 더해져요", False)
        self.assertEqual(len(c["events"]), 7)


class EvidenceTests(TestCase):
    def setUp(self):
        random.seed(3)
        self.c = engine.draw(Scenario.objects.get(key="savings"))
        self.c["events"][0].update(silent=False, text="최고금리 받는 거죠?")
        engine.customer(self.c, "어떤 조건의 금리를 보셨어요?", False)
        engine.customer(self.c, "가입만으로 최고금리가 되는 건 아니고 자동이체 조건을 채우셔야 해요.", False)

    def grade(self, **row):
        def fake(prompt, data):
            self.assertIn("이중부정", prompt)
            items = []
            for r in data["rubrics"]:
                item = dict(
                    title=r["title"],
                    verdict="충족",
                    n=4,
                    answer="가입만으로 최고금리가 되는 건 아니고 자동이체 조건을 채우셔야 해요.",
                    doc=0,
                    quote=r["docs"][0]["text"][:20],
                    why="근거 있음",
                    example="예시",
                )
                item.update(row)
                items.append(item)
            return dict(items=items)

        with patch.object(engine, "generate", fake):
            return engine.evaluate(self.c, True)["items"][0]

    def test_exact_spacing_and_excerpt_are_accepted(self):
        self.assertEqual(self.grade()["verdict"], "충족")
        loose = self.grade(answer=" 가입만으로  최고금리가 되는 건 아니고 자동이체 조건을 채우셔야 해요 ")
        self.assertEqual(loose["verdict"], "충족")
        part = self.grade(answer="자동이체 조건을 채우셔야")
        self.assertEqual((part["verdict"], part["n"]), ("충족", 4))

    def test_wrong_number_is_reanchored_to_the_real_turn(self):
        item = self.grade(n=2)
        self.assertEqual((item["verdict"], item["n"]), ("충족", 4))
        self.assertIn("자동이체 조건", item["answer"])

    def test_invented_or_customer_quotes_are_held(self):
        made_up = self.grade(answer="우대조건을 모두 설명드렸습니다.")
        self.assertEqual(made_up["verdict"], "판단 보류")
        self.assertIn("대화 기록에서 찾지 못해", made_up["why"])
        customer_line = self.c["events"][2]["text"]
        mixed = self.grade(answer=customer_line, n=3)
        self.assertEqual(mixed["verdict"], "판단 보류")
        self.assertEqual(self.grade(title="다른 기준")["verdict"], "판단 보류")
        self.assertEqual(self.grade(quote="자료에 없는 문장입니다 정말로")["verdict"], "판단 보류")

    def test_ambiguous_wording_is_capped_even_if_ai_says_full(self):
        engine.customer(self.c, "대충 조건을 채우면 최고금리라고 보시면 돼요.", False)
        item = self.grade(n=6, answer="대충 조건을 채우면 최고금리라고 보시면 돼요.")
        self.assertEqual(item["verdict"], "부분 충족")
        self.assertIn("부분 충족으로 조정", item["why"])
