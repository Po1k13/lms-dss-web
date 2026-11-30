#!/usr/bin/env python3
"""Backup basis data sebelum demo (NFR-11): `python tools/backup_db.py`.

PostgreSQL (bila `DATABASE_URL` mengarah ke sana) dibackup dengan `pg_dump`; selain itu berkas SQLite disalin
memakai API backup bawaan sehingga salinannya konsisten. Hasil disimpan di folder `backups/`.
"""

import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def backup_sqlite(sumber: Path, tujuan: Path) -> Path:
    if not sumber.is_file():
        raise FileNotFoundError(f"Basis data SQLite tidak ditemukan: {sumber}")
    asal, salinan = sqlite3.connect(sumber), sqlite3.connect(tujuan)
    try:
        asal.backup(salinan)
    finally:
        salinan.close()
        asal.close()
    return tujuan


def backup_postgres(url: str, tujuan: Path) -> Path:
    """Panggil pg_dump. Kata sandi diteruskan lewat PGPASSWORD, bukan lewat argumen perintah."""
    u = urlsplit(url)
    perintah = ["pg_dump", "--format=custom", f"--file={tujuan}", f"--host={u.hostname or 'localhost'}"]
    if u.port:
        perintah.append(f"--port={u.port}")
    if u.username:
        perintah.append(f"--username={unquote(u.username)}")
    perintah.append(f"--dbname={u.path.lstrip('/')}")
    env = {**os.environ}
    if u.password:
        env["PGPASSWORD"] = unquote(u.password)
    subprocess.run(perintah, check=True, env=env)
    return tujuan


def backup(url: str, folder: Path, cap: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    if url.startswith(("postgres://", "postgresql://")):
        return backup_postgres(url, folder / f"lmsdss-{cap}.dump")
    sumber = Path(url.removeprefix("sqlite:///")) if url else ROOT / "db.sqlite3"
    return backup_sqlite(sumber, folder / f"lmsdss-{cap}.sqlite3")


def main() -> int:
    load_dotenv(ROOT / ".env")
    try:
        hasil = backup(
            os.environ.get("DATABASE_URL", ""), ROOT / "backups", datetime.now().strftime("%Y%m%d-%H%M%S")
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Backup gagal: {exc}", file=sys.stderr)
        return 1
    print(f"Backup tersimpan: {hasil}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
