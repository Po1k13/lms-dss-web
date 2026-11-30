"""Layanan audit terpusat. Dipanggil dari service, bukan dari template atau view
(Desain-Arsitektur.md §4.2)."""

from audit.models import AuditLog


def record(event_type, user=None, entity="", entity_id=None, before=None, after=None, detail=""):
    """Tulis satu entri audit. `user` boleh None (mis. login gagal tanpa akun dikenal)."""
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    return AuditLog.objects.create(
        user=user,
        event_type=event_type,
        entity=entity,
        entity_id=entity_id,
        before=before,
        after=after,
        detail=detail,
    )
