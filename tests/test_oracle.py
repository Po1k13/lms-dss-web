"""Tes engine terhadap oracle `docs/oracle-saw.xlsx`: rumus Excel dievaluasi dengan pustaka `formulas`
(bukan nilai hasil Python), lalu dibandingkan dengan `recommendations.engine`.

Covers: FR-21, FR-22, FR-23, UC-13, NFR-12 (TC-063..077 melalui data sintetis oracle).
"""

from decimal import Decimal as D
from pathlib import Path

import pytest
from openpyxl import load_workbook

from recommendations import engine as e
from tools.build_oracle import FIRST, SHEETS, bangun

ORACLE = Path(__file__).resolve().parent.parent / "docs" / "oracle-saw.xlsx"
KAT = 1


@pytest.fixture(scope="module")
def solusi():
    formulas = pytest.importorskip("formulas")
    model = formulas.ExcelModel().loads(str(ORACLE)).finish()
    return model.calculate()


def _sel(solusi, sheet, kolom, baris):
    nilai = solusi[f"'[{ORACLE.name}]{sheet.upper()}'!{kolom}{baris}"].value[0][0]
    return None if nilai == "" else nilai


def _desimal(v):
    return None if v is None else D(str(v))


def _hasil_engine(nama, cfg):
    ws = load_workbook(ORACLE)[nama]
    syarat = [e.Requirement("GRADE_LEVEL", grade_levels=("X", "XI"))]
    if cfg["min_nilai"] is not None:
        syarat.append(e.Requirement("MIN_SUBJECT_SCORE", subject_id=1, min_value=D(cfg["min_nilai"])))
    if cfg["min_rubrik"] is not None:
        syarat.append(e.Requirement("MIN_COMPETENCY", competency_id=1, min_value=D(cfg["min_rubrik"])))
    mapel = tuple(range(1, cfg["n_mapel"] + 1))
    b = cfg["bobot"]
    kriteria = [
        e.Criterion("C1", D(b[0]), related_subject_ids=mapel),
        e.Criterion("C2", D(b[1]), related_competency_ids=(1, 2)),
        e.Criterion("C3", D(b[2])),
        e.Criterion("C4", D(b[3])),
    ]
    siswa = []
    for i, baris in enumerate(cfg["siswa"]):
        nama_s, _, jenjang, n1, n2, r1, r2, minat, prestasi, menunggu, _ = baris
        nilai = {1: None if n1 is None else D(n1)}
        if cfg["n_mapel"] == 2:
            nilai[2] = None if n2 is None else D(n2)
        siswa.append(
            e.StudentFacts(
                student_id=i + 1,
                name=nama_s,
                grade_level=jenjang,
                subject_scores=nilai,
                rubrics={1: r1, 2: r2},
                interest={KAT: minat},
                achievement_levels={KAT: prestasi},
                pending_achievements={KAT: menunggu},
            )
        )
    del ws
    return e.jalankan(KAT, syarat, kriteria, siswa, e.Params(quota=cfg["kuota"]))


def test_berkas_oracle_sesuai_pembangun():
    """Covers: FR-22 (oracle di repo identik dengan keluaran `tools/build_oracle.py`)."""
    ws_repo, ws_baru = load_workbook(ORACLE), bangun()
    for nama in SHEETS:
        a = [[c.value for c in r] for r in ws_repo[nama].iter_rows()]
        b = [[c.value for c in r] for r in ws_baru[nama].iter_rows()]
        assert a == b, f"{nama}: jalankan python tools/build_oracle.py"


@pytest.mark.parametrize("nama", list(SHEETS))
def test_engine_sama_dengan_oracle_excel(solusi, nama):
    """Covers: FR-21, FR-22, FR-23, UC-13: status, kelengkapan, skor, peringkat, kuota, jumlah saran."""
    cfg = SHEETS[nama]
    hasil = _hasil_engine(nama, cfg)
    for i, r in enumerate(hasil):
        n = FIRST + i
        assert r.status == _sel(solusi, nama, "AD", n), r.name
        assert r.completeness == _desimal(_sel(solusi, nama, "AC", n)), r.name
        assert r.score == _desimal(_sel(solusi, nama, "AE", n)), r.name
        rank = _sel(solusi, nama, "AG", n)
        assert r.rank == (None if rank is None else int(rank)), r.name
        kuota = _sel(solusi, nama, "AH", n)
        assert r.in_quota == (kuota == "YA"), r.name
        saran = _sel(solusi, nama, "AI", n)
        if saran is not None:
            assert len(r.suggestions) == int(saran), r.name


def test_oracle_mencakup_semua_kasus_wajib(solusi):
    """Covers: FR-21, FR-22 (lolos penuh, data kosong + redistribusi, < 70%, gagal syarat, seri)."""
    status = {}
    for nama, cfg in SHEETS.items():
        for i, _ in enumerate(cfg["siswa"]):
            status.setdefault(_sel(solusi, nama, "AD", FIRST + i), []).append((nama, i))
    assert set(status) == {"MEMENUHI", "TIDAK_MEMENUHI", "PERLU_DILENGKAPI", "DATA_TIDAK_CUKUP"}
    olim = SHEETS["Olimpiade"]
    assert len(olim["siswa"]) == 10
    assert _sel(solusi, "Olimpiade", "AE", FIRST) == 81.7  # siswa A SRS
    assert _sel(solusi, "Olimpiade", "AE", FIRST + 1) == 64.9  # siswa B SRS
    assert any(s[9] for s in olim["siswa"])  # ada prestasi menunggu verifikasi
