"""Counters are aggregate per server day, without transcript text."""

from decimal import Decimal, InvalidOperation
import os
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from .models import RequestBudget


def rate(key):
    try:
        value = Decimal(os.getenv(key, "0"))
        return value if value.is_finite() and value > 0 else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


def daily_limit():
    # A typo in .env must not break the state API or the desk.
    try:
        return max(0, int(os.getenv("LLM_DAILY_CALLS", "100")))
    except ValueError:
        return 100


def stats():
    budget = (
        RequestBudget.objects.filter(day=timezone.localdate()).first()
        or RequestBudget()
    )
    prices = [rate(k) for k in ["BR_INPUT_PER_M", "BR_OUTPUT_PER_M", "BR_SPEECH_PER_M"]]
    cost = (
        sum(
            p * n
            for p, n in zip(
                prices, [budget.input_tokens, budget.output_tokens, budget.speech_chars]
            )
        )
        / 1000000
    )
    return dict(
        used=budget.used,
        limit=daily_limit(),
        input=budget.input_tokens,
        output=budget.output_tokens,
        speech=budget.speech_chars,
        estimate=str(cost) if any(prices) else None,
        cap=str(rate("BR_DAILY_COST")),
    )


@transaction.atomic
def reserve_call():
    day = timezone.localdate()
    RequestBudget.objects.get_or_create(day=day)
    values = stats()
    if (
        values["estimate"]
        and Decimal(values["cap"])
        and Decimal(values["estimate"]) >= Decimal(values["cap"])
    ):
        return False
    return bool(
        RequestBudget.objects.filter(day=day, used__lt=values["limit"]).update(
            used=F("used") + 1
        )
    )


def record(usage, chars=0):
    def number(name):
        n = usage.get(name, 0)
        return n if type(n) == int and n > 0 else 0

    RequestBudget.objects.filter(day=timezone.localdate()).update(
        input_tokens=F("input_tokens") + number("prompt_tokens"),
        output_tokens=F("output_tokens") + number("completion_tokens"),
        speech_chars=F("speech_chars") + chars,
    )
