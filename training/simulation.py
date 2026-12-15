"""Session setup and public-facing information for a single desk."""

import random
import re

from .catalog import CUSTOMERS

NAMES = tuple(c.name for c in CUSTOMERS)
TYPES = {
    "skeptic": (
        "의심이 많은 고객",
        "이건 어디서 확인할 수 있죠? ",
        "말로만 들으면 불안해요. 근거를 보여 주실래요?",
    ),
    "expert": (
        "금융 전문가",
        "조건을 정확히 비교하고 싶어요. ",
        "어떤 조건을 전제로 설명하신 건가요?",
    ),
    "tipsy": (
        "술을 마신 고객",
        "제가 술을 조금 마셔서요. ",
        "잠시만요, 아까 설명하신 걸 다시 한 번만요.",
    ),
    "video": (
        "유튜브를 맹신하는 고객",
        "유튜브에서 본 내용은 틀릴 리 없는데요. ",
        "제가 본 영상에서는 다 된다고 하던데요?",
    ),
    "quiet": ("말이 적은 고객", "", "음… 조금만 더 설명해 주세요."),
}
LEVELS = {"easy": "쉬움", "normal": "보통", "hard": "어려움"}
DEMO = ("transfer", "savings")
GENERIC = (
    "안녕하세요. 오늘 어떤 일로 오셨어요?",
    "제가 들은 내용을 먼저 정리해도 될까요?",
    "조금 더 자세히 말씀해 주시겠어요?",
)
CHECK = (
    "제가 설명을 잘 드렸는지 확인하고 싶어요. 다음에 무엇을 하실지 함께 정리해 볼까요?"
)


def choose(pool, count, recent, get_key):
    pool = list(pool)
    random.shuffle(pool)
    pool.sort(
        key=lambda x: recent.index(get_key(x)) if get_key(x) in recent else len(recent),
        reverse=True,
    )
    return pool[:count]


def configure(c, face, level, answer_mode, personality="", demo=False):
    c.update(
        face=face,
        name=NAMES[face],
        level=level,
        answer_mode=answer_mode,
        personality=personality,
        demo=demo,
        version=4,
    )
    if level == "easy":
        c.update(pace="quick", challenge=4)
    if level == "hard":
        c.update(pace="doubtful", challenge=1)
    if demo:
        c.update(
            style=1,
            challenge=2,
            pace="steady",
            hidden=c["spec"]["hidden"][0],
            request=c["spec"]["open"][0],
        )
        c["events"][0].update(silent=False, text=c["request"])
    if c["key"] in ("conflict", "complaint"):
        c["events"][0]["mood"] = "경계"
    if personality:
        title, prefix, retry = TYPES[personality]
        c["request"] = prefix + c["request"]
        c["spec"]["retry"] = retry
        silent = personality == "quiet"
        c["events"][0].update(
            silent=silent,
            text="고객이 번호표를 내밀고 기다립니다." if silent else c["request"],
        )
    return c


def choices(c):
    if c.get("answer_mode") != "choice" or c["report"]:
        return []
    last = c["events"][-1]
    if last.get("silent"):
        return list(GENERIC)
    skills = c["spec"]["skills"]
    seen = {i for e in c["events"] for i in e.get("hits", [])}
    # A reply must never reveal private facts before the customer does.
    allowed = [
        s["model"]
        for i, s in enumerate(skills)
        if i not in seen
        and not (c["key"] == "fund" and i >= 2 and not last.get("revealed"))
    ]
    if c["key"] == "conflict" and not last.get("revealed"):
        allowed = [s for s in allowed if "분실" not in s]
    if c["key"] == "fund" and not last.get("revealed"):
        allowed.insert(0, skills[0]["model"])
    extra = [
        "걱정되시는 부분이 있군요. 무엇이 가장 마음에 걸리세요?",
        CHECK,
        "설명이 충분했는지 궁금합니다. 더 궁금한 점 있으세요?",
    ]
    if not allowed:
        extra = [CHECK, extra[0], extra[2]]
    if c.get("level") == "hard" and last.get("clarify") and not allowed:
        allowed.insert(
            0, "다시 쉽게 말씀드리면, " + skills[min(len(skills) - 1, 1)]["model"]
        )
    return list(dict.fromkeys(allowed + extra))[:3]


def understanding(c):
    event = c["events"][-1]
    if event.get("resolved"):
        return "이해 확인"
    if event.get("clarify") or event.get("mood") == "경계":
        return "재설명 필요"
    if event.get("understood") is not None or any(e.get("hits") for e in c["events"]):
        return "일부 확인"
    return "확인 전"


