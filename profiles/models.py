"""Model minat dan prestasi. Covers: FR-14..FR-16 (tabel interest_categories, student_interests,
achievements; Desain-Database.md §3.13-3.15).

Versi minat berupa baris tambahan (tidak ada UPDATE atas pengisian lama). Prestasi berstatus final
(TERVERIFIKASI/DITOLAK) tidak diubah; revisi berupa pengajuan baru (TM-28).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from accounts.models import DataSource


class InterestCategory(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = "interest_categories"
        ordering = ["id"]

    def __str__(self):
        return self.name


class StudentInterest(models.Model):
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="interests")
    category = models.ForeignKey(InterestCategory, on_delete=models.PROTECT, related_name="+")
    version = models.IntegerField("versi")
    score = models.SmallIntegerField("skor")
    submitted_at = models.DateTimeField(default=timezone.now)
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "student_interests"
        constraints = [
            models.UniqueConstraint(fields=["student", "category", "version"], name="uq_si_student_cat_ver"),
            models.CheckConstraint(condition=Q(score__gte=1) & Q(score__lte=5), name="ck_si_score"),
            models.CheckConstraint(condition=Q(version__gte=1), name="ck_si_version"),
            models.CheckConstraint(condition=Q(data_source__in=DataSource.values), name="ck_si_data_source"),
        ]
        indexes = [models.Index(fields=["student", "version"], name="ix_si_student_version")]


class AchievementStatus(models.TextChoices):
    MENUNGGU = "MENUNGGU", "Menunggu"
    TERVERIFIKASI = "TERVERIFIKASI", "Terverifikasi"
    DITOLAK = "DITOLAK", "Ditolak"


class Achievement(models.Model):
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="achievements")
    category = models.ForeignKey(InterestCategory, on_delete=models.PROTECT, related_name="+")
    name = models.CharField("nama prestasi", max_length=200)
    level = models.SmallIntegerField("tingkat")
    year = models.SmallIntegerField("tahun")
    rank = models.CharField("peringkat", max_length=50, blank=True, default="")
    evidence_file = models.FileField(
        "bukti berkas", upload_to="bukti_prestasi/", max_length=255, blank=True, default=""
    )
    evidence_url = models.CharField("tautan bukti", max_length=200, blank=True, default="")
    status = models.CharField(max_length=14, choices=AchievementStatus.choices, default="MENUNGGU")
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_note = models.TextField("catatan verifikasi", blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "achievements"
        constraints = [
            models.CheckConstraint(condition=Q(level__gte=1) & Q(level__lte=5), name="ck_ach_level"),
            models.CheckConstraint(condition=Q(year__gte=1990) & Q(year__lte=2100), name="ck_ach_year"),
            models.CheckConstraint(condition=Q(status__in=AchievementStatus.values), name="ck_ach_status"),
            models.CheckConstraint(
                condition=~Q(evidence_file="") | ~Q(evidence_url=""), name="ck_ach_evidence"
            ),
            models.CheckConstraint(
                condition=~Q(status="DITOLAK") | ~Q(verification_note=""), name="ck_ach_reject_note"
            ),
            models.CheckConstraint(
                condition=(Q(status="MENUNGGU") & Q(verified_by__isnull=True))
                | (~Q(status="MENUNGGU") & Q(verified_by__isnull=False)),
                name="ck_ach_verified",
            ),
            models.CheckConstraint(condition=Q(data_source__in=DataSource.values), name="ck_ach_data_source"),
        ]
        indexes = [models.Index(fields=["student", "status"], name="ix_ach_student_status")]

    def __str__(self):
        return self.name
