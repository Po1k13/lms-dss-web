"""Audit log tambah-saja (tabel `audit_logs`). Covers: FR-34, FR-11, NFR-08.

Entri tidak dapat diubah atau dihapus lewat ORM maupun UI.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class EventType(models.TextChoices):
    LOGIN = "LOGIN", "Login berhasil"
    LOGIN_FAILED = "LOGIN_FAILED", "Login gagal"
    ACCESS_DENIED = "ACCESS_DENIED", "Akses ditolak"
    GRADE_CHANGE = "GRADE_CHANGE", "Perubahan nilai"
    COMPETENCY_CHANGE = "COMPETENCY_CHANGE", "Perubahan kompetensi"
    REQUIREMENT_CHANGE = "REQUIREMENT_CHANGE", "Perubahan syarat"
    CRITERIA_CHANGE = "CRITERIA_CHANGE", "Perubahan kriteria dan bobot"
    RECOMMENDATION_RUN = "RECOMMENDATION_RUN", "Run rekomendasi"
    REVIEW_DECISION = "REVIEW_DECISION", "Keputusan validasi"


class AppendOnlyError(Exception):
    """Dilempar bila ada upaya mengubah atau menghapus entri audit."""


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError("Audit log tidak dapat diubah.")

    def delete(self):
        raise AppendOnlyError("Audit log tidak dapat dihapus.")


class AuditLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_entries",
    )
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    entity = models.CharField(max_length=50, blank=True, default="")
    entity_id = models.BigIntegerField(null=True, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        db_table = "audit_logs"
        constraints = [
            models.CheckConstraint(condition=Q(event_type__in=EventType.values), name="ck_audit_event"),
        ]
        indexes = [
            models.Index(fields=["-created_at"], name="ix_audit_created"),
            models.Index(fields=["event_type", "-created_at"], name="ix_audit_event"),
            models.Index(fields=["entity", "entity_id"], name="ix_audit_entity"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Audit log tidak dapat diubah.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Audit log tidak dapat dihapus.")

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.event_type}"
