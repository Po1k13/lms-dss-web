"""Model penilaian dan kompetensi. Covers: FR-08..FR-13 (tabel assessment_components, grades,
competencies, student_competencies; Desain-Database.md Bab 3).

Nilai akhir tidak disimpan: dihitung saat dibutuhkan (BR-09). Komponen yang belum dinilai berarti tidak ada
baris `Grade`, bukan nilai nol.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from accounts.models import DataSource


class AssessmentComponent(models.Model):
    teaching_assignment = models.ForeignKey(
        "academics.TeachingAssignment", on_delete=models.PROTECT, related_name="components"
    )
    name = models.CharField(max_length=100)
    weight = models.DecimalField("bobot (%)", max_digits=5, decimal_places=2)

    class Meta:
        db_table = "assessment_components"
        constraints = [
            models.UniqueConstraint(fields=["teaching_assignment", "name"], name="uq_components_ta_name"),
            models.CheckConstraint(
                condition=Q(weight__gt=0) & Q(weight__lte=100), name="ck_components_weight"
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.weight}%)"


class Grade(models.Model):
    component = models.ForeignKey(AssessmentComponent, on_delete=models.PROTECT, related_name="grades")
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="grades")
    score = models.DecimalField("nilai", max_digits=5, decimal_places=2)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(default=timezone.now)
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "grades"
        constraints = [
            models.UniqueConstraint(fields=["component", "student"], name="uq_grades_component_student"),
            models.CheckConstraint(condition=Q(score__gte=0) & Q(score__lte=100), name="ck_grades_score"),
            models.CheckConstraint(
                condition=Q(data_source__in=DataSource.values), name="ck_grades_data_source"
            ),
        ]
        indexes = [models.Index(fields=["student"], name="ix_grades_student")]


class Competency(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = "competencies"

    def __str__(self):
        return self.name


class StudentCompetency(models.Model):
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="competencies")
    competency = models.ForeignKey(Competency, on_delete=models.PROTECT, related_name="assessments")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="+")
    rubric = models.SmallIntegerField("rubrik")
    note = models.TextField("catatan", blank=True, default="")
    assessed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    assessed_at = models.DateTimeField(default=timezone.now)
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "student_competencies"
        constraints = [
            models.CheckConstraint(condition=Q(rubric__gte=1) & Q(rubric__lte=4), name="ck_sc_rubric"),
            models.CheckConstraint(condition=Q(data_source__in=DataSource.values), name="ck_sc_data_source"),
        ]
        indexes = [
            models.Index(fields=["student", "competency", "-assessed_at"], name="ix_sc_latest"),
        ]
