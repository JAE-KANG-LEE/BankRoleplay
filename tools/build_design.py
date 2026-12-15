"""Regenerate the system design figures in docs/ from the current implementation.

    python tools/build_design.py          # docs/01-06 *.svg
    python tools/build_design.py --pdf    # also docs/BankRoleplay-Design-v4.1.pdf (Playwright)

Figures keep the v4.0 look: 1600 x 1020, Noto Sans CJK KR, teal headers. The ERD
stays in English; the other figures stay in Korean. When Pillow and the Noto
font are installed, every label is measured and anything wider than its box
or lane is reported, so a later edit cannot silently overflow.
"""

import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

DOCS = Path(__file__).resolve().parents[1] / "docs"
VERSION, DATE, TOTAL = "v4.1", "2026.12.15", 6
W, H = 1600, 1020
INK, GREEN, MUTED = "#102f34", "#006959", "#496861"
LIFE, BORDER, PANEL, RULE = "#82a39b", "#b9d2ca", "#f4f8f6", "#e4eeea"
TAG, OVAL, HEAD, NEW = "#ccece3", "#529788", "#d5eee3", "#e6f4ee"
PROBLEMS = []

try:
    from PIL import ImageFont

    FONTS = {
        w: ImageFont.truetype(f"/usr/share/fonts/opentype/noto/NotoSansCJK-{n}.ttc", 40, index=1)
        for w, n in ((400, "Regular"), (700, "Bold"))
    }
except Exception:  # Pillow or the font is missing: fall back to an estimate.
    FONTS = None


def width(text, size, weight=400):
    if FONTS:
        return FONTS[700 if weight >= 600 else 400].getlength(text) * size / 40
    return sum(size if ord(ch) > 0x2E80 else size * 0.56 for ch in text)


def fits(text, size, weight, room, where):
    if width(text, size, weight) > room:
        PROBLEMS.append(f"{where}: '{text}' {width(text, size, weight):.0f}px > {room:.0f}px")


