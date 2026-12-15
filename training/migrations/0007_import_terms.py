"""Install the bundled public glossary on a fresh database or an upgrade from v4."""
import json
from pathlib import Path
from django.db import migrations

def seed(apps, schema_editor):
    term=apps.get_model("training","FinancialTerm")
    path=Path(__file__).resolve().parents[1]/"fixtures"/"financial_terms.json"
    data=json.loads(path.read_text(encoding="utf-8"))
    term.objects.using(schema_editor.connection.alias).bulk_create(
        [term(key=item["pk"], **item["fields"]) for item in data],
        batch_size=100,
    )

class Migration(migrations.Migration):
    dependencies=[("training","0006_financial_terms")]
    operations=[migrations.RunPython(seed,migrations.RunPython.noop)]
