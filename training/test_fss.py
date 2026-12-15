"""sync_savings must store the disclosure date the FSS response actually states."""

import json
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from . import engine
from .models import Scenario


@patch.dict("os.environ", dict(FSS_API_KEY="local-sample"))
class DisclosureDateTests(TestCase):
    def run_sync(self, **dates):
        fields = dict(fin_co_no="009", fin_prdt_cd="A1", dcls_month="202609")
        base = dict(fields, kor_co_nm="예시은행", fin_prdt_nm="공시적금", spcl_cnd="급여이체 시 0.5%p", **dates)
        option = dict(fields, intr_rate=2.1, intr_rate2=3.0, save_trm=12, intr_rate_type_nm="단리")
        data = dict(err_cd="000", baseList=[base], optionList=[option])
        out = StringIO()
        with patch(
            "training.management.commands.sync_savings.urlopen",
            side_effect=lambda *a, **k: StringIO(json.dumps(dict(result=data))),
        ):
            call_command("sync_savings", "--kind", "savings", stdout=out)
        spec = Scenario.objects.get(key__startswith="fss-savings").spec
        return spec, out.getvalue()

    def test_start_day_is_stored_as_iso_date(self):
        spec, out = self.run_sync(dcls_strt_day="20260915", fin_co_subm_day="202609141030")
        self.assertEqual(spec["date"], "2026-09-15")
        self.assertEqual(spec["disclosed_month"], "202609")
        self.assertIn("공시 기준일 2026-09-15", out)
        docs = engine.sources(spec)
        self.assertEqual(docs[0]["date"], "2026-09-15")

    def test_month_fallback_and_invalid_day(self):
        self.assertEqual(self.run_sync()[0]["date"], "2026-09")
        self.assertEqual(self.run_sync(dcls_strt_day="20260231")[0]["date"], "2026-09")

    def test_unreadable_dates_are_skipped(self):
        from .management.commands.sync_savings import disclosure_date

        self.assertIsNone(disclosure_date(dict(dcls_month="2026", dcls_strt_day="")))
        self.assertIsNone(disclosure_date(dict(dcls_month="202613")))