class Figure:
    def __init__(self, number, title, subtitle, footer):
        self.parts = []
        self.number = number
        self.rect(0, 0, W, H, "#fff")
        self.rect(0, 0, 13, H, GREEN)
        self.text(63, 53, f"BANKROLEPLAY / SYSTEM DESIGN {VERSION}", 17, 700, GREEN)
        self.text(1537, 54, f"{number:02d} / {TOTAL:02d}", 18, 700, MUTED, "end")
        self.text(61, 112, title, 42, 700, INK)
        self.text(63, 153, subtitle, 21, 400, MUTED)
        fits(subtitle, 21, 400, 1474, f"{number} subtitle")
        self.line([(63, 177), (1537, 177)], color=BORDER, sw=1.6)
        self.line([(63, 948), (1537, 948)], color=BORDER, sw=1.6)
        self.text(63, 988, footer, 18, 400, MUTED)
        fits(footer, 18, 400, 1474 - 130, f"{number} footer")
        self.text(1537, 988, DATE, 18, 400, MUTED, "end")

    # primitives -----------------------------------------------------------
    def rect(self, x, y, w, h, fill, stroke="none", rx=0, sw=1.6, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )

    def line(self, pts, dashed=False, arrow=None, color=MUTED, sw=2):
        attrs = ' stroke-dasharray="7 6"' if dashed else ""
        if arrow:
            attrs += f' marker-end="url(#{arrow})"'
        p = " ".join(f"{x},{y}" for x, y in pts)
        self.parts.append(
            f'<polyline fill="none" points="{p}" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linejoin="round"{attrs}/>'
        )

    def text(self, x, y, s, size, weight=400, fill=INK, anchor="start", rotate=None):
        r = f' transform="rotate({rotate} {x} {y})"' if rotate else ""
        self.parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}"{r}>{escape(s)}</text>'
        )

    def label(self, x, y, s, size, weight, fill, anchor="middle", bg=PANEL):
        """Text on a small background so a crossing line does not run through it."""
        w = width(s, size, weight)
        left = x - w / 2 if anchor == "middle" else x if anchor == "start" else x - w
        self.rect(round(left - 6), y - size + 2, round(w + 12), size + 4, bg, rx=4)
        self.text(x, y, s, size, weight, fill, anchor)

    def save(self, name):
        body = "".join(self.parts)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'font-family="Noto Sans CJK KR, sans-serif"><defs>'
            '<marker id="a" markerUnits="userSpaceOnUse" markerWidth="15" markerHeight="14" refX="13" refY="7" orient="auto">'
            f'<path d="M 0 1 L 13 7 L 0 13" fill="none" stroke="{MUTED}" stroke-width="2"/></marker>'
            '<marker id="tri" markerUnits="userSpaceOnUse" markerWidth="21" markerHeight="20" refX="20" refY="10" orient="auto">'
            f'<path d="M 1 1 L 20 10 L 1 19 Z" fill="white" stroke="{MUTED}" stroke-width="1.8"/></marker>'
            f"</defs>{body}</svg>\n"
        )
        (DOCS / name).write_text(svg, encoding="utf-8")

    # shapes -------------------------------------------------------------
    def actor(self, x, y, name):
        self.parts.append(
            f'<circle cx="{x}" cy="{y}" r="15" fill="{HEAD}" stroke="{GREEN}" stroke-width="2.4"/>'
        )
        self.line([(x, y + 15), (x, y + 55)])
        self.line([(x - 28, y + 32), (x + 28, y + 32)])
        self.line([(x - 22, y + 82), (x, y + 55), (x + 22, y + 82)])
        self.text(x, y + 119, name, 21, 700, INK, "middle")
        return (x + 32, y + 31), (x - 32, y + 31)

    def usecase(self, cx, cy, rx, name, new=False):
        self.parts.append(
            f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="31" fill="{NEW if new else "#fff"}" '
            f'stroke="{GREEN if new else OVAL}" stroke-width="{2.6 if new else 2}"/>'
        )
        self.text(cx, cy + 7, name, 20, 700, INK, "middle")
        fits(name, 20, 700, 2 * rx - 40, f"usecase {name}")

    def box(self, x, y, w, title, tag, rows, dark=False, rh=33, size=18, new=False, cols=None):
        """Class box (rows: str) or ERD table (rows: (name, type, flag))."""
        hh = 54
        h = hh + rh * len(rows) + 14
        self.rect(x, y, w, h, NEW if new else "white", BORDER, 14)
        head = INK if dark else GREEN
        self.rect(x, y, w, hh, head, rx=12)
        self.rect(x, y + hh - 26, w, 26, head)
        self.text(x + 20, y + 36, title, 22, 700, "white")
        self.text(x + w - 18, y + 35, tag, 16, 400, TAG, "end")
        fits(title, 22, 700, w - 40 - width(tag, 16) - 14, f"box {title}")
        for i, row in enumerate(rows):
            base = y + hh + 24 + rh * i
            if isinstance(row, tuple):
                name, kind, flag = row
                self.text(x + 18, base, name, size, 700, INK)
                self.text(x + cols, base, kind, size - 1, 400, MUTED)
                self.text(x + w - 16, base, flag, 15, 700, GREEN, "end")
                fits(name, size, 700, cols - 26, f"{title}.{name}")
                fits(kind, size - 1, 400, w - cols - 16 - width(flag, 15, 700) - 10, f"{title}.{kind}")
            else:
                self.text(x + 18, base, row, size, 400, INK)
                fits(row, size, 400, w - 34, f"{title} row")
            if i < len(rows) - 1:
                self.line([(x + 14, base + 11), (x + w - 14, base + 11)], color=RULE, sw=1)
        return h


