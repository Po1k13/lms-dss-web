import pytest


@pytest.fixture(autouse=True)
def _env_demo(monkeypatch, settings):
    settings.DEMO_MODE = True  # tidak bergantung pada .env lokal
    monkeypatch.setenv("DEMO_PASSWORD", "Demo-Uji-2026!")
    # hasher cepat khusus tes agar pembuatan banyak akun tidak lambat; produksi memakai PBKDF2 bawaan
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def password():
    return "Demo-Uji-2026!"
