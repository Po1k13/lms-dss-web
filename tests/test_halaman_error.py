"""Tes halaman error bertema 403/404/500 (paket 5.4; NFR-05). Covers: FR-02, NFR-05."""

import pytest
from django.test import RequestFactory

from audit.models import AuditLog, EventType
from config import views
from tests.factories import make_admin

pytestmark = pytest.mark.django_db


def test_404_bertema_untuk_pengguna_login_dan_tamu(client):
    """Covers: NFR-05."""
    r = client.get("/halaman-yang-tidak-ada/")
    assert r.status_code == 404
    isi = r.content.decode()
    assert "Halaman tidak ditemukan" in isi and "Masuk" in isi
    client.force_login(make_admin())
    r2 = client.get("/halaman-yang-tidak-ada/")
    assert r2.status_code == 404 and "Kembali ke beranda" in r2.content.decode()
    assert not AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).exists()  # 404 bukan akses ditolak


def test_id_tidak_ada_pada_route_dengan_pk_memberi_404(client):
    """Covers: NFR-05."""
    client.force_login(make_admin())
    assert client.get("/kompetisi/99999/").status_code == 404


def test_500_mandiri_tanpa_menu():
    """Covers: NFR-05."""
    r = views.server_error(RequestFactory().get("/"))
    assert r.status_code == 500
    isi = r.content.decode()
    assert "Terjadi kesalahan pada sistem" in isi and "sidebar" not in isi


def test_403_tetap_tercatat_audit(client):
    """Covers: FR-02."""
    admin = make_admin()
    client.force_login(admin)
    assert client.get("/dashboard/guru/").status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=admin).exists()