# 01 · use cases ------------------------------------------------------------
def usecases():
    f = Figure(
        1,
        "유스케이스 다이어그램",
        "훈련생은 비회원으로도 상담하고 금융 용어사전을 검색할 수 있습니다. 회원은 계정에 저장된 기록을 여러 기기에서 이어 봅니다.",
        "관리자는 Django 관리 화면에서 상황·구절을 편집합니다. 공시 가져오기·용어 적재·서비스 점검은 서버 명령으로 실행합니다.",
    )
    f.rect(244, 205, 1100, 708, PANEL, BORDER, 14)
    f.text(277, 241, "뱅크롤플 상담 훈련 플랫폼", 21, 700, GREEN)
    ys = [290 + 77 * i for i in range(8)]
    L, R, rl, rr = 478, 1118, 168, 176
    left = [
        ("근무·연습·시연 설정", False),
        ("가상 고객과 상담", False),
        ("보관·복귀·교체·중단", False),
        ("상담 마치기", False),
        ("보고서 조회·삭제·재도전", False),
        ("금융 용어사전 검색", True),
        ("가입·로그인", False),
        ("계정별 장기 기록 조회", False),
    ]
    right = [
        ("시나리오·평가 기준 편집", False),
        ("참고 구절·출처 관리", False),
        ("예금·적금 공시 가져오기", False),
        ("공공데이터 용어 적재", True),
        ("외부 서비스 연결 점검", True),
        ("근거 검증 및 보고서 생성", False),
        ("힌트 보기", False),
        ("추천 용어 보기", True),
    ]
    # actors and associations first, so the ovals sit on top of the lines
    trainee = f.actor(115, 440, "훈련생")[0]
    member = f.actor(115, 742, "회원")[0]
    f.line([(115, 728), (115, 580)], arrow="tri")  # 회원 ─▷ 훈련생
    admin = f.actor(1472, 400, "콘텐츠 관리자")[1]
    for y in ys[:7]:
        f.line([trainee, (L - rl, y)])
    f.line([member, (L - rl, ys[7])])
    for y in ys[:5]:
        f.line([admin, (R + rr, y)])
    # «include»: 상담 마치기 → 근거 검증. It hops the «extend» bus with a gap.
    bus = 776
    f.line([(L + rl, ys[3]), (bus - 10, ys[3])], dashed=True)
    f.line([(bus + 10, ys[3]), (bus + 44, ys[3]), (bus + 44, ys[5]), (R - rr - 2, ys[5])], dashed=True, arrow="a")
    f.text(bus + 128, ys[5] - 12, "«include»", 18, 700, GREEN, "middle")
    # «extend»: 힌트 보기, 추천 용어 보기 → 가상 고객과 상담 (only when opened)
    for y in ys[6:]:
        f.line([(R - rr - 2, y), (bus, y)], dashed=True)
        f.text(bus + 98, y - 12, "«extend»", 18, 700, GREEN, "middle")
    f.line([(bus, ys[7]), (bus, ys[1]), (L + rl + 2, ys[1])], dashed=True, arrow="a")
    for (name, new), y in zip(left, ys):
        f.usecase(L, y, rl, name, new)
    for (name, new), y in zip(right, ys):
        f.usecase(R, y, rr, name, new)
    f.text(R, ys[7] + 52, "사용자가 열 때만 표시 · 정답과 고객 속마음은 보여 주지 않음", 15, 400, MUTED, "middle")
    f.rect(277, 884, 22, 14, NEW, GREEN, 4, 1.6)
    f.text(308, 897, "v4.1에서 추가된 기능", 15, 400, MUTED)
    f.save("01-usecase.svg")


