"""Skrip pasang PythonAnywhere: bagian yang dapat diuji tanpa akun."""

import os
import subprocess
import sys
from pathlib import Path

from tools import pasang_pythonanywhere as pasang

AKAR = Path(__file__).resolve().parent.parent
SANDI = "Sandi-Uji-Panjang-91"


def test_alamat_dan_berkas_wsgi():
    """Covers: NFR-13."""
    host = pasang.alamat("Contoh", "pythonanywhere.com")
    assert host == "contoh.pythonanywhere.com"
    assert pasang.berkas_wsgi(host).name == "contoh_pythonanywhere_com_wsgi.py"


def test_kata_sandi_lemah_ditolak():
    """Covers: NFR-01."""
    contoh = pasang.sandi_contoh(AKAR)
    assert contoh
    for lemah in ("pendek", contoh, "ada spasi di dalamnya", "tanda#pagar-panjang"):
        assert pasang.periksa_sandi(lemah, contoh)
    assert pasang.periksa_sandi(SANDI, contoh) == ""


def test_env_yang_ditulis_menghasilkan_pengaturan_online(tmp_path):
    """Covers: NFR-02."""
    host = "contoh.pythonanywhere.com"
    isi = pasang.isi_env(host, SANDI, tmp_path)
    env = {k: v for k, v in os.environ.items() if k != "RENDER_EXTERNAL_HOSTNAME"}
    env.update(dict(b.split("=", 1) for b in isi.splitlines()))
    env["DJANGO_SETTINGS_MODULE"] = "config.settings"
    cetak = (
        "import django; django.setup(); from django.conf import settings as s; "
        "print(s.ONLINE, s.DEBUG, s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, "
        "s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS)"
    )
    hasil = subprocess.run(
        [sys.executable, "-c", cetak], cwd=AKAR, env=env, capture_output=True, text=True, check=True
    )
    assert hasil.stdout.strip() == f"True False False True ['{host}'] ['https://{host}']"


def test_wsgi_ditulis_dengan_cadangan(tmp_path):
    """Covers: NFR-13."""
    tujuan = tmp_path / "contoh_wsgi.py"
    assert pasang.tulis_wsgi(tujuan, tmp_path) is False
    tujuan.write_text("# bawaan\n", encoding="utf-8")
    assert pasang.tulis_wsgi(tujuan, tmp_path) is True
    assert pasang.tulis_wsgi(tujuan, tmp_path) is True
    assert (tmp_path / "contoh_wsgi.py.bak").read_text(encoding="utf-8") == "# bawaan\n"
    compile(tujuan.read_text(encoding="utf-8"), "wsgi", "exec")


def test_uji_wsgi_membaca_status_halaman(db, settings):
    """Covers: NFR-13."""
    from django.core.wsgi import get_wsgi_application

    from tools import uji_wsgi

    settings.ALLOWED_HOSTS = ["contoh.pythonanywhere.com"]
    status, isi = uji_wsgi.minta(get_wsgi_application(), "contoh.pythonanywhere.com", "/akun/masuk/")
    assert status.startswith("200") and b"Masuk ke LMS-DSS" in isi
