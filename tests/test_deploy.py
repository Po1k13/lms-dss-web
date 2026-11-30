"""Konfigurasi hosting online: pengerasan HTTPS dan penolakan kata sandi demo yang lemah."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from dotenv import dotenv_values

AKAR = Path(__file__).resolve().parent.parent
CETAK = (
    "import django; django.setup(); from django.conf import settings as s; "
    "print(s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, "
    "'demo.onrender.com' in s.ALLOWED_HOSTS, 'https://demo.onrender.com' in s.CSRF_TRUSTED_ORIGINS)"
)


def _pengaturan(**tambahan):
    env = {k: v for k, v in os.environ.items() if k not in {"ONLINE", "RENDER_EXTERNAL_HOSTNAME"}}
    env.update({"DJANGO_SETTINGS_MODULE": "config.settings", **tambahan})
    hasil = subprocess.run(
        [sys.executable, "-c", CETAK], cwd=AKAR, env=env, capture_output=True, text=True, check=True
    )
    return hasil.stdout.split()


def test_lokal_tidak_memaksa_https():
    """Covers: NFR-13."""
    assert _pengaturan() == ["False"] * 5


def test_di_render_https_dan_host_aktif():
    """Covers: NFR-02."""
    assert _pengaturan(RENDER_EXTERNAL_HOSTNAME="demo.onrender.com") == ["True"] * 5


@pytest.mark.django_db
@pytest.mark.parametrize("sandi", ["pendek", dotenv_values(AKAR / ".env.example")["DEMO_PASSWORD"]])
def test_online_menolak_kata_sandi_demo_lemah(settings, monkeypatch, sandi):
    """Covers: NFR-01."""
    settings.ONLINE = True
    monkeypatch.setenv("DEMO_PASSWORD", sandi)
    with pytest.raises(CommandError):
        call_command("seed_demo", "--seed", "42")


@pytest.mark.django_db
@pytest.mark.parametrize("online", [True, False])
def test_petunjuk_masuk_menyesuaikan(client, settings, online):
    """Covers: NFR-01."""
    settings.ONLINE = online
    isi = client.get(reverse("accounts:session-login")).content.decode()
    assert ("localhost:8000" in isi) is not online