# 02 · ERD (English) ----------------------------------------------------------
def erd():
    f = Figure(
        2,
        "Entity–Relationship Diagram",
        "Django models and selected built-in account fields. Solid lines indicate foreign keys. Dashed lines indicate application-level links.",
        "Shift.cases embeds frozen scenarios, passages, customer identities, turns and reports. Guest owner UUIDs live in the session.",
    )
    tw, cols, top = 320, 165, 240
    A, B, C, D = 63, 448, 833, 1217
    f.box(A, top, tw, "auth_user", "Django", [
        ("id", "integer", "PK"), ("username", "varchar", "UQ"),
        ("password", "varchar", ""), ("is_staff", "boolean", "")], cols=cols)
    f.box(A, 552, tw, "training_profile", "", [
        ("id", "bigint", "PK"), ("user_id", "integer", "FK · UQ"), ("owner", "UUID", "UQ")], cols=cols)
    shift_h = f.box(B, top, tw, "training_shift", "", [
        ("id", "UUID", "PK"), ("owner", "UUID", "IDX"), ("mode", "varchar", ""),
        ("started", "datetime", ""), ("ended", "datetime", "NULL"), ("parked", "boolean", ""),
        ("position", "smallint", ""), ("revision", "integer", ""), ("cases", "JSON", "")], cols=cols)
    f.box(B, 646, tw, "training_requestbudget", "", [
        ("day", "date", "PK"), ("used", "integer", ""), ("input_tokens", "bigint", ""),
        ("output_tokens", "bigint", ""), ("speech_chars", "bigint", "")], dark=True, cols=cols)
    f.box(C, top, tw, "training_scenario", "", [
        ("id", "bigint", "PK"), ("key", "slug", "UQ"), ("title", "varchar", ""),
        ("enabled", "boolean", ""), ("spec", "JSON", "")], cols=cols)
    f.box(C, 600, tw, "training_passage", "", [
        ("id", "bigint", "PK"), ("scenario_id", "bigint", "FK"), ("source", "varchar", ""),
        ("text", "text", ""), ("date", "date", ""), ("url", "varchar", "")], cols=cols)
    term_h = f.box(D, top, tw, "training_financialterm", "", [
        ("key", "varchar", "PK"), ("title", "varchar", ""), ("description", "text", ""),
        ("topic", "varchar", ""), ("organization", "varchar", ""),
        ("source_id", "varchar", ""), ("as_of", "date", "")], new=True, cols=cols)
    # auth_user 1 ── 0..1 training_profile
    f.line([(A + 170, top + 202), (A + 170, 552)])
    f.text(A + 184, top + 232, "1", 18, 700, GREEN)
    f.text(A + 184, 540, "0..1", 18, 700, GREEN)
    # profile.owner ┄ shift.owner (application-level)
    bus, oy = A + tw + 37, 690
    f.line([(A + tw, oy), (bus, oy), (bus, 349), (B, 349)], dashed=True, arrow="a")
    f.text(A + tw + 5, oy - 8, "0..1", 15, 700, GREEN)
    f.text(B - 4, 339, "0..*", 15, 700, GREEN, "end")
    f.text(bus - 6, 520, "owner", 16, 400, MUTED, "middle", rotate=-90)
    # scenario 1 ── 0..* passage
    f.line([(C + 170, top + 238), (C + 170, 600)])
    f.text(C + 184, top + 266, "1", 18, 700, GREEN)
    f.text(C + 184, 588, "0..*", 18, 700, GREEN)
    # scenario ┄ shift.cases snapshot
    bus = B + tw + 32
    f.line([(C, 350), (bus, 350), (bus, top + shift_h - 34), (B + tw + 2, top + shift_h - 34)], dashed=True, arrow="a")
    f.text(bus + 20, 470, "snapshot", 16, 400, MUTED, "middle", rotate=-90)
    # financialterm ┄ shift: suggestions read customer lines from Shift.cases
    lane = 206
    f.line([(D + 160, top), (D + 160, lane), (B + 180, lane), (B + 180, top - 2)], dashed=True, arrow="a")
    f.label(C + tw / 2 + 6, lane + 6, "suggests ≤ 3 per request · text match on visible customer lines", 15, 400, MUTED, bg="#fff")
    f.text(D + 172, top - 9, "0..*", 15, 700, GREEN)
    f.text(B + 192, top - 9, "0..3", 15, 700, GREEN)
    # notes
    f.rect(A, 772, tw, 142, PANEL, BORDER, 14)
    f.text(A + 20, 806, "One active shift per owner", 20, 700, GREEN)
    for i, line in enumerate(["Unique when ended IS NULL", "and parked = false.", "Owners use UUIDs."]):
        f.text(A + 20, 838 + 27 * i, line, 17, 400, MUTED)
    ny = top + term_h + 28
    f.rect(D, ny, tw, 914 - ny, PANEL, BORDER, 14)
    f.text(D + 20, ny + 34, "Read-only reference data", 20, 700, GREEN)
    notes = [
        "Added in v4.1 (tinted table).",
        "866 public glossary rows from",
        "fixtures/financial_terms.json,",
        "loaded by migration 0007.",
        "GET /api/glossary returns all rows.",
        "GET /api/read/{id}/terms ranks",
        "them for the current customer.",
        "No foreign keys.",
        "Not used as grading evidence.",
    ]
    for i, line in enumerate(notes):
        f.text(D + 20, ny + 66 + 26 * i, line, 16, 400, MUTED)
        fits(line, 16, 400, tw - 36, "term note")
    f.save("02-erd.svg")


