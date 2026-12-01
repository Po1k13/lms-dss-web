#!/usr/bin/env python3
"""Memasang LMS-DSS di PythonAnywhere. Jalankan di konsol Bash: `python3.13 tools/pasang_pythonanywhere.py`.

Membuat .venv, memasang paket, menulis .env (kata sandi demo ditanyakan, tidak ditampilkan), migrasi,
collectstatic, seed_demo, lalu mengisi berkas WSGI web app. Aman dijalankan ulang; .env yang ada dipakai lagi.
Opsi `--bersih` menyembunyikan penanda data sintetis (DEMO_MODE=False).
Langkah lengkap: docs/Panduan-Deploy-PythonAnywhere.md.
"""

import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def alamat(pengguna: str, domain: str) -> str:
    return f"{pengguna.lower()}.{domain}"


def sandi_contoh(root: Path) -> str:
    for baris in (root / ".env.example").read_text(encoding="utf-8").splitlines():
        if baris.startswith("DEMO_PASSWORD="):
            return baris.split("=", 1)[1].strip()
    return ""


def periksa_sandi(sandi: str, contoh: str) -> str:
    """Mengembalikan alasan penolakan, atau string kosong bila kata sandi diterima."""
    if len(sandi) < 12:
        return "Minimal 12 karakter."
    if sandi == contoh:
        return "Jangan memakai nilai pada .env.example."
    if any(c in sandi for c in "'\"\\ #$"):
        return "Jangan memakai spasi, tanda kutip, garis miring terbalik, # atau $."
    return ""


def isi_env(host: str, sandi: str, root: Path) -> str:
    baris = [
        f"SECRET_KEY={secrets.token_urlsafe(50)}",
        "DEBUG=False",
        "ONLINE=True",
        # Pengalihan ke HTTPS diatur lewat tombol "Force HTTPS" pada tab Web.
        "SSL_REDIRECT=False",
        f"ALLOWED_HOSTS={host}",
        f"CSRF_TRUSTED_ORIGINS=https://{host}",
        "DEMO_MODE=True",
        f"MEDIA_ROOT={(root / 'media').as_posix()}",
        f"DEMO_PASSWORD={sandi}",
    ]
    return "\n".join(baris) + "\n"


def atur_bersih(isi: str) -> str:
    """Isi .env dengan DEMO_MODE=False; baris lain tidak berubah."""
    baris = [b for b in isi.splitlines() if not b.startswith("DEMO_MODE=")]
    return "\n".join([*baris, "DEMO_MODE=False"]) + "\n"


def isi_wsgi(root: Path) -> str:
    return f"""# Dibuat oleh tools/pasang_pythonanywhere.py
import os
import sys

sys.path.insert(0, "{root.as_posix()}")
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
"""


def berkas_wsgi(host: str) -> Path:
    return Path("/var/www") / (host.replace(".", "_") + "_wsgi.py")


def tulis_wsgi(tujuan: Path, root: Path) -> bool:
    """Menimpa berkas WSGI web app (yang lama disalin ke .bak). False bila web app belum dibuat."""
    if not tujuan.exists():
        return False
    cadangan = root / (tujuan.name + ".bak")
    if not cadangan.exists():
        cadangan.write_bytes(tujuan.read_bytes())
    tujuan.write_text(isi_wsgi(root), encoding="utf-8")
    return True


def tanya_sandi(contoh: str) -> str:
    while True:
        sandi = getpass.getpass("Kata sandi baru untuk akun demo (tidak tampil saat diketik): ")
        alasan = periksa_sandi(sandi, contoh)
        if not alasan and getpass.getpass("Ketik sekali lagi: ") != sandi:
            alasan = "Kedua isian berbeda."
        if not alasan:
            return sandi
        print(alasan)


def run(*args: str) -> None:
    print("$", " ".join(args), flush=True)
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    if sys.version_info < (3, 10):  # noqa: UP036  (konsol hosting bisa memanggil Python lama)
        sys.exit("Perlu Python 3.10 atau lebih baru, misalnya: python3.13 tools/pasang_pythonanywhere.py")
    host = alamat(getpass.getuser(), os.environ.get("PYTHONANYWHERE_DOMAIN", "pythonanywhere.com"))
    versi = f"{sys.version_info.major}.{sys.version_info.minor}"
    print(f"Alamat: https://{host} | Python {versi}")

    py = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not py.exists():
        run(sys.executable, "-m", "venv", ".venv")
    run(str(py), "-m", "pip", "install", "--quiet", "--no-cache-dir", "-r", "requirements.txt")

    env = ROOT / ".env"
    if env.exists():
        print("Berkas .env sudah ada, dipakai lagi.")
    else:
        env.write_text(isi_env(host, tanya_sandi(sandi_contoh(ROOT)), ROOT), encoding="utf-8")
        env.chmod(0o600)
    if "--bersih" in sys.argv[1:]:
        env.write_text(atur_bersih(env.read_text(encoding="utf-8")), encoding="utf-8")
        print("DEMO_MODE=False: penanda data sintetis disembunyikan.")

    run(str(py), "manage.py", "migrate", "--noinput")
    run(str(py), "manage.py", "collectstatic", "--noinput", "--clear")
    run(str(py), "manage.py", "seed_demo", "--seed", "42")

    wsgi = berkas_wsgi(host)
    print("\n=== Selesai. Lanjutkan di tab Web ===")
    if tulis_wsgi(wsgi, ROOT):
        print(f"Berkas WSGI sudah diisi: {wsgi}")
    else:
        print(f"Web app belum ada ({wsgi}). Buat dulu (Manual configuration, Python {versi}),")
        print("lalu jalankan skrip ini sekali lagi.")
    print(f"1. Virtualenv: {ROOT / '.venv'}")
    print(f"2. Pastikan versi Python web app: {versi}")
    print("3. Aktifkan Force HTTPS")
    print(f"4. Klik Reload, lalu buka https://{host}")


if __name__ == "__main__":
    main()
