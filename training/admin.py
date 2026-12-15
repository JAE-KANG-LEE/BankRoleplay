import json
from django import forms
from django.contrib import admin
from .models import Scenario, Passage


class ScenarioEditor(forms.ModelForm):
    category = forms.CharField(label="상담 분야")
    names = forms.CharField(label="고객 이름 후보", widget=forms.Textarea)
    mood = forms.CharField(label="초기 태도")
    opening = forms.CharField(label="고객 첫마디 후보", widget=forms.Textarea)
    hidden = forms.CharField(label="숨은 사정 후보", widget=forms.Textarea)
    retry = forms.CharField(label="돌발 재질문")
    ending = forms.CharField(label="행동 합의 시 마지막 말", required=False)
    source = forms.CharField(label="주 자료 제목")
    passage = forms.CharField(label="참고 구절", widget=forms.Textarea, max_length=3000)
    date = forms.CharField(label="자료 기준일")
    url = forms.URLField(label="공식 링크", required=False)
    unsafe = forms.CharField(
        label="검토가 필요한 표현", widget=forms.Textarea, required=False
    )
    criteria = forms.JSONField(
        label="평가 항목 목록",
        help_text="항목마다 title, examples(예문 목록), reply(고객 대사), model(모범 답변)을 적으세요. 사정 확인 항목의 reply에는 {hidden}을 넣습니다.",
        widget=forms.Textarea,
    )
    arrays = {
        "names": "names",
        "opening": "open",
        "hidden": "hidden",
        "unsafe": "unsafe",
    }
    strings = (
        "category",
        "mood",
        "retry",
        "ending",
        "source",
        "passage",
        "date",
        "url",
    )

    class Meta:
        model = Scenario
        exclude = ["spec"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        data = self.instance.spec or {}
        for field, key in self.arrays.items():
            self.fields[field].help_text = "한 줄에 하나씩 입력하세요."
            self.initial[field] = "\n".join(data.get(key, []))
        for field in self.strings:
            self.initial[field] = data.get(field, "")
        self.initial["criteria"] = data.get(
            "skills",
            [
                {
                    "title": "상황 확인",
                    "examples": ["어떤 일이세요?"],
                    "reply": "{hidden}",
                    "model": "어떤 일이세요?",
                }
            ],
        )

    def clean(self):
        data = super().clean()
        spec = {k: data[k] for k in self.strings if data.get(k)}
        for field, key in self.arrays.items():
            spec[key] = [
                s.strip() for s in data.get(field, "").splitlines() if s.strip()
            ]
        spec["skills"] = data.get("criteria", [])
        self.instance.spec = spec
        return data


class Notes(admin.StackedInline):
    model = Passage
    extra = 0


@admin.register(Scenario)
class ScenarioAdmin(admin.ModelAdmin):
    form = ScenarioEditor
    list_display = ("title", "key", "enabled")
    inlines = [Notes]
    save_as = True
