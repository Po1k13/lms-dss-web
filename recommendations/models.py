"""Model run rekomendasi, hasil per siswa, rincian skor, dan keputusan validasi.

Covers: FR-20..FR-27 (tabel recommendation_runs, recommendations, recommendation_details,
recommendation_reviews; Desain-Database.md §3.19-3.22).

Semua tabel di sini tambah-saja (FR-26, NFR-08, NFR-12): run, hasil, rincian, dan keputusan tidak dapat
diubah atau dihapus lewat ORM maupun UI. Perubahan keputusan = baris `RecommendationReview` baru; baris
terbaru adalah keputusan yang berlaku (BR-25).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from audit.models import AppendOnlyError


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError("Riwayat rekomendasi tidak dapat diubah.")

    def delete(self):
        raise AppendOnlyError("Riwayat rekomendasi tidak dapat dihapus.")


class AppendOnlyModel(models.Model):
    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Riwayat rekomendasi tidak dapat diubah.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Riwayat rekomendasi tidak dapat dihapus.")


class FilterStatus(models.TextChoices):
    MEMENUHI = "MEMENUHI", "Memenuhi syarat"
    TIDAK_MEMENUHI = "TIDAK_MEMENUHI", "Tidak memenuhi syarat"
    PERLU_DILENGKAPI = "PERLU_DILENGKAPI", "Perlu dilengkapi"
    DATA_TIDAK_CUKUP = "DATA_TIDAK_CUKUP", "Data tidak cukup"


class Decision(models.TextChoices):
    SETUJUI = "SETUJUI", "Disetujui"
    TOLAK = "TOLAK", "Ditolak"
    TINJAU_ULANG = "TINJAU_ULANG", "Tinjau ulang"


class RecommendationRun(AppendOnlyModel):
    competition = models.ForeignKey("competitions.Competition", on_delete=models.PROTECT, related_name="runs")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="+")
    run_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    run_at = models.DateTimeField(default=timezone.now)
    snapshot_requirements = models.JSONField()
    snapshot_criteria = models.JSONField()
    snapshot_params = models.JSONField()
    candidate_count = models.IntegerField()

    class Meta:
        db_table = "recommendation_runs"
        constraints = [models.CheckConstraint(condition=Q(candidate_count__gte=0), name="ck_runs_count")]
        indexes = [models.Index(fields=["competition", "-run_at"], name="ix_runs_competition")]

    def __str__(self):
        return f"Run {self.pk} {self.competition} {self.run_at:%Y-%m-%d %H:%M}"


class Recommendation(AppendOnlyModel):
    run = models.ForeignKey(RecommendationRun, on_delete=models.PROTECT, related_name="results")
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="recommendations")
    status = models.CharField(max_length=16, choices=FilterStatus.choices)
    completeness = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    score = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    rank = models.IntegerField(null=True, blank=True)
    in_quota = models.BooleanField(default=False)
    failed_requirements = models.JSONField(default=list)
    missing_data = models.JSONField(default=list)
    supporting_factors = models.JSONField(default=list)
    suggestions = models.JSONField(default=list)

    class Meta:
        db_table = "recommendations"
        constraints = [
            models.UniqueConstraint(fields=["run", "student"], name="uq_rec_run_student"),
            models.CheckConstraint(condition=Q(status__in=FilterStatus.values), name="ck_rec_status"),
            models.CheckConstraint(
                condition=Q(completeness__isnull=True) | (Q(completeness__gte=0) & Q(completeness__lte=100)),
                name="ck_rec_completeness",
            ),
            models.CheckConstraint(
                condition=Q(score__isnull=True) | (Q(score__gte=0) & Q(score__lte=100)), name="ck_rec_score"
            ),
            models.CheckConstraint(
                condition=Q(status="MEMENUHI")
                | (Q(score__isnull=True) & Q(rank__isnull=True) & Q(in_quota=False)),
                name="ck_rec_scored",
            ),
        ]
        indexes = [
            models.Index(fields=["run", "rank"], name="ix_rec_run_rank"),
            models.Index(fields=["student"], name="ix_rec_student"),
        ]


class RecommendationDetail(AppendOnlyModel):
    recommendation = models.ForeignKey(Recommendation, on_delete=models.PROTECT, related_name="details")
    criterion_code = models.CharField(max_length=2)
    weight = models.DecimalField(max_digits=5, decimal_places=2)
    raw_value = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    normalized = models.DecimalField(max_digits=6, decimal_places=4, null=True, blank=True)
    contribution = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    is_missing = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "recommendation_details"
        constraints = [
            models.UniqueConstraint(fields=["recommendation", "criterion_code"], name="uq_det_rec_code"),
            models.CheckConstraint(
                condition=Q(criterion_code__in=["C1", "C2", "C3", "C4"]), name="ck_det_code"
            ),
            models.CheckConstraint(
                condition=Q(normalized__isnull=True) | (Q(normalized__gte=0) & Q(normalized__lte=1)),
                name="ck_det_normalized",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        is_missing=True,
                        raw_value__isnull=True,
                        normalized__isnull=True,
                        contribution__isnull=True,
                    )
                    | Q(
                        is_missing=False,
                        raw_value__isnull=False,
                        normalized__isnull=False,
                        contribution__isnull=False,
                    )
                ),
                name="ck_det_missing",
            ),
        ]


class RecommendationReview(AppendOnlyModel):
    recommendation = models.ForeignKey(Recommendation, on_delete=models.PROTECT, related_name="reviews")
    decision = models.CharField(max_length=12, choices=Decision.choices)
    reason = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reviewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "recommendation_reviews"
        constraints = [
            models.CheckConstraint(condition=Q(decision__in=Decision.values), name="ck_rev_decision"),
            models.CheckConstraint(condition=Q(decision="SETUJUI") | ~Q(reason=""), name="ck_rev_reason"),
        ]
        indexes = [models.Index(fields=["recommendation", "-reviewed_at"], name="ix_rev_latest")]