# 03 · classes -----------------------------------------------------------------
def classes():
    f = Figure(
        3,
        "클래스 다이어그램",
        "도메인 모델과 응대 기준을 중심으로, 모듈에 정의된 처리 함수와 의존 관계를 함께 표시했습니다.",
        "점선 화살표는 의존 방향입니다. 고객·대화·평가 결과는 근무 기록의 cases 안에 저장됩니다. 계정 관계는 ERD에서 확인할 수 있습니다.",
    )
    X1, X2, X3, w1, w2, w3 = 62, 556, 1104, 404, 452, 433
    rh, sz = 30, 17
    f.box(X1, 205, w1, "근무 기록 · Shift", "모델", [
        "owner, mode, started, ended", "parked, position, revision", "cases · 고객별 발화와 평가"], rh=rh, size=sz)
    f.box(X1, 384, w1, "금융 용어 · FinancialTerm", "모델 · v4.1", [
        "key, title, topic, as_of", "description, organization, source_id"], rh=rh, size=sz, new=True)
    f.box(X1, 548, w1, "상담 상황 · Scenario", "모델", [
        "key, title, enabled, spec", "+ clean()  입력 자료 검증"], rh=rh, size=sz)
    f.box(X1, 742, w1, "근거 문서 · Passage", "모델", [
        "scenario, source, text, date, url"], rh=rh, size=sz)
    f.box(X2, 205, w2, "요청 처리 · views", "모듈", [
        "+ state()  근무·보관·기록 조회",
        "+ start()  생성·보관·재개",
        "+ action()  상담·채점·AI 오류 안내",
        "+ read()  자료·추천 용어·보고서 조회",
        "+ glossary()  용어 전체 조회",
        "+ account()  가입·로그인 제한",
        "+ discard()  중단·삭제"], dark=True, rh=rh, size=sz)
    f.box(X2, 523, w2, "상담 엔진 · engine", "모듈", [
        "+ draw()  고객 상황 구성",
        "+ customer()  고객 응답 · AI 또는 로컬",
        "+ generate()  LLM 호출 · 오류 분류",
        "+ coach()  다음 질문 힌트",
        "+ evaluate()  판정 · 인용 발화 검증",
        "+ suggest_terms()  추천 용어 최대 3개",
        "+ summary()  점수와 등급 집계"], dark=True, rh=rh, size=sz)
    f.box(X2, 831, w2, "AI 호출 오류 · AIServiceError", "예외", [
        "kind · 시간 초과·인증·한도·서버·네트워크·형식"], dark=True, rh=rh, size=sz)
    f.box(X3, 205, w3, "호출 관리 · usage · speech", "모듈", [
        "+ reserve_call()  일일 호출 한도 확보",
        "+ record()  토큰·음성 사용량 기록",
        "+ synthesize()  서버 음성 합성"], dark=True, rh=rh, size=sz)
    f.box(X3, 412, w3, "호출 예산 · RequestBudget", "모델", [
        "day, used, speech_chars", "input_tokens, output_tokens"], rh=rh, size=sz)
    f.box(X3, 585, w3, "고객 설정 · simulation", "모듈", [
        "+ configure()  난이도·성향 적용",
        "+ choices()  답변 후보 구성",
        "+ calibration()  이중부정·모호 표현 보정",
        "+ contradiction()  위험 표현 판별",
        "+ communication()  공통 기준 평가"], rh=rh, size=sz)
    f.box(X3, 828, w3, "응대 기준 · Skill", "데이터 클래스", [
        "title, examples, reply, model"], rh=rh, size=sz)
    # dependencies (dashed, toward what is used)
    f.line([(X2, 290), (X1 + w1 + 2, 290)], dashed=True, arrow="a")            # views → Shift
    f.line([(X2, 450), (X1 + w1 + 2, 450)], dashed=True, arrow="a")            # views → FinancialTerm
    f.label((X1 + w1 + X2) / 2, 440, "읽기 전용", 15, 400, MUTED, bg="#fff")
    f.line([(X2 + 226, 485), (X2 + 226, 521)], dashed=True, arrow="a")         # views → engine
    f.text(X2 + 240, 505, "호출", 16, 400, MUTED)
    f.line([(X2, 610), (X1 + w1 + 2, 610)], dashed=True, arrow="a")            # engine → Scenario
    f.line([(X2 + w2, 280), (X3 - 2, 280)], dashed=True, arrow="a")            # views → usage
    f.line([(X3 + w3 / 2, 365), (X3 + w3 / 2, 410)], dashed=True, arrow="a")   # usage → RequestBudget
    f.text(X3 + w3 / 2 + 14, 396, "일별 집계", 15, 400, MUTED)
    f.line([(X2 + w2, 440), (X2 + w2 + 48, 440), (X2 + w2 + 48, 640), (X3 - 2, 640)], dashed=True, arrow="a")  # views → simulation
    f.line([(X2 + w2, 720), (X3 - 2, 720)], dashed=True, arrow="a")            # engine → simulation
    f.line([(X2 + w2, 780), (X2 + w2 + 24, 780), (X2 + w2 + 24, 878), (X3 - 2, 878)], dashed=True, arrow="a")  # engine → Skill
    f.line([(X2 + 226, 802), (X2 + 226, 829)], dashed=True, arrow="a")         # engine → AIServiceError
    f.text(X2 + 240, 821, "발생 → views가 원인별 안내", 15, 400, MUTED)
    # Scenario 1 ── 0..* Passage
    f.line([(X1 + 200, 677), (X1 + 200, 742)])
    f.text(X1 + 214, 700, "1", 17, 700, GREEN)
    f.text(X1 + 214, 732, "0..*", 17, 700, GREEN)
    f.save("03-class.svg")


