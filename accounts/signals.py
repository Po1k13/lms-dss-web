"""Pencatatan audit login (FR-01, FR-34)."""

from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from audit import services as audit
from audit.models import EventType


@receiver(user_logged_in)
def catat_login(sender, request, user, **kwargs):
    audit.record(EventType.LOGIN, user=user, entity="accounts:session-login", detail="login berhasil")


@receiver(user_login_failed)
def catat_login_gagal(sender, credentials, request=None, **kwargs):
    nama = (credentials or {}).get("username", "")
    audit.record(
        EventType.LOGIN_FAILED,
        user=None,
        entity="accounts:session-login",
        detail=f"login gagal untuk username '{nama}'"[:500],
    )
