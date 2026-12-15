import json
from hashlib import sha256
from django.core.cache import cache
import random
import uuid
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.db import transaction
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from . import engine, speech, simulation as sim, usage
from .usage import reserve_call
from .models import Shift, Profile, Scenario


def error(message, status=400):
    return JsonResponse({"error": message}, status=status)


AI_FAILURES = {
    # kind: (HTTP status, what happened in plain words)
    "timeout": (504, "AI 응답이 제한 시간 안에 오지 않았어요."),
    "auth": (503, "AI 서비스 인증에 실패했어요. 관리자가 키 설정을 확인해야 해요."),
    "quota": (503, "AI 서비스 요청이 많거나 사용 한도에 도달했어요."),
    "server": (502, "AI 서비스가 잠시 응답하지 않아요."),
    "network": (502, "AI 서비스에 연결하지 못했어요. 인터넷 연결을 확인해 주세요."),
    "request": (502, "AI 서비스가 요청을 거절했어요. 관리자가 모델 설정을 확인해야 해요."),
    "format": (502, "AI 응답 형식을 확인하지 못했어요."),
}


# (HTTP status, message, try the server again on the next line?)
SPEECH_FAILURES = {
    "not_configured": (503, "서버 음성이 설정되지 않아 기기 음성으로 읽어 드려요.", False),
    "limit": (429, "오늘의 서버 호출 한도에 도달해 기기 음성으로 읽어 드려요.", False),
    "auth": (502, "서버 음성 키를 확인해야 해요. 기기 음성으로 읽어 드려요.", False),
    "quota": (429, "서버 음성 사용량이 많아 기기 음성으로 읽어 드려요.", False),
    "timeout": (504, "서버 음성이 늦어 기기 음성으로 읽어 드려요.", True),
}


def speech_fallback(voice, kind):
    """Every speech failure says the same thing to the desk: use the device."""
    status, message, retry = SPEECH_FAILURES.get(
        kind, (502, "서버 음성을 불러오지 못해 기기 음성으로 읽어 드려요.", True)
    )
    return JsonResponse(
        dict(error=message, fallback="device", retry=retry, voice=voice.device()),
        status=status,
    )


def ai_error(kind, op):
    status, reason = AI_FAILURES.get(kind, AI_FAILURES["format"])
    keep = (
        "작성한 답변은 그대로 있어요. "
        if op == "message"
        else "대화 기록은 그대로 있어요. "
    )
    return error(
        reason + " " + keep + "‘다시 시도’ 또는 ‘로컬로 계속하기’를 눌러 주세요.",
        status,
    )


def body(req):
    try:
        result = json.loads(req.body)
        return result if isinstance(result, dict) else {}
    except ValueError:
        return {}


@ensure_csrf_cookie
def index(req):
    if not req.session.get("owner"):
        old = req.COOKIES.get(settings.SESSION_COOKIE_NAME, "")
        legacy = SessionStore(old).load() if ":" in old else {}
        req.session["owner"] = legacy.get("owner") or str(uuid.uuid4())
    return render(
        req, "training/index.html", {"classic": req.GET.get("design") == "classic"}
    )


def owner(req):
    if req.user.is_authenticated:
        return Profile.objects.get_or_create(user=req.user)[0].owner
    return req.session.get("owner")


@require_POST
@transaction.atomic
def account(req):
    data = body(req)
    guest = req.session.get("owner")
    if data.get("op") not in ("login", "join", "logout"):
        return error("지원하지 않는 계정 요청입니다.")
    if data.get("op") == "logout":
        logout(req)
        req.session["owner"] = guest or str(uuid.uuid4())
        return JsonResponse({})
    name = data.get("name", "")
    password = data.get("password", "")
    if (
        not isinstance(name, str)
        or not isinstance(password, str)
        or not 1 <= len(name.strip()) <= 150
        or not 1 <= len(password) <= 128
    ):
        return error("아이디와 비밀번호를 확인해 주세요.")
    name = name.strip()
    remote = req.META.get("REMOTE_ADDR", "")
    bucket = "bankrole:auth:" + sha256((remote + "/" + name.casefold()).encode()).hexdigest()
    if cache.get(bucket,0) >= 6:
        return error("시도가 많아요. 5분 후 다시 시도해 주세요.",429)
    if data.get("op") == "join":
        if password != data.get("confirmation"):
            return error("입력한 두 비밀번호가 달라요.")
        form = UserCreationForm(
            {"username": name, "password1": password, "password2": password}
        )
        if not form.is_valid():
            return error(str(next(iter(form.errors.values()))[0]))
        user = form.save()
    else:
        user = authenticate(req, username=name, password=password)
        if not user:
            if not cache.add(bucket, 1, timeout=300):
                try:
                    cache.incr(bucket)
                except ValueError:
                    cache.set(bucket,1,timeout=300)
            return error("아이디 또는 비밀번호를 확인해 주세요.",401)
    cache.delete(bucket)
    login(req, user)
    return JsonResponse({})


