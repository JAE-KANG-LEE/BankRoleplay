from io import StringIO
from django.core.management import call_command
from django.test import TestCase
from .models import FinancialTerm


class DictionaryTests(TestCase):
    def test_public_data_and_reimport(self):
        self.assertEqual(FinancialTerm.objects.count(),866)
        call_command("loaddata","financial_terms",stdout=StringIO())
        self.assertEqual(FinancialTerm.objects.count(),866)
        self.assertFalse(FinancialTerm.objects.filter(description="").exists())
        self.assertEqual(FinancialTerm.objects.values("topic").distinct().order_by().count(),7)
        self.assertEqual(FinancialTerm.objects.get(key="보이스피싱").source_id,"15163690")
        self.assertEqual(FinancialTerm.objects.filter(organization="예금보험공사").count(),62)

    def test_dictionary_is_read_only(self):
        self.assertEqual(self.client.get("/glossary/").status_code,200)
        self.assertEqual(self.client.post("/api/glossary").status_code,405)
        data=self.client.get("/api/glossary").json()["entries"]
        self.assertEqual(len(data),len({entry["key"] for entry in data}))
        self.assertEqual(len(data),866)
        self.assertTrue(all(row["organization"] and row["as_of"] for row in data))
