"""Tampilan tanpa penanda demo bila DEMO_MODE=False; status sintetis tetap tercatat di data."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.models import DataSource, Role, User
from audit.models import AuditLog, EventType
from dashboard import seeding
from tools import pasang_pythonanywhere as pasang


@pytest.mark.django_db
def test_halaman_masuk_bersih(client, settings):
    """Covers: NFR-10."""
    settings.DEMO_MODE = False
    html = client.get(reverse("accounts:session-login")).content.decode()
    assert "DATA SINTETIS" not in html and "Akun demo" not in html and "guru_demo" not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("akun", "rute"),
    [
        ("admin_demo", "audit:log-list"),
        ("guru_demo", "dashboard:teacher-view"),
        ("siswa_demo", "dashboard:student-view"),
    ],
)
def test_halaman_dalam_bersih(client, settings, password, akun, rute):
    """Covers: NFR-10, FR-34."""
    settings.DEMO_MODE = False
    call_command("seed_demo", "--seed", "42")
    AuditLog.objects.create(event_type=EventType.LOGIN, entity="x", detail="oleh Pak Dimas (fiktif).")
    AuditLog.objects.create(event_type=EventType.LOGIN_FAILED, entity="x", detail="akun tidak dikenal")
    client.force_login(User.objects.get(username=akun))
    html = client.get(reverse(rute)).content.decode()
    for kata in ("fiktif", "DATA SINTETIS", "Segera"):
        assert kata not in html
    if akun == "admin_demo":
        assert "oleh Pak Dimas." in html


@pytest.mark.django_db
def test_rapikan_nama_hanya_akun_sintetis():
    """Covers: NFR-10."""
    call_command("seed_demo", "--seed", "42")
    assert not User.objects.filter(full_name__contains="fiktif").exists()
    User.objects.filter(username="guru_demo").update(full_name="Pak Dimas (fiktif)")
    User.objects.create(
        username="lain", role=Role.GURU, full_name="X (fiktif)", data_source=DataSource.MANUAL
    )
    assert seeding.rapikan_nama() == 1 and seeding.rapikan_nama() == 0
    guru = User.objects.get(username="guru_demo")
    assert guru.full_name == "Pak Dimas" and guru.data_source == DataSource.SYNTHETIC
    assert User.objects.get(username="lain").full_name == "X (fiktif)"


def test_opsi_bersih_hanya_mengubah_demo_mode():
    """Covers: NFR-10."""
    hasil = pasang.atur_bersih("SECRET_KEY=a=b\nDEMO_MODE=True\nDEMO_PASSWORD=x\n")
    assert hasil == "SECRET_KEY=a=b\nDEMO_PASSWORD=x\nDEMO_MODE=False\n"
