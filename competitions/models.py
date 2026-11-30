"""Model kompetisi, syarat wajib, dan kriteria SAW. Covers: FR-17..FR-19 (tabel competitions,
competition_requirements, competition_criteria; Desain-Database.md §3.16-3.18).

Satu kompetisi punya tepat satu guru pembina (BR-16, TM-02). Pemetaan mapel/kompetensi terkait disimpan
sebagai daftar id JSON pada `competition_criteria` (TM-01, TM-19) dan divalidasi di service.
"""

from django.db import models
from django.db.models import Q


class CompetitionStatus(models.TextChoices):
    DIRENCANAKAN = "DIRENCANAKAN", "Direncanakan"
    DIBUKA = "DIBUKA", "Dibuka"
    DITUTUP = "DITUTUP", "Ditutup"
    SELESAI = "SELESAI", "Selesai"


class RequirementType(models.TextChoices):
    GRADE_LEVEL = "GRADE_LEVEL", "Jenjang kelas"
    MIN_SUBJECT_SCORE = "MIN_SUBJECT_SCORE", "Nilai akhir minimum mapel"
    MIN_COMPETENCY = "MIN_COMPETENCY", "Rubrik minimum kompetensi"
    MIN_ACHIEVEMENT_LEVEL = "MIN_ACHIEVEMENT_LEVEL", "Tingkat minimum prestasi terverifikasi"


class Competition(models.Model):
    name = models.CharField("nama", max_length=200)
    organizer = models.CharField("penyelenggara", max_length=200)
    category = models.ForeignKey("profiles.InterestCategory", on_delete=models.PROTECT, related_name="+")
    level = models.SmallIntegerField("tingkat")
    coach = models.ForeignKey("accounts.Teacher", on_delete=models.PROTECT, related_name="competitions")
    registration_start = models.DateField(null=True, blank=True)
    registration_end = models.DateField(null=True, blank=True)
    event_start = models.DateField(null=True, blank=True)
    event_end = models.DateField(null=True, blank=True)
    quota = models.IntegerField("kuota")
    status = models.CharField(
        max_length=12, choices=CompetitionStatus.choices, default=CompetitionStatus.DIRENCANAKAN
    )
    url = models.CharField("tautan resmi", max_length=200, blank=True, default="")

    class Meta:
        db_table = "competitions"
        constraints = [
            models.CheckConstraint(condition=Q(level__gte=1) & Q(level__lte=5), name="ck_comp_level"),
            models.CheckConstraint(condition=Q(quota__gte=1), name="ck_comp_quota"),
            models.CheckConstraint(condition=Q(status__in=CompetitionStatus.values), name="ck_comp_status"),
            models.CheckConstraint(
                condition=Q(registration_end__isnull=True)
                | Q(registration_start__isnull=True)
                | Q(registration_end__gte=models.F("registration_start")),
                name="ck_comp_reg_dates",
            ),
            models.CheckConstraint(
                condition=Q(event_end__isnull=True)
                | Q(event_start__isnull=True)
                | Q(event_end__gte=models.F("event_start")),
                name="ck_comp_event_dates",
            ),
        ]
        indexes = [
            models.Index(fields=["coach"], name="ix_comp_coach"),
            models.Index(fields=["status"], name="ix_comp_status"),
        ]

    def __str__(self):
        return self.name


class CompetitionRequirement(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.PROTECT, related_name="requirements")
    req_type = models.CharField(max_length=24, choices=RequirementType.choices)
    subject = models.ForeignKey(
        "academics.Subject", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    competency = models.ForeignKey(
        "grading.Competency", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    category = models.ForeignKey(
        "profiles.InterestCategory", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    grade_levels = models.JSONField(null=True, blank=True)
    min_value = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "competition_requirements"
        constraints = [
            models.CheckConstraint(condition=Q(req_type__in=RequirementType.values), name="ck_req_type"),
            models.CheckConstraint(
                condition=(
                    Q(req_type="GRADE_LEVEL", grade_levels__isnull=False)
                    | Q(
                        req_type="MIN_SUBJECT_SCORE",
                        subject__isnull=False,
                        min_value__gte=0,
                        min_value__lte=100,
                    )
                    | Q(
                        req_type="MIN_COMPETENCY",
                        competency__isnull=False,
                        min_value__gte=1,
                        min_value__lte=4,
                    )
                    | Q(
                        req_type="MIN_ACHIEVEMENT_LEVEL",
                        category__isnull=False,
                        min_value__gte=1,
                        min_value__lte=5,
                    )
                ),
                name="ck_req_params",
            ),
        ]
        indexes = [models.Index(fields=["competition"], name="ix_req_competition")]


class CompetitionCriterion(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.PROTECT, related_name="criteria")
    code = models.CharField(max_length=2)
    weight = models.DecimalField("bobot (%)", max_digits=5, decimal_places=2)
    related_subject_ids = models.JSONField(default=list)
    related_competency_ids = models.JSONField(default=list)

    class Meta:
        db_table = "competition_criteria"
        constraints = [
            models.UniqueConstraint(fields=["competition", "code"], name="uq_crit_competition_code"),
            models.CheckConstraint(condition=Q(code__in=["C1", "C2", "C3", "C4"]), name="ck_crit_code"),
            models.CheckConstraint(condition=Q(weight__gt=0) & Q(weight__lte=100), name="ck_crit_weight"),
        ]
