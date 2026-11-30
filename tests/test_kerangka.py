"""Tes kerangka (paket 5.0): model users, login/logout, layout dasar, banner DEMO_MODE, seed_demo."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import DataSource, Role, User


@pytest.mark.django_db
def test_user_memakai_tabel_users_dan_hash_kata_sandi(password):
    """Covers: FR-01, FR-03, NFR-01 — tabel `users`, kata sandi ter-hash."""
    u = User.objects.create_user("uji", password, role=Role.GURU, full_name="Guru Uji")
    assert User._meta.db_table == "users"
    assert u.password != password and u.check_password(password)


@pytest.mark.django_db
def test_role_tidak_dikenal_ditolak_database():
    with pytest.raises(IntegrityError):
        User.objects.bulk_create([User(username="x", full_name="x", role="SUPER", password="x")])


@pytest.mark.django_db
def test_user_manager_menolak_username_kosong():
    with pytest.raises(ValueError):
        User.objects.create_user("", "x", role=Role.SISWA)
    with pytest.raises(ValueError):
        User.objects.create_user("u", "x", role="LAIN")


@pytest.mark.django_db
def test_properti_role():
    a = User(username="a", role=Role.ADMIN)
    g = User(username="g", role=Role.GURU)
    s = User(username="s", role=Role.SISWA)
    assert a.is_admin_role and g.is_guru_role and s.is_siswa_role
    assert str(a) == "a"


def test_halaman_login_tampil_dengan_banner(client, settings):
    settings.DEMO_MODE = True
    r = client.get(reverse("accounts:session-login"))
    assert r.status_code == 200
    html = r.content.decode()
    assert "DATA SINTETIS — bukan data siswa nyata" in html
    assert 'for="id_username"' in html


def test_banner_hilang_bila_demo_mode_mati(client, settings):
    settings.DEMO_MODE = False
    html = client.get(reverse("accounts:session-login")).content.decode()
    assert "DATA SINTETIS" not in html


@pytest.mark.django_db
def test_login_benar_masuk_beranda_dan_menu_sesuai_role(client, password):
    """Covers: FR-01, UC-01 — login berhasil; sidebar memakai menu role."""
    User.objects.create_user("guru1", password, role=Role.GURU, full_name="Guru Satu")
    r = client.post(
        reverse("accounts:session-login"), {"username": "guru1", "password": password}, follow=True
    )
    assert r.redirect_chain and r.status_code == 200
    html = r.content.decode()
    assert "Guru Satu" in html and "Penilaian" in html and "Segera" in html


@pytest.mark.django_db
def test_login_salah_ditolak_dengan_pesan_umum(client, password):
    User.objects.create_user("siswa1", password, role=Role.SISWA)
    r = client.post(reverse("accounts:session-login"), {"username": "siswa1", "password": "salah"})
    assert r.status_code == 200 and "tidak sesuai" in r.content.decode()


@pytest.mark.django_db
def test_akun_nonaktif_tidak_dapat_login(client, password):
    User.objects.create_user("nonaktif", password, role=Role.SISWA, is_active=False)
    r = client.post(reverse("accounts:session-login"), {"username": "nonaktif", "password": password})
    assert "tidak sesuai" in r.content.decode()


@pytest.mark.django_db
def test_beranda_butuh_login(client):
    r = client.get(reverse("home"))
    assert r.status_code == 302 and "masuk" in r["Location"]


@pytest.mark.django_db
def test_logout_lewat_post_mengakhiri_sesi(client, password):
    User.objects.create_user("a1", password, role=Role.ADMIN)
    client.post(reverse("accounts:session-login"), {"username": "a1", "password": password})
    r = client.post(reverse("accounts:session-logout"))
    assert r.status_code == 302
    assert client.get(reverse("home")).status_code == 302


@pytest.mark.django_db
def test_navigasi_tanpa_login_kosong(client):
    r = client.get(reverse("accounts:session-login"))
    assert "menu_groups" not in r.context


@pytest.mark.django_db
def test_seed_demo_membuat_akun_demo_sintetis():
    call_command("seed_demo", "--seed", "42")
    demo = User.objects.filter(username__in=["admin_demo", "guru_demo", "siswa_demo"])
    assert sorted(demo.values_list("username", flat=True)) == ["admin_demo", "guru_demo", "siswa_demo"]
    assert not demo.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert User.objects.get(username="admin_demo").role == Role.ADMIN


@pytest.mark.django_db
def test_seed_demo_butuh_kata_sandi(monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD")
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_demo")


@pytest.mark.django_db
def test_indeks_role_ada():
    with CaptureQueriesContext(connection):
        names = [i.name for i in User._meta.indexes]
    assert "ix_users_role" in names


def test_database_url_kosong_memakai_sqlite():
    """Covers: NFR-13 — regresi DF-005: `DATABASE_URL=` kosong tidak boleh membuat aplikasi gagal start."""
    akar = Path(__file__).resolve().parent.parent
    kode = (
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.DATABASES['default']['ENGINE'])"
    )
    env = {**os.environ, "DATABASE_URL": "", "DJANGO_SETTINGS_MODULE": "config.settings"}
    hasil = subprocess.run([sys.executable, "-c", kode], cwd=akar, env=env, capture_output=True, text=True)
    assert hasil.returncode == 0, hasil.stderr
    assert hasil.stdout.strip() == "django.db.backends.sqlite3"