# sequences ------------------------------------------------------------------------
# A script is a list of steps; y positions are computed so rows never collide.
MSG, SELF, GUARD, HEAD_ROOM, END_PAD, GAP = 27, 31, 30, 37, 8, 8


def sequence(fig, names, script, alt_from=1):
    n = len(names)
    bw = 210 if n > 5 else 236
    first, last = 62 + bw / 2, 1536 - bw / 2
    xs = [round(first + (last - first) * i / (n - 1)) for i in range(n)]
    top, y = 194, 266
    frames, alts, draws = [], [], []
    open_frame, open_alt = None, None
    for step in script:
        kind = step[0]
        if kind == "frame":
            open_frame = [y, None, step[1]]
            y += HEAD_ROOM
        elif kind == "end":
            open_frame[1] = y + 4
            frames.append(open_frame)
            y += END_PAD + GAP
        elif kind == "alt":
            open_alt = [y, None, [(y, step[1])]]
            y += GUARD
        elif kind == "else":
            open_alt[2].append((y + 2, step[1]))
            y += GUARD
        elif kind == "endalt":
            open_alt[1] = y + 4
            alts.append(open_alt)
            open_alt = None
            y += END_PAD + 4
        elif kind == "msg":
            _, a, b, text, back = (*step, False)[:5]
            draws.append(("msg", a, b, y + 20, text, back, open_alt is not None))
            y += MSG
        elif kind == "self":
            draws.append(("self", step[1], y + 4, step[2], open_alt is not None))
            y += SELF
    bottom = max(f[1] for f in frames) + 2
    if bottom > 936:
        PROBLEMS.append(f"sequence {fig.number}: frames end at {bottom}, beyond the footer")
    for y0, y1, title in frames:
        fig.rect(62, y0, 1474, y1 - y0, PANEL, BORDER, 10)
    ax0, ax1 = xs[alt_from] - 36, 1526
    for y0, y1, guards in alts:
        fig.rect(ax0, y0, ax1 - ax0, y1 - y0, "#fff", LIFE, 8, 1.6)
        fig.parts.append(
            f'<path d="M {ax0} {y0 + 8} Q {ax0} {y0} {ax0 + 8} {y0} L {ax0 + 50} {y0} L {ax0 + 50} {y0 + 13} '
            f'L {ax0 + 40} {y0 + 22} L {ax0} {y0 + 22} Z" fill="{LIFE}"/>'
        )
        fig.text(ax0 + 9, y0 + 17, "alt", 15, 700, "white")
    for i, (x, name) in enumerate(zip(xs, names)):
        fig.rect(x - bw / 2, top, bw, 56, INK if i == 0 else GREEN, rx=14)
        fig.text(x, top + 36, name, 20, 700, "white", "middle")
        fits(name, 20, 700, bw - 18, "lifeline")
        fig.line([(x, top + 58), (x, bottom)], dashed=True, color=LIFE, sw=1.6)
    for y0, y1, title in frames:  # above the lifelines so they do not cut the title
        fig.label(78, y0 + 21, title, 15, 700, GREEN, "start", bg=PANEL)
    for y0, y1, guards in alts:
        for i, (gy, text) in enumerate(guards):
            if i:
                fig.line([(ax0, gy), (ax1, gy)], dashed=True, color=LIFE, sw=1.4)
            fig.label(ax0 + (60 if i == 0 else 14), gy + 18, text, 15, 700, GREEN, "start", bg="#fff")
    for d in draws:
        if d[0] == "msg":
            _, a, b, y, text, back, inside = d
            xa, xb = xs[a], xs[b]
            fig.line([(xa, y), (xb, y)], dashed=back, arrow="a")
            weight = 400 if back else 700
            fig.label((xa + xb) / 2, y - 8, text, 17, weight, MUTED if back else INK, bg="#fff" if inside else PANEL)
            fits(text, 17, weight, abs(xb - xa) - 14, f"sequence {fig.number} message")
        else:
            _, a, y, text, inside = d
            x = xs[a]
            fig.line([(x, y), (x + 64, y), (x + 64, y + 20), (x + 2, y + 20)], arrow="a")
            fig.label(x + 78, y + 16, text, 16, 400, INK, "start", bg="#fff" if inside else PANEL)


