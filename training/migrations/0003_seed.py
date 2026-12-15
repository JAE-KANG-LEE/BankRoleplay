from dataclasses import asdict
from django.db import migrations

def seed(apps,editor):
    from training.catalog import CASES
    for key,template in CASES.items():
        data=dict(template,skills=[asdict(x) for x in template["skills"]],date="2026-12-04")
        scenario=apps.get_model("training","Scenario").objects.create(key=key,title=data["title"],spec=data)
        if key in ("fund","savings"):
            apps.get_model("training","Passage").objects.create(scenario=scenario,source="금융소비자보호법 제19조 제1항 발췌",date="2026-12-01",text="일반금융소비자가 이해할 수 있도록 설명하여야 한다.",url="https://www.law.go.kr/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1031274847")

class Migration(migrations.Migration):
    dependencies=[("training","0002_scenario_shift_mode_profile_passage")]
    operations=[migrations.RunPython(seed)]
