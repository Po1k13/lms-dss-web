"""Tes skrip backup basis data (NFR-11, DF-006)."""

import sqlite3

import pytest

from tools import backup_db


def test_backup_sqlite_menyalin_data(tmp_path):
    """Covers: NFR-11 — salinan SQLite berisi data yang sama."""
    sumber = tmp_path / "asal.sqlite3"
    db = sqlite3.connect(sumber)
    db.execute("create table t(x)")
    db.execute("insert into t values (7)")
    db.commit()
    db.close()
    hasil = backup_db.backup(f"sqlite:///{sumber}", tmp_path / "backups", "uji")
    salinan = sqlite3.connect(hasil)
    assert salinan.execute("select x from t").fetchall() == [(7,)]
    salinan.close()


def test_backup_sqlite_sumber_tidak_ada_ditolak(tmp_path):
    """Covers: NFR-11 — tidak membuat backup kosong bila sumber tidak ada."""
    with pytest.raises(FileNotFoundError):
        backup_db.backup(f"sqlite:///{tmp_path / 'tidak-ada.sqlite3'}", tmp_path / "backups", "uji")
    assert list((tmp_path / "backups").iterdir()) == []


def test_backup_postgres_memanggil_pg_dump_tanpa_kata_sandi_di_argumen(tmp_path, monkeypatch):
    """Covers: NFR-11 — kata sandi lewat PGPASSWORD, bukan argumen."""
    panggilan = {}

    def tiru(perintah, check, env):
        panggilan["perintah"], panggilan["env"] = perintah, env

    monkeypatch.setattr(backup_db.subprocess, "run", tiru)
    hasil = backup_db.backup("postgres://pengguna:rahasia-uji@dbhost:5433/lmsdss", tmp_path, "uji")
    assert hasil.name == "lmsdss-uji.dump"
    assert panggilan["perintah"][0] == "pg_dump"
    assert "--port=5433" in panggilan["perintah"] and "--dbname=lmsdss" in panggilan["perintah"]
    assert not any("rahasia-uji" in a for a in panggilan["perintah"])
    assert panggilan["env"]["PGPASSWORD"] == "rahasia-uji"


def test_main_melaporkan_kegagalan(tmp_path, monkeypatch, capsys):
    """Covers: NFR-11 — kegagalan memberi kode keluar 1."""
    monkeypatch.setattr(backup_db, "ROOT", tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'tidak-ada.sqlite3'}")
    assert backup_db.main() == 1
    assert "Backup gagal" in capsys.readouterr().err