def snapshot(s):
    if not s:
        return None
    c = s.cases[s.position]
    events = [
        {k: e[k] for k in ("text", "role", "engine", "mood", "silent") if k in e}
        for e in c["events"]
    ]
    hint = None
    if s.mode != "shift" and not c["report"]:
        seen = {i for e in c["events"] for i in e.get("hits", [])}
        hint = next(
            (
                t["title"]
                for i, t in enumerate(engine.definition(c)["skills"])
                if i not in seen
            ),
            "고객이 이해한 내용을 고객의 말로 확인하기",
        )
    return dict(
        hint=hint,
        id=str(s.id),
        revision=s.revision,
        mode=s.mode,
        position=s.position,
        level=c.get("level", "normal"),
        answerMode=c.get("answer_mode", "free"),
        choices=sim.choices(c),
        understanding=sim.understanding(c),
        resolved=c["events"][-1].get("resolved", False),
        length=len(s.cases),
        done=bool(s.ended),
        case=dict(
            name=c["name"],
            portrait=engine.portrait(c["name"]),
            # How the current customer sounds; the browser uses it when there
            # is no server voice. No trait or hidden fact is named here.
            voice=speech.for_case(c, engine.portrait(c["name"])).device(),
            events=events,
            report=engine.row_summary(c) if c["report"] else None,
            can_finish=len(events) > c.get("prefix", 1),
        ),
    )


@require_GET
def state(req):
    shifts = Shift.objects.filter(owner=owner(req))
    return JsonResponse(
        dict(
            active=snapshot(shifts.filter(ended=None, parked=False).first()),
            parked=[
                dict(
                    id=str(s.id),
                    date=s.started.isoformat(),
                    mode=s.mode,
                    revision=s.revision,
                    length=len(s.cases),
                    position=s.position,
                )
                for s in shifts.filter(parked=True, ended=None).order_by("-started")
            ],
            usage=usage.stats() if req.user.is_staff or settings.DEBUG else None,
            history=[
                engine.summary(s, False)
                for s in shifts.exclude(ended=None).order_by("-ended")[
                    : None if req.user.is_authenticated else 40
                ]
            ],
            account=req.user.get_username() if req.user.is_authenticated else "",
            ai=engine.enabled(),
            cloudSpeech=speech.configured(),
            catalog=[
                dict(key=s.key, title=s.title, category=s.spec.get("category", "기타"))
                for s in Scenario.objects.filter(enabled=True)
            ],
        )
    )


@require_GET
def read(req, pk, op):
    shift = get_object_or_404(Shift, owner=owner(req), pk=pk)
    if op == "report" and shift.ended:
        return JsonResponse(engine.summary(shift))
    if op == "materials":
        return JsonResponse(
            dict(docs=engine.sources(engine.definition(shift.cases[shift.position])))
        )
    if op == "terms":
        c = shift.cases[shift.position]
        if shift.ended or c["report"]:
            return error("상담 중에만 추천 용어를 볼 수 있어요.", 409)
        from .models import FinancialTerm

        entries = FinancialTerm.objects.values(
            "key", "title", "description", "topic", "organization", "source_id", "as_of"
        )
        return JsonResponse(
            dict(engine.suggest_terms(c, entries), revision=shift.revision),
            json_dumps_params={"ensure_ascii": False},
        )
    return error("조회할 수 없는 기록입니다.", 404)