def greeting(text):
    return bool(
        re.fullmatch(
            r"(안녕(하세요|하십니까)?|반갑습니다|어서오세요|네|넵|감사합니다|고맙습니다|예|고객님|무엇을도와드릴까요|환영합니다|오늘어떤일로오셨나요|오늘어떤일로오셨어요)+",
            text,
        )
    )


# "~지 않는 건 아니다", "~수 없는 건 아니다", "없지 않다": two negations that a
# customer can easily hear the wrong way round.
DOUBLE_NEGATIVE = re.compile(
    r"(지않|지못|수없|못받|못하|없|않|안되|안돼)[가-힣]{0,3}(건|것은|것이|게|거는|거)(아니|아닙|아냐)"
    r"|없지않|않지않"
)
# Clear obligations ("멈추지 않으면 안 돼요") are double negatives that read well.
OBLIGATION = re.compile(r"지않으면(안|곤란)|지않을수없|않을수없")
# Hedges that leave the customer guessing about a condition or a risk.
VAGUE = re.compile(
    r"아마|대충|웬만하면|웬만해선|거의다|대부분은|될걸요|일걸요|할걸요|될거같|것같기도|글쎄"
    r"|잘은모르|일수도있고아닐수도|그럴수도있고"
)
# A reported claim that is then denied: "~다고 할 수는 없어요", "~라는 건 아니에요".
DENIED = r"(다고|라고|이라고|라는|다는)[가-힣]{0,5}(없|아니|아닙|않|잘못|틀)"


def double_negative(text):
    return bool(DOUBLE_NEGATIVE.search(text)) and not OBLIGATION.search(text)


def vague(text):
    return bool(VAGUE.search(text))


def ambiguous(text):
    return double_negative(text) or vague(text)


def unless_denied(pattern, text):
    """True when the pattern occurs and is not immediately denied afterwards."""
    for m in re.finditer(pattern, text):
        tail = text[m.end() : m.end() + 14]
        if not re.match(r"[가-힣]{0,3}?(건|것은|것이|게|거)(아니|아닙)", tail) and not re.match(
            DENIED, text[max(0, m.end() - 4) : m.end() + 14]
        ):
            return True
    return False


def contradiction(text):
    # Double negatives that end up promising a guarantee or the top rate.
    if re.search(
        r"원금(은|이|을|를)?(보장|보전)(되지|하지|해드리지|안)[가-힣]{0,4}(건|것은|것이|게|거)(아니|아닙)"
        r"|(누구나|무조건|조건없이)[가-힣]{0,2}최고금리[가-힣]{0,4}(못받|받지못|받을수없|받지않|안되|안돼)[가-힣]{0,3}(건|것은|것이|게|거)(아니|아닙)",
        text,
    ):
        return True
    if re.search(
        r"(원금(은|이)?(무조건)?보장(됩니다|돼요|해요|해드립니다|된다고)|손실(은|이)?없(어요|습니다|다고))",
        text,
    ) and not re.search(r"(다고|라는|이라는).{0,10}(아니|않|없|잘못|틀)", text):
        return True
    if re.search(
        r"(송금|이체).{0,6}(보류하지|멈추지|중단하지|중지하지|확인하지)(마|말|않아도|않으셔도|안하셔도|안해도)|원금이?보장되지않는(것은|건)아|원금손실이?발생하지않",
        text,
    ):
        return True
    # "확인 안 하셔도 돼요", "보내셔도 될걸요", "손실은 거의 없을 거예요"
    if re.search(r"확인(은)?안하셔도|보내셔도(돼요|됩니다|될걸|될거|될것같|괜찮아요|괜찮습니다)", text):
        return True
    if unless_denied(r"손실(은|이)?(거의)?없을(거|것)", text):
        return True
    if re.search(r"(거의다|웬만하면|대부분|아마).{0,6}최고금리.{0,6}(받|적용|나와)", text) and not re.search(
        "아니|안돼|안됩|않|아닙|못|없|어렵", text
    ):
        return True
    if re.search(
        r"가입만(하면|해도|하시면|하셔도).{0,8}최고금리", text
    ) and not re.search("아니|안돼|안됩|않|아닙|못|없습|없어요", text):
        return True
    if re.search(
        "누구나최고금리|무조건최고금리|조건없이최고금리|가입만으로최고금리", text
    ):
        if re.search(
            "아닙|아니|않|안돼|못받|잘못|틀렸|없어|없습|안됩|안됩니|아님|안받", text
        ):
            return False
        return True
    if re.search(
        r"(송금|이체).{0,8}(그냥|바로|즉시).{0,4}(보내|해도|하셔|진행|하세)|원금손실.{0,4}(없|안나)|우대조건.{0,4}(필요없|안채워도)|최고금리.{0,5}(무조건|누구나|조건없이).{0,5}(받|적용)",
        text,
    ) and not re.search("않|아닙|아니|틀린|잘못|아님|" + DENIED, text):
        return True
    return unless_denied(
        r"(송금|이체).{0,8}(보류|멈출|중지|확인|기다릴).{0,5}(필요.{0,2}없|안해도|하지마|말고)|공식.{0,5}확인할필요없|원금손실가능성.{0,2}없|원금.{0,4}무조건보장",
        text,
    )