def dialogue():
    f = Figure(
        4,
        "시퀀스 다이어그램  Ⅰ  고객 호출과 상담",
        "훈련생이 답변을 확인하고 전송할 때마다 한 차례씩 대화합니다. 횟수나 시간이 지나도 상담이 자동으로 종료되지 않습니다.",
        "AI 호출에 실패하면 그 차례를 저장하지 않습니다. 작성한 문장을 유지한 채 다시 시도하거나 로컬로 계속할 수 있습니다.",
    )
    U, V, A, E, D, L = range(6)
    sequence(f, ["훈련생", "Vue 창구 화면", "Django API", "상담 엔진·모델", "저장소", "외부 LLM · 선택"], [
        ("frame", "시작"),
        ("msg", V, A, "근무 시작 · 인원·난이도·방식"),
        ("msg", A, D, "기존 근무 보관 · 상황과 근거 복사"),
        ("msg", A, V, "호출 번호·고객 첫 대사", True),
        ("end",),
        ("frame", "반복  ·  사용자가 전송한 경우"),
        ("msg", U, V, "말하기·입력·선택"),
        ("msg", V, A, "확인 후 전송 · revision · ai"),
        ("msg", A, D, "AI 선택 시 일일 호출 한도 확보 · 초과 시 429"),
        ("msg", A, E, "상황·이력·발언 전달"),
        ("alt", "[AI 선택 · 키와 모델 설정됨]"),
        ("msg", E, L, "고객 역할 요청 · JSON"),
        ("msg", L, E, "대사·표정·이해 여부", True),
        ("self", E, "규칙으로 위험 표현·이해 조건 재확인"),
        ("else", "[AI 실패 · 시간 초과·인증·한도·서버·형식]"),
        ("msg", E, A, "AIServiceError · 원인 종류", True),
        ("msg", A, V, "원인별 안내 · 이 차례 저장 안 함", True),
        ("else", "[로컬 · 키 없음 또는 로컬 선택]"),
        ("self", E, "2글자 유사도·규칙 응답 · 모호하면 되묻기"),
        ("endalt",),
        ("msg", E, A, "고객 대사와 반응", True),
        ("msg", A, D, "버전 일치 시 두 발화와 상태 저장"),
        ("msg", A, V, "표정·이해도·다음 선택지", True),
        ("msg", V, U, "자막과 선택한 음성", True),
        ("end",),
    ], alt_from=1)
    f.save("04-dialogue.svg")


def evaluation():
    f = Figure(
        5,
        "시퀀스 다이어그램  Ⅱ  평가와 보고서",
        "완료한 고객별 평가를 근무 단위로 집계합니다. 재도전할 때는 선택한 답변 직전까지의 대화와 당시 자료를 복사합니다.",
        "검증할 수 없는 항목은 판단을 보류하고 종합 등급도 유보합니다. 금융 용어 데이터는 평가 근거로 쓰지 않습니다.",
    )
    U, V, A, E, D, L = range(6)
    sequence(f, ["훈련생", "Vue 창구 화면", "Django API", "평가 엔진·모델", "저장소", "외부 LLM · 선택"], [
        ("frame", "고객별 평가"),
        ("msg", U, V, "상담 마치기"),
        ("msg", V, A, "평가 요청 · revision · ai"),
        ("msg", A, D, "소유자·버전 확인 · AI 선택 시 호출 한도 확보"),
        ("msg", A, E, "대화·기준·출처 전달"),
        ("self", E, "기준별 관련 구절 검색"),
        ("alt", "[AI 선택 · 키와 모델 설정됨]"),
        ("msg", E, L, "대화·기준·근거 문서 · JSON 판정 요청"),
        ("msg", L, E, "항목별 판정·발화 번호·인용", True),
        ("self", E, "인용 발화·원문·기준 제목 검증 · 이중부정·모호 표현은 부분 충족까지"),
        ("else", "[AI 실패 · 시간 초과·인증·한도·서버·형식]"),
        ("msg", E, A, "AIServiceError · 원인 종류", True),
        ("msg", A, V, "원인별 안내 · 대화 기록 유지", True),
        ("else", "[로컬 · 키 없음 또는 로컬 선택]"),
        ("self", E, "유사도·규칙 판정 · 위험 표현은 판단 보류 · 모호 표현 보정"),
        ("endalt",),
        ("msg", E, A, "항목별 판정과 점수", True),
        ("msg", A, D, "고객별 보고서 저장"),
        ("msg", A, V, "상담 결과 및 다음 진행 안내", True),
        ("end",),
        ("frame", "전체 보고서"),
        ("msg", V, A, "마지막 고객 이후 근무 종료"),
        ("msg", A, D, "종료 시각 기록 · 보고서 조회"),
        ("msg", A, V, "총점·등급·발언·개선 예시", True),
        ("end",),
    ], alt_from=1)
    f.save("05-evaluation.svg")


