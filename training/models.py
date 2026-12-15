import uuid
from django.db import models


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    owner = models.UUIDField(db_index=True)
    started = models.DateTimeField(auto_now_add=True)
    ended = models.DateTimeField(null=True)
    parked = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    cases = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner"],
                condition=models.Q(ended__isnull=True, parked=False),
                name="one_active_desk",
            )
        ]

    mode = models.CharField(max_length=12, default="shift")


class Profile(models.Model):
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE)
    owner = models.UUIDField(default=uuid.uuid4, unique=True)


class Scenario(models.Model):
    key = models.SlugField(unique=True)
    title = models.CharField("제목", max_length=70)
    enabled = models.BooleanField("사용", default=True)
    spec = models.JSONField("고객 설정 · 기준 · 참고 구절")

    def clean(self):
        from django.core.exceptions import ValidationError

        def valid(s):
            return isinstance(s, str) and bool(s.strip())

        d = self.spec
        try:
            for field in ("category", "mood", "retry", "source", "passage"):
                if not valid(d[field]):
                    raise ValueError(field)
            for field in ("open", "hidden", "names", "unsafe"):
                a = d[field]
                if (
                    not isinstance(a, list)
                    or (field != "unsafe" and not a)
                    or not all(map(valid, a))
                ):
                    raise ValueError(field)
            if not 1 <= len(d["skills"]) <= 8:
                raise ValueError("skills")
            for skill in d["skills"]:
                if not all(valid(skill[f]) for f in ("title", "reply", "model")):
                    raise ValueError("skills")
                if (
                    not isinstance(skill["examples"], list)
                    or not skill["examples"]
                    or not all(map(valid, skill["examples"]))
                ):
                    raise ValueError("examples")
            for field in ("url", "ending", "date"):
                if field in d and not isinstance(d[field], str):
                    raise ValueError(field)
            if d.get("url") and not d["url"].startswith("https://"):
                raise ValueError("url")
        except (TypeError, KeyError, ValueError) as e:
            raise ValidationError("설정 확인이 필요합니다 · " + str(e))

    def __str__(self):
        return self.title


class Passage(models.Model):
    scenario = models.ForeignKey(
        Scenario, on_delete=models.CASCADE, related_name="notes"
    )
    source = models.CharField("문서명 · 조항", max_length=200)
    text = models.TextField("원문 구절", max_length=1800)
    date = models.DateField("기준일")
    url = models.URLField("출처", blank=True)


class RequestBudget(models.Model):
    day = models.DateField(primary_key=True)
    used = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveBigIntegerField(default=0)
    output_tokens = models.PositiveBigIntegerField(default=0)
    speech_chars = models.PositiveBigIntegerField(default=0)


class FinancialTerm(models.Model):
    key = models.CharField(primary_key=True, max_length=120)
    title = models.CharField("금융 용어", max_length=120)
    description = models.TextField("설명")
    topic = models.CharField("분야", max_length=40)
    organization = models.CharField("제공기관", max_length=80)
    source_id = models.CharField("공공데이터 ID", max_length=20)
    as_of = models.DateField("자료 기준일")

    class Meta:
        ordering = ("key",)

    def __str__(self):
        return self.title