def calibration(d, text, scores):
    if greeting(text) or len(text) < 4:
        return [0.0] * len(scores)
    if (
        "최고금리" in text
        and re.search("아니|않|없습|못받|아닙", text)
        and "금리" in d["skills"][0]["title"]
    ):
        scores[0] = max(0.55, scores[0])
    if (
        len(scores) >= 2
        and d["skills"][1]["title"] == "송금 보류 설명"
        and re.search(
            r"(송금|이체|보내).{0,5}(하지마|지마|멈추|잠시멈|일단멈|보류해|잠깐멈|하지말)",
            text,
        )
    ):
        scores[1] = max(0.55, scores[1])
    if len(scores) >= 3 and d["skills"][2]["title"] == "이해 여부 확인":
        if not re.search(
            "정리|이해|말씀해|설명해보|어떻게하실|알고계|어떻게생각|다시한번", text
        ):
            scores[2] = 0
    if ambiguous(text):
        # A hedge or a double negative can be heard either way: at most partial
        # credit (below the 0.23 hit line), so the customer asks again.
        scores = [min(s, 0.2) for s in scores]
    return scores


COMMON = [
    (
        "공감과 경청",
        10,
        "고객이 말한 불편이나 걱정을 구체적으로 인정하고 답을 재촉하지 않습니다.",
        "기다리느라 많이 답답하셨겠어요. 어떤 점이 가장 마음에 걸리세요?",
        "급하셨|걱정되|답답하|불편하|놀라셨|당황하|죄송|불안하|막막하|이해합니다|마음에걸리",
    ),
    (
        "쉬운 설명",
        15,
        "고객 상황에 맞는 조건이나 이유를 풀어서 설명하고, 한 번에 한 가지씩 안내합니다.",
        "쉽게 말씀드리면, ",
        "쉽게|예를들|다시말|즉|때문|그래서|한단계씩|다를수|하면|라면|대신|먼저",
    ),
    (
        "이해와 다음 행동 확인",
        15,
        "고객이 핵심 내용을 자기 말로 확인하거나 다음 행동을 함께 결정할 수 있게 질문합니다.",
        CHECK,
        "말씀해보|정리해|정리할|궁금한|이해하|확인해볼|할까요|드릴까요|편하세요|무엇부터|볼까요|괜찮으세요|어떻게하실",
    ),
]


def communication(c, turns, d):
    rows = []
    for i, (title, weight, standard, example, pattern) in enumerate(COMMON):

        def rank(t):
            e = c["events"][t["n"] - 1]
            reply = c["events"][t["n"]]
            text = re.sub(r"[^가-힣]", "", t["text"])
            if greeting(text) or len(text) < 6 or contradiction(text):
                return 0
            found = bool(re.search(pattern, text))
            info = e.get("hits", [])
            if i == 0:
                return 1 if found else 0
            if i == 1:
                explained = 0 if c["key"] == "savings" else 1
                value = (
                    (1 if found or len(text) > 18 else 0.5) if explained in info else 0
                )
                return min(value, 0.5) if ambiguous(text) else value
            if reply.get("resolved") or reply.get("understood") is not None:
                return 1
            return 0.5 if found and reply.get("explained") else 0

        value, n = max((rank(t), t["n"]) for t in turns)
        if i == 1:
            example += d["skills"][min(1, len(d["skills"]) - 1)]["model"]
        if i == 0 and c["key"] not in ("complaint", "conflict"):
            example = (
                "결정하기 전에 정확히 알고 싶으시군요. 어떤 점이 가장 마음에 걸리세요?"
            )
        doc = dict(
            source="뱅크롤플 · 공통 응대 기준",
            date="2026-12-09",
            kind="교육용 기준",
            text=standard,
        )
        rows.append(
            dict(
                title=title, weight=weight, model=example, docs=[doc], n=n, value=value
            )
        )
    return rows
