import json
import os
import re
from datetime import date
from urllib.parse import urlencode
from urllib.request import urlopen
from dataclasses import asdict
from django.core.management.base import BaseCommand, CommandError
from training.catalog import CASES, skill
from training.models import Scenario


def disclosure_date(row):
    """공시 기준일을 ISO 형식으로 돌려줍니다.

    금감원 응답의 dcls_month(YYYYMM)는 공시 제출월이고, dcls_strt_day(YYYYMMDD)가
    실제 공시 시작일입니다. 시작일이 유효하면 그 날짜를, 없으면 제출월(YYYY-MM)을
    쓰고, 둘 다 읽을 수 없으면 None을 돌려 해당 상품을 건너뜁니다.
    """
    day = str(row.get("dcls_strt_day") or "").strip()
    if re.fullmatch(r"\d{8}", day):
        try:
            return date(int(day[:4]), int(day[4:6]), int(day[6:])).isoformat()
        except ValueError:
            pass
    month = str(row.get("dcls_month") or "").strip()
    if re.fullmatch(r"\d{6}", month) and 1 <= int(month[4:]) <= 12:
        return month[:4] + "-" + month[4:]
    return None


def products(data, kind="savings"):
    seen = set()
    for row in data["baseList"]:
        for opt in data["optionList"]:
            fields = ("fin_co_no", "fin_prdt_cd", "dcls_month")
            if any(not row.get(f) or row[f] != opt.get(f) for f in fields):
                continue
            base = opt.get("intr_rate")
            maximum = opt.get("intr_rate2")
            if (
                not row.get("spcl_cnd")
                or base is None
                or maximum is None
                or float(maximum) <= float(base)
            ):
                continue
            identity = (row["fin_co_no"], row["fin_prdt_cd"])
            disclosed = disclosure_date(row)
            if identity in seen or not disclosed:
                continue
            seen.add(identity)
            label = row["kor_co_nm"] + " " + row["fin_prdt_nm"]
            option = " · ".join(
                filter(
                    None,
                    [
                        str(opt["save_trm"]) + "개월",
                        opt["intr_rate_type_nm"],
                        opt.get("rsrv_type_nm"),
                    ],
                )
            )
            rates = f"기본 연 {base}% / 최고 연 {maximum}%"
            spec = dict(
                CASES["savings"],
                title=(
                    ("공시 적금 · " if kind == "savings" else "공시 예금 · ") + label
                )[:70],
                source="금융감독원 금융상품 한눈에 · " + label,
                url="https://finlife.fss.or.kr/",
                date=disclosed,
                disclosed_month=str(row["dcls_month"]),
                passage=f"{label} · {option} · {rates}. 우대조건 공시 원문 · "
                + row["spcl_cnd"],
                open=[f"{label} {option}을 봤는데 저도 연 {maximum}%인가요?"],
                hidden=["이 은행은 오늘 처음 이용해요."],
                ending="우대조건에 해당하는지 확인한 다음 결정할게요.",
                retry="저도 그 조건이 맞는지 어떻게 확인해요?",
            )
            spec["skills"] = [
                asdict(
                    skill(
                        "기본·최고금리 구분",
                        "기본 금리|최고 금리",
                        "그럼 저는요?",
                        rates + "입니다. 조건에 따라 달라집니다.",
                    )
                ),
                asdict(
                    skill(
                        "우대조건 대조",
                        "거래 조건|처음 이용하시나요",
                        "{hidden}",
                        "처음 이용하시나요? 공시된 우대조건을 하나씩 확인해 볼까요?",
                    )
                ),
                asdict(CASES["savings"]["skills"][2]),
            ]
            spec["skills"][2]["reply"] = spec["ending"]
            spec["skills"][2].update(
                model="최고금리를 받기 위한 조건을 같이 정리해 볼까요?",
                examples=[
                    "최고금리를 받기 위한 조건을 같이 정리해 볼까요?",
                    "함께 정리해 볼까요",
                ],
            )
            spec["category"] = "공시 적금" if kind == "savings" else "공시 예금"
            for criterion in spec["skills"]:
                criterion["examples"] = list(criterion["examples"])
            yield identity, spec


def extract(data):
    try:
        return next(products(data))[1]
    except StopIteration:
        raise ValueError() from None


class Command(BaseCommand):
    help = "금융감독원 은행권 적금·정기예금의 우대조건이 있는 상품을 가져옵니다."

    def add_arguments(self, parser):
        parser.add_argument(
            "--kind", choices=["savings", "deposit", "all"], default="all"
        )
        parser.add_argument("--limit", type=int, default=3, help="종류별 상품 수")
        parser.add_argument("--pages", type=int, default=2)

    def handle(self, *args, **opts):
        from hashlib import sha256
        from django.db import transaction
        from django.core.exceptions import ValidationError

        key = os.getenv("FSS_API_KEY")
        if not key:
            raise CommandError("FSS_API_KEY 환경변수가 필요합니다.")
        if not 1 <= opts["limit"] <= 30 or not 1 <= opts["pages"] <= 10:
            raise CommandError("상품 수는 1~30, 페이지는 1~10 사이로 정해 주세요.")
        selected = {}
        for kind, endpoint in [
            ("savings", "savingProductsSearch"),
            ("deposit", "depositProductsSearch"),
        ]:
            if opts["kind"] not in (kind, "all"):
                continue
            found = 0
            try:
                for page in range(1, opts["pages"] + 1):
                    query = urlencode(dict(auth=key, topFinGrpNo="020000", pageNo=page))
                    with urlopen(
                        "https://finlife.fss.or.kr/finlifeapi/"
                        + endpoint
                        + ".json?"
                        + query,
                        timeout=15,
                    ) as response:
                        data = json.load(response)["result"]
                    if data.get("err_cd") != "000":
                        raise ValueError()
                    for identity, spec in products(data, kind):
                        slug = (
                            "fss-"
                            + kind
                            + "-"
                            + sha256(json.dumps(identity).encode()).hexdigest()[:14]
                        )
                        if slug in selected:
                            continue
                        selected[slug] = spec
                        found += 1
                        if found >= opts["limit"]:
                            break
                    if found >= opts["limit"] or page >= int(
                        data.get("max_page_no") or 1
                    ):
                        break
                if not found:
                    raise ValueError()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                raise CommandError(
                    "공시 응답 또는 우대조건을 확인할 수 없습니다. 기존 자료를 유지합니다."
                ) from None
        with transaction.atomic():
            for slug, spec in selected.items():
                obj, _ = Scenario.objects.update_or_create(
                    key=slug, defaults=dict(spec=spec, title=spec["title"])
                )
                try:
                    obj.full_clean()
                except ValidationError:
                    raise CommandError(
                        "공시 상품 형식 오류로 동기화를 취소했습니다."
                    ) from None
            # Re-read what was stored so a silent JSON/date mismatch fails loudly.
            stored = dict(
                Scenario.objects.filter(key__in=selected).values_list("key", "spec")
            )
            for slug, spec in selected.items():
                if stored.get(slug, {}).get("date") != spec["date"]:
                    raise CommandError("공시 기준일 저장을 확인하지 못해 동기화를 취소했습니다.")
        for spec in selected.values():
            self.stdout.write(
                spec["source"] + " · 공시 기준일 " + spec["date"]
            )
