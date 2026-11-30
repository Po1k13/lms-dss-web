#!/usr/bin/env python3
"""Menjalankan aplikasi tanpa Docker dengan satu perintah: `python tools/bootstrap_local.py`.

Membuat venv (.venv), memasang requirements, menyalin .env.example menjadi .env bila belum ada, migrasi
SQLite, seed_demo, lalu menjalankan server di http://localhost:8000 (NFR-13, mode cadangan).
"""

import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"


def py_path() -> Path:
    return VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(*args: str) -> None:
    print("$", " ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    if not VENV.exists():
        print("Membuat venv ...")
        venv.create(VENV, with_pip=True)
    py = str(py_path())
    run(py, "-m", "pip", "install", "--quiet", "-r", "requirements.txt")
    env, contoh = ROOT / ".env", ROOT / ".env.example"
    if not env.exists():
        shutil.copy(contoh, env)
        print("Berkas .env dibuat dari .env.example")
    run(py, "manage.py", "migrate", "--noinput")
    run(py, "manage.py", "collectstatic", "--noinput")
    run(py, "manage.py", "seed_demo", "--seed", "42")
    print("Server berjalan. Buka http://localhost:8000 di peramban (hentikan dengan Ctrl+C).")
    run(py, "manage.py", "runserver", "127.0.0.1:8000")


if __name__ == "__main__":
    main()