@require_POST
@transaction.atomic
def start(req):
    who = owner(req)
    if not who:
        return error("첫 화면을 다시 열어 주세요.", 403)
    data = body(req)
    mode = data.get("mode", "shift")
    sessions = Shift.objects.filter(owner=who)
    current = sessions.filter(ended=None, parked=False).first()
    if current and mode == "shift" and not data.get("new"):
        return JsonResponse(snapshot(current))
    if mode == "resume":
        try:
            saved = get_object_or_404(
                sessions, pk=uuid.UUID(data["id"]), parked=True, ended=None
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            return error("저장된 상담을 찾지 못했어요.")
        if current:
            park(current)
        saved.parked = False
        saved.revision += 1
        saved.save(update_fields=["revision", "parked"])
        return JsonResponse(snapshot(saved))
    available = Scenario.objects.filter(enabled=True)
    level = data.get("level", "normal")
    answers = data.get("answerMode", "free")
    if (
        not isinstance(level, str)
        or level not in sim.LEVELS
        or answers not in ("free", "choice")
    ):
        return error("난이도와 응대 방식을 확인해 주세요.")
    if mode in ("shift", "practice", "demo"):
        recent = [
            c
            for past in sessions.order_by("-started")[:3]
            for c in reversed(past.cases[: past.position + 1])
        ]
        if mode == "shift":
            count = data.get("count", 4)
            if type(count) != int or not 1 <= count <= 8:
                return error("고객 수는 1~8명으로 정해 주세요.")
            scenarios = sim.choose(
                available, count, [c["key"] for c in recent], lambda x: x.key
            )
            if len(scenarios) < count:
                return error("활성화된 상황 수보다 적은 고객 수를 선택해 주세요.")
        elif mode == "demo":
            level = "normal"
            scenarios = [get_object_or_404(available, key=k) for k in sim.DEMO]
        else:
            scenarios = [get_object_or_404(available, key=data.get("key"))]
        demo = mode == "demo"
        faces = (
            [1, 0]
            if demo
            else sim.choose(
                range(8),
                len(scenarios),
                [engine.portrait(c["name"]) for c in recent],
                lambda x: x,
            )
        )
        cases = []
        for scenario, face in zip(scenarios, faces):
            c = engine.draw(scenario)
            profile = ""
            if demo:
                c["challenge"] = 2
            elif scenario.key == "conflict" and "술을" in c["hidden"]:
                profile = "tipsy"
            elif random.random() < 0.28:
                profile = random.choice(list(sim.TYPES))
            cases.append(sim.configure(c, face, level, answers, profile, demo))
    elif mode == "replay":
        try:
            original = get_object_or_404(
                Shift, pk=uuid.UUID(str(data.get("id"))), owner=who, ended__isnull=False
            )
            i = int(data["position"])
            n = int(data["n"])
            c = original.cases[i]
            if i < 0 or n < 2 or c["events"][n - 1]["role"] != "banker":
                raise ValueError()
            c["comparison"] = dict(
                n=n, answer=c["events"][n - 1]["text"], score=c["report"]["score"]
            )
            c.update(events=c["events"][: n - 1], report=None, prefix=n - 1)
            cases = [c]
        except (IndexError, TypeError, ValueError, KeyError):
            return error("재연습할 장면을 찾을 수 없어요.")
    else:
        return error("알 수 없는 훈련 방식입니다.")
    if mode != "replay" and engine.enabled() and data.get("ai", False) is True:
        failure = open_customer(cases[0])
        if failure is not None:
            return failure
    if current:
        park(current)
    if mode == "replay" and answers == "choice":
        cases[0]["answer_mode"] = "choice"
    s = Shift.objects.create(owner=who, mode=mode, cases=cases)
    return JsonResponse(snapshot(s))


def open_customer(c):
    # Silent arrivals ask their first question through customer() after a greeting.
    if c["events"][0].get("silent"):
        return None
    if not reserve_call():
        return error("오늘의 AI 호출 한도에 도달했어요.", 429)
    try:
        engine.opening_question(c)
    except engine.AIServiceError as exc:
        status, reason = AI_FAILURES.get(exc.kind, AI_FAILURES["format"])
        return error(reason, status)


def park(shift):
    shift.parked = True
    shift.revision += 1
    shift.save(update_fields=["parked", "revision"])


@require_POST
@transaction.atomic
def discard(req, pk):
    record = get_object_or_404(Shift, pk=pk, owner=owner(req))
    data = body(req)
    if record.ended:
        if data.get("op") != "delete":
            return error("종료된 기록이에요.", 409)
        record.delete()
    else:
        if data.get("revision") != record.revision or data.get("op") not in (
            "pause",
            "stop",
        ):
            return error("변경된 상담입니다. 다시 확인해 주세요.", 409)
        if data["op"] == "pause":
            park(record)
        else:
            completed = [c for c in record.cases if c.get("report")]
            if completed:
                record.cases = completed
                record.position = len(completed) - 1
                record.mode = "partial"
                record.parked = False
                record.ended = timezone.now()
                record.revision += 1
                record.save()
            else:
                record.delete()
    return JsonResponse({"ok": True})


@require_POST
def action(req, pk, op):
    shift = get_object_or_404(Shift, pk=pk, owner=owner(req))
    data = body(req)
    if shift.ended or shift.parked or data.get("revision") != shift.revision:
        return error("다른 창에서 변경된 기록을 불러왔어요.", 409)
    c = shift.cases[shift.position]
    if op == "speech":
        voice = speech.for_case(c, engine.portrait(c["name"]))
        if not speech.configured():
            return speech_fallback(voice, "not_configured")
        last = c["events"][-1]
        if not c["report"] and (last.get("silent") or last["role"] != "customer"):
            return error("읽을 고객 대사가 없어요.")
        if not reserve_call():
            return speech_fallback(voice, "limit")
        line = c["report"]["last"] if c["report"] else last["text"]
        try:
            audio = speech.synthesize(line, voice)
        except speech.SpeechError as e:
            return speech_fallback(voice, e.kind)
        usage.record({}, len(line))
        return HttpResponse(
            audio,
            content_type="audio/mpeg",
            headers={"Cache-Control": "no-store", "X-Voice": voice.label},
        )
    ai = engine.enabled() and data.get("ai", False) is True
    try:
        if op == "replace" and not c["report"]:
            candidates = Scenario.objects.filter(enabled=True).exclude(
                key__in=[case["key"] for case in shift.cases]
            )
            face = sim.choose(
                range(8),
                1,
                [engine.portrait(c["name"])]
                + [
                    engine.portrait(case["name"])
                    for case in shift.cases
                    if case is not c
                ],
                lambda x: x,
            )[0]
            if shift.mode != "shift" or not candidates.exists():
                return error("새 근무를 시작해 주세요.")
            recent = c.get("replaced", [])
            replacement = engine.draw(
                sim.choose(candidates, 1, recent, lambda x: x.key)[0]
            )
            replacement["replaced"] = [c["key"]] + recent[:4]
            previous_faces = c.get("previous_faces", [])
            free_faces = [
                i
                for i in range(8)
                if i not in [engine.portrait(v["name"]) for v in shift.cases]
            ]
            if free_faces:
                face = sim.choose(free_faces, 1, previous_faces, lambda x: x)[0]
            replacement["previous_faces"] = [
                engine.portrait(c["name"])
            ] + previous_faces[:4]
            shift.cases[shift.position] = sim.configure(
                replacement,
                face,
                c.get("level", "normal"),
                c.get("answer_mode", "free"),
            )
        elif op == "hint" and not c["report"]:
            return JsonResponse(engine.coach(c, ai and reserve_call()))
        elif op == "message" and not c["report"]:
            text = data.get("text", "")
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 800:
                return error("한 번에 1~800자로 답변해 주세요.")
            if ai and not reserve_call():
                return error(
                    "오늘의 AI 호출 한도에 도달했어요. 로컬 모드로 이어갈 수 있어요.",
                    429,
                )
            engine.customer(c, text.strip(), ai)
        elif (
            op == "finish" and not c["report"] and len(c["events"]) > c.get("prefix", 1)
        ):
            if ai and not reserve_call():
                return error(
                    "오늘의 AI 호출 한도에 도달했어요. 로컬 모드로 이어갈 수 있어요.",
                    429,
                )
            c["report"] = engine.evaluate(c, ai)
        elif op == "next" and c["report"]:
            if shift.position + 1 == len(shift.cases):
                shift.ended = timezone.now()
            else:
                shift.position += 1
        else:
            return error("현재 단계에서 사용할 수 없어요.")
        if ai and op in ("next", "replace") and not shift.ended:
            failure = open_customer(shift.cases[shift.position])
            if failure is not None:
                return failure
    except engine.AIServiceError as e:
        return ai_error(e.kind, op)
    except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError):
        if not ai:
            raise
        return ai_error("format", op)
    prev = shift.revision
    shift.revision += 1
    if not Shift.objects.filter(
        pk=pk, owner=owner(req), revision=prev, parked=False
    ).update(
        revision=shift.revision,
        position=shift.position,
        ended=shift.ended,
        cases=shift.cases,
    ):
        return error("다른 창에서 변경된 기록을 불러왔어요.", 409)
    return JsonResponse(snapshot(shift))


@require_GET
def glossary(req):
    from .models import FinancialTerm
    rows=FinancialTerm.objects.values("key","title","topic","description","organization","source_id","as_of")
    return JsonResponse({"entries":list(rows)},json_dumps_params={"ensure_ascii":False})