def glossary():
    f = Figure(
        6,
        "시퀀스 다이어그램  Ⅲ  금융 용어 조회와 추천",
        "용어 목록은 화면을 열 때 한 번 받아 브라우저에서 검색합니다. 추천 용어는 훈련생이 버튼을 누를 때만 서버에서 고릅니다.",
        "추천에는 화면에 나온 고객 발화만 씁니다. 숨은 사정·정답 예문·행원 발화는 쓰지 않으며, 용어는 평가 근거가 아닙니다.",
    )
    U, V, A, E, D = range(5)
    sequence(f, ["훈련생", "Vue 화면", "Django API", "상담 엔진", "저장소 · 용어"], [
        ("frame", "화면 열기  ·  한 번"),
        ("msg", V, A, "GET /api/glossary"),
        ("msg", A, D, "FinancialTerm 866건 조회"),
        ("msg", A, V, "용어·분야·제공기관·기준일", True),
        ("self", V, "메모리에 보관 · 실패하면 쉬운 풀이 20건만 검색"),
        ("end",),
        ("frame", "/glossary/ 용어사전 · 상담 중 오른쪽 패널 검색  ·  서버 호출 없음"),
        ("msg", U, V, "검색어 입력"),
        ("self", V, "띄어쓰기·대소문자 정리 · 표제어·앞부분 일치 우선 · 상담 중 최대 12건"),
        ("msg", V, U, "풀이·기관·기준일·원문 링크", True),
        ("end",),
        ("frame", "추천 용어  ·  훈련생이 버튼을 누른 경우만"),
        ("msg", U, V, "추천 용어 보기"),
        ("msg", V, A, "GET /api/read/{id}/terms"),
        ("msg", A, D, "소유자 확인 · 현재 고객 · 용어 읽기 전용 조회"),
        ("alt", "[상담 중]"),
        ("msg", A, E, "화면에 나온 고객 발화 · 용어 목록"),
        ("self", E, "마지막 고객 발화와 대조 · 없으면 이전 발화"),
        ("msg", E, A, "최대 3건 · 근거 발화", True),
        ("msg", A, V, "용어·근거 발화·revision", True),
        ("else", "[보고서 작성 후]"),
        ("msg", A, V, "409 · 상담 중에만 볼 수 있음", True),
        ("endalt",),
        ("msg", V, U, "같은 차례에만 표시 · 다음 응답 후 숨김", True),
        ("end",),
    ], alt_from=1)
    f.save("06-glossary.svg")


def pdf():
    from playwright.sync_api import sync_playwright

    pages = "".join(
        f'<section>{(DOCS / name).read_text(encoding="utf-8")}</section>'
        for name in sorted(p.name for p in DOCS.glob("0[1-6]-*.svg"))
    )
    html = (
        "<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
        f"<title>뱅크롤플 {VERSION} | 시스템 설계</title><style>"
        "@page{size:1600px 1020px;margin:0}html,body{margin:0}"
        "section{width:1600px;height:1020px;page-break-after:always;overflow:hidden}"
        "section:last-child{page-break-after:auto}svg{display:block}</style></head>"
        f"<body>{pages}</body></html>"
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN"))
        page = browser.new_page()
        page.set_content(html)
        page.pdf(
            path=str(DOCS / f"BankRoleplay-Design-{VERSION}.pdf"),
            width="1600px",
            height="1020px",
            print_background=True,
        )
        browser.close()


if __name__ == "__main__":
    usecases()
    erd()
    classes()
    dialogue()
    evaluation()
    glossary()
    if "--pdf" in sys.argv:
        pdf()
    for problem in PROBLEMS:
        print("LAYOUT", problem)
    sys.exit(1 if PROBLEMS else 0)
