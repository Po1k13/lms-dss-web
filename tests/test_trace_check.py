"""Tes untuk tools/trace_check.py (Keputusan-Proyek.md §1f)."""

import csv
from pathlib import Path

from tools import trace_check

HEADER = trace_check.HEADER


def tulis_csv(path: Path, rows: list[list[str]]):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)


MUST_LENGKAP = ["FR-01", "Must", "UC-01", "US-01", "users", "accounts:session-login", "TC-001", "rencana"]


def siapkan(tmp_path, rows, tes: str | None = None, model: str | None = None):
    (tmp_path / "docs").mkdir()
    tulis_csv(tmp_path / "docs" / "traceability.csv", rows)
    if tes is not None:
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_x.py").write_text(tes, encoding="utf-8")
    if model is not None:
        (tmp_path / "app1").mkdir()
        (tmp_path / "app1" / "models.py").write_text(model, encoding="utf-8")
    return tmp_path


def test_csv_repositori_lulus():
    """CSV traceability yang disalin dari SRS lulus pemeriksaan (34 FR, 29 Must)."""
    root = Path(__file__).resolve().parent.parent
    assert trace_check.main(["--root", str(root)]) == 0


def test_lulus_pada_data_lengkap(tmp_path, capsys):
    root = siapkan(tmp_path, [MUST_LENGKAP])
    assert trace_check.main(["--root", str(root)]) == 0
    assert "trace_check lulus" in capsys.readouterr().out


def test_fr_must_tanpa_tc_gagal(tmp_path, capsys):
    row = MUST_LENGKAP.copy()
    row[6] = ""
    assert trace_check.main(["--root", str(siapkan(tmp_path, [row]))]) == 1
    assert "FR Must tanpa TC" in capsys.readouterr().out


def test_fr_must_tanpa_uc_tabel_route_us_gagal(tmp_path, capsys):
    for idx, nama in ((2, "UC"), (3, "US"), (4, "tabel"), (5, "route")):
        row = MUST_LENGKAP.copy()
        row[idx] = ""
        d = tmp_path / nama
        d.mkdir()
        assert trace_check.main(["--root", str(siapkan(d, [row]))]) == 1
        assert f"FR Must tanpa {nama}" in capsys.readouterr().out


def test_fr_should_boleh_tanpa_tc(tmp_path):
    row = ["FR-04", "Should", "UC-03", "US-04", "users", "accounts:profile-edit", "", "rencana"]
    assert trace_check.main(["--root", str(siapkan(tmp_path, [row]))]) == 0


def test_tabel_dan_route_tidak_valid(tmp_path, capsys):
    row = MUST_LENGKAP.copy()
    row[4] = "tabel_palsu"
    row[5] = "luar:abc"
    assert trace_check.main(["--root", str(siapkan(tmp_path, [row]))]) == 1
    keluar = capsys.readouterr().out
    assert "tabel tidak terdaftar" in keluar and "route tidak sesuai konvensi" in keluar


def test_header_salah(tmp_path, capsys):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "traceability.csv").write_text("A,B\n1,2\n", encoding="utf-8")
    assert trace_check.main(["--root", str(tmp_path)]) == 1
    assert "Kolom CSV harus" in capsys.readouterr().out


def test_csv_tidak_ada(tmp_path, capsys):
    assert trace_check.main(["--root", str(tmp_path)]) == 1
    assert "tidak ditemukan" in capsys.readouterr().out


def test_tes_merujuk_tc_tidak_terdaftar_gagal(tmp_path, capsys):
    tes = 'def test_tc_099_x():\n    """Covers: FR-01, UC-01"""\n'
    assert trace_check.main(["--root", str(siapkan(tmp_path, [MUST_LENGKAP], tes))]) == 1
    assert "TC-099 yang tidak terdaftar" in capsys.readouterr().out


def test_tes_merujuk_fr_dan_uc_tidak_terdaftar(tmp_path, capsys):
    tes = 'def test_tc_001_x():\n    """Covers: FR-02, UC-02"""\n'
    assert trace_check.main(["--root", str(siapkan(tmp_path, [MUST_LENGKAP], tes))]) == 1
    keluar = capsys.readouterr().out
    assert "FR-02 yang tidak terdaftar" in keluar and "UC-02 yang tidak terdaftar" in keluar


def test_tc_bukan_milik_fr_yang_dicakup(tmp_path, capsys):
    rows = [
        MUST_LENGKAP,
        ["FR-02", "Must", "UC-01", "US-02", "users", "accounts:access-denied", "TC-005", "rencana"],
    ]
    tes = 'def test_tc_005_x():\n    """Covers: FR-01"""\n'
    assert trace_check.main(["--root", str(siapkan(tmp_path, rows, tes))]) == 1
    assert "tidak termasuk TC milik FR" in capsys.readouterr().out


def test_tes_sesuai_lulus(tmp_path):
    tes = 'def test_tc_001_login():\n    """Covers: FR-01, UC-01"""\n'
    assert trace_check.main(["--root", str(siapkan(tmp_path, [MUST_LENGKAP], tes))]) == 0


def test_model_dengan_tabel_di_luar_daftar_gagal(tmp_path, capsys):
    model = 'class A:\n    class Meta:\n        db_table = "tabel_liar"\n'
    assert trace_check.main(["--root", str(siapkan(tmp_path, [MUST_LENGKAP], None, model))]) == 1
    assert "di luar 24 tabel terkunci" in capsys.readouterr().out


def test_fr_ganda_dan_status_tidak_valid(tmp_path, capsys):
    a = MUST_LENGKAP.copy()
    b = MUST_LENGKAP.copy()
    b[7] = "selesai"
    assert trace_check.main(["--root", str(siapkan(tmp_path, [a, b]))]) == 1
    keluar = capsys.readouterr().out
    assert "baris ganda" in keluar and "status tidak valid" in keluar


def test_id_format_salah(tmp_path, capsys):
    row = MUST_LENGKAP.copy()
    row[2] = "UC-1"
    row[6] = "TC-1"
    assert trace_check.main(["--root", str(siapkan(tmp_path, [row]))]) == 1
    assert "ID UC tidak valid" in capsys.readouterr().out
