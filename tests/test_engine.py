"""Tes engine SPK (fungsi murni, tanpa basis data): TC-067..TC-077, aturan data kosong, seri, snapshot.

Angka acuan: SRS Bab 8.10 (contoh sintetis Tabel 8.5-8.9) dan oracle `docs/oracle-saw.xlsx` (tes_oracle).
Covers: FR-21, FR-22, FR-23, UC-13.
"""

from decimal import Decimal as D

import pytest

from recommendations import engine as e

KAT = 1  # kategori "Akademik & olimpiade" (bidang kompetisi)
MAT, ML, PM = 1, 1, 2  # id mapel Matematika; id kompetensi Matematika & logika, Pemecahan masalah

SYARAT = [
    e.Requirement("GRADE_LEVEL", grade_levels=("X", "XI"), label="Jenjang kelas X atau XI"),
    e.Requirement("MIN_SUBJECT_SCORE", subject_id=MAT, min_value=D(80), label="Nilai akhir Matematika >= 80"),
    e.Requirement("MIN_COMPETENCY", competency_id=ML, min_value=D(3), label="Matematika & logika >= 3"),
]
KRITERIA = [
    e.Criterion("C1", D(35), related_subject_ids=(MAT,)),
    e.Criterion("C2", D(30), related_competency_ids=(ML, PM)),
    e.Criterion("C3", D(20)),
    e.Criterion("C4", D(15)),
]
PARAM = e.Params(quota=2)


def siswa(sid, nama, jenjang="X", nilai=87, ml=4, pm=3, minat=4, prestasi=3, menunggu=0):
    return e.StudentFacts(
        student_id=sid,
        name=nama,
        grade_level=jenjang,
        subject_scores={MAT: None if nilai is None else D(nilai)},
        rubrics={ML: ml, PM: pm},
        interest={KAT: minat},
        achievement_levels={KAT: prestasi},
        pending_achievements={KAT: menunggu},
    )


def jalankan(*daftar, syarat=SYARAT, kriteria=KRITERIA, param=PARAM):
    return {r.student_id: r for r in e.jalankan(KAT, syarat, kriteria, list(daftar), param)}


# ---------------- contoh SRS 8.10 ----------------
def test_tc_071_siswa_a_lengkap_kelengkapan_100_skor_817():
    """Covers: FR-22, UC-13."""
    r = jalankan(siswa(1, "A"))[1]
    assert r.status == "MEMENUHI" and r.completeness == D(100) and r.score == D("81.7")
    k = {d.code: d for d in r.details}
    assert (k["C1"].normalized, k["C2"].normalized, k["C3"].normalized, k["C4"].normalized) == (
        D("0.87"),
        D("0.875"),
        D("0.8"),
        D("0.6"),
    )
    assert (k["C1"].contribution, k["C2"].contribution) == (D("30.45"), D("26.25"))


def test_tc_072_siswa_b_c3_kosong_c4_nol_redistribusi_skor_649():
    """Covers: FR-22, UC-13 (C3 kosong dikeluarkan; C4 tanpa prestasi = 0, bukan kosong)."""
    r = jalankan(siswa(2, "B", "XI", nilai=84, ml=3, pm=3, minat=None, prestasi=0))[2]
    assert r.completeness == D(80) and r.score == D("64.9")
    k = {d.code: d for d in r.details}
    assert k["C3"].missing and k["C3"].raw is None and k["C3"].contribution is None
    assert not k["C4"].missing and k["C4"].raw == D(0) and k["C4"].contribution == D(0)


def test_siswa_c_gagal_nilai_dan_kompetensi_tidak_dihitung_saw():
    """Covers: FR-21, UC-13 (SRS Tabel 8.7)."""
    r = jalankan(siswa(3, "C", nilai=72, ml=2, pm=3, minat=5, prestasi=2))[3]
    assert r.status == "TIDAK_MEMENUHI" and r.score is None and r.rank is None and not r.in_quota
    assert [f["req_type"] for f in r.failed_requirements] == ["MIN_SUBJECT_SCORE", "MIN_COMPETENCY"]
    assert r.details == []


# ---------------- FR-21 filter ----------------
def test_tc_067_memenuhi_semua_syarat_lanjut_saw():
    """Covers: FR-21, UC-13."""
    r = jalankan(siswa(1, "A"))[1]
    assert r.status == "MEMENUHI" and r.failed_requirements == [] and r.score is not None


def test_tc_068_gagal_satu_syarat_daftar_syarat_gagal():
    """Covers: FR-21, UC-13."""
    r = jalankan(siswa(1, "A", nilai=79))[1]
    assert r.status == "TIDAK_MEMENUHI"
    assert r.failed_requirements[0]["req_type"] == "MIN_SUBJECT_SCORE"
    assert r.failed_requirements[0]["actual"] == "79" and r.failed_requirements[0]["required"] == "80"


def test_tc_069_data_syarat_kosong_perlu_dilengkapi_bukan_tidak_memenuhi():
    """Covers: FR-21, UC-13."""
    r = jalankan(siswa(1, "A", nilai=None))[1]
    assert r.status == "PERLU_DILENGKAPI" and r.score is None
    assert r.missing_data and r.missing_data[0]["req_type"] == "MIN_SUBJECT_SCORE"
    r2 = jalankan(siswa(2, "B", ml=None))[2]
    assert r2.status == "PERLU_DILENGKAPI"


def test_tc_070_nilai_tepat_80_memenuhi_syarat_80():
    """Covers: FR-21, UC-13."""
    assert jalankan(siswa(1, "A", nilai=80))[1].status == "MEMENUHI"
    assert jalankan(siswa(2, "B", ml=3))[2].status == "MEMENUHI"  # rubrik tepat 3
    assert jalankan(siswa(3, "C", nilai=D("79.99")))[3].status == "TIDAK_MEMENUHI"


def test_gagal_didahulukan_atas_perlu_dilengkapi_tm15():
    """Covers: FR-21, UC-13 (TM-15)."""
    r = jalankan(siswa(1, "A", nilai=70, ml=None))[1]  # nilai gagal, rubrik kosong
    assert r.status == "TIDAK_MEMENUHI"


def test_jenjang_tidak_diizinkan_gagal():
    """Covers: FR-21, UC-13."""
    r = jalankan(siswa(1, "A", jenjang="XII"))[1]
    assert r.status == "TIDAK_MEMENUHI" and r.failed_requirements[0]["req_type"] == "GRADE_LEVEL"


def test_min_achievement_level_tanpa_prestasi_gagal_bukan_kosong_tm14():
    """Covers: FR-21, UC-13 (TM-14)."""
    syarat = SYARAT + [
        e.Requirement("MIN_ACHIEVEMENT_LEVEL", category_id=KAT, min_value=D(2), label="Prestasi >= tingkat 2")
    ]
    assert jalankan(siswa(1, "A", prestasi=0), syarat=syarat)[1].status == "TIDAK_MEMENUHI"
    assert jalankan(siswa(2, "B", prestasi=1), syarat=syarat)[2].status == "TIDAK_MEMENUHI"
    assert jalankan(siswa(3, "C", prestasi=2), syarat=syarat)[3].status == "MEMENUHI"


def test_kompetisi_tanpa_syarat_semua_memenuhi_filter():
    """Covers: FR-21, UC-13."""
    assert jalankan(siswa(1, "A"), syarat=[])[1].status == "MEMENUHI"


# ---------------- FR-22 kelengkapan dan peringkat ----------------
def kriteria_tanpa_syarat_nilai():
    return [
        e.Criterion("C1", D(20), related_subject_ids=(MAT,)),
        e.Criterion("C2", D(20), related_competency_ids=(ML, PM)),
        e.Criterion("C3", D(35)),
        e.Criterion("C4", D(25)),
    ]


def test_tc_073_kelengkapan_di_bawah_70_data_tidak_cukup_tanpa_peringkat():
    """Covers: FR-22, UC-13 (TM-07)."""
    r = jalankan(siswa(1, "A", minat=None), syarat=[], kriteria=kriteria_tanpa_syarat_nilai())[
        1
    ]  # C3 (35) kosong -> 65%
    assert r.status == "DATA_TIDAK_CUKUP" and r.completeness == D(65)
    assert r.score is None and r.rank is None and not r.in_quota
    assert r.missing_data and r.missing_data[0]["criterion"] == "C3"


def test_kelengkapan_tepat_70_lolos():
    """Covers: FR-22, UC-13 (ambang kelengkapan < 70 -> tidak cukup; 70 lolos)."""
    kriteria = [
        e.Criterion("C1", D(30), related_subject_ids=(MAT,)),
        e.Criterion("C2", D(30), related_competency_ids=(ML, PM)),
        e.Criterion("C3", D(25)),
        e.Criterion("C4", D(15)),
    ]
    r = jalankan(siswa(1, "A", ml=None, pm=None), syarat=[], kriteria=kriteria)[1]  # C2 kosong -> 70%
    assert r.status == "MEMENUHI" and r.completeness == D(70)


def test_tc_074_seri_urut_kelengkapan_lalu_c1_lalu_nama():
    """Covers: FR-22, UC-13."""
    # skor sama 69,0: G (C1 90), H (C1 80, rubrik 4/4, minat 2), I identik dengan G
    g = siswa(7, "Gita", nilai=90, ml=3, pm=3, minat=3, prestasi=1)
    h = siswa(8, "Hana", nilai=80, ml=4, pm=4, minat=2, prestasi=1)
    i = siswa(9, "Indra", nilai=90, ml=3, pm=3, minat=3, prestasi=1)
    hasil = jalankan(i, h, g)
    assert hasil[7].score == hasil[8].score == hasil[9].score == D("69.0")
    assert (hasil[7].rank, hasil[9].rank, hasil[8].rank) == (1, 2, 3)  # nama; C1 lebih rendah terakhir


def test_seri_skor_kelengkapan_lebih_tinggi_didahulukan():
    """Covers: FR-22, UC-13."""
    kriteria = [
        e.Criterion("C1", D(50), related_subject_ids=(MAT,)),
        e.Criterion("C2", D(30), related_competency_ids=(ML, PM)),
        e.Criterion("C3", D(20)),
    ]
    penuh = siswa(1, "Zahra", nilai=90, ml=4, pm=4, minat=2)  # 45 + 30 + 8 = 83,0 (kelengkapan 100)
    kurang = siswa(
        2, "Aldi", nilai=D("72.8"), ml=4, pm=4, minat=None
    )  # (36,4 + 30) / 80 = 83,0 (kelengkapan 80)
    hasil = jalankan(penuh, kurang, syarat=[], kriteria=kriteria)
    assert hasil[1].score == hasil[2].score == D("83.0")
    assert hasil[1].completeness == D(100) and hasil[2].completeness == D(80)
    assert (hasil[1].rank, hasil[2].rank) == (1, 2)  # kelengkapan menurun mengalahkan urutan nama


def test_urutan_rank_berurutan_dan_kuota():
    """Covers: FR-22, UC-13 (TM-07: hanya berskor yang diperingkat dan masuk kuota)."""
    a = siswa(1, "A")  # 81,7
    b = siswa(2, "B", "XI", nilai=84, ml=3, pm=3, minat=None, prestasi=0)  # 64,9
    c = siswa(3, "C", nilai=72, ml=2)  # gagal
    d = siswa(4, "D", nilai=80, ml=3, pm=3, minat=3, prestasi=2)  # 68,5
    hasil = jalankan(b, c, d, a)
    assert [hasil[i].rank for i in (1, 4, 2)] == [1, 2, 3]
    assert hasil[3].rank is None
    assert [hasil[i].in_quota for i in (1, 4, 2)] == [True, True, False]  # kuota 2


def test_pembulatan_setengah_ke_atas_tm09():
    """Covers: FR-22, UC-13 (64,875 -> 64,9; 0,25 -> 0,3)."""
    assert e.bulatkan_skor(D("64.875")) == D("64.9")
    assert e.bulatkan_skor(D("64.85")) == D("64.9")
    assert e.bulatkan_skor(D("64.849999")) == D("64.8")


def test_c1_dua_mapel_kosong_bila_salah_satu_belum_lengkap_tm11():
    """Covers: FR-22, UC-13 (TM-11)."""
    kriteria = [
        e.Criterion("C1", D(50), related_subject_ids=(MAT, 99)),
        e.Criterion("C2", D(50), related_competency_ids=(ML,)),
    ]
    s = siswa(1, "A", nilai=90, ml=4)
    s.subject_scores[99] = None
    r = jalankan(s, syarat=[], kriteria=kriteria)[1]
    assert {d.code: d.missing for d in r.details} == {"C1": True, "C2": False}
    assert r.completeness == D(50) and r.status == "DATA_TIDAK_CUKUP"
    s.subject_scores[99] = D(70)
    r2 = jalankan(s, syarat=[], kriteria=kriteria)[1]
    assert {d.code: d.raw for d in r2.details}["C1"] == D(80)  # rata-rata 90 dan 70


def test_kriteria_subset_c1_c2_c4_total_100():
    """Covers: FR-22, UC-13 (kompetisi boleh memakai subset kriteria)."""
    kriteria = [
        e.Criterion("C1", D(50), related_subject_ids=(MAT,)),
        e.Criterion("C2", D(30), related_competency_ids=(ML, PM)),
        e.Criterion("C4", D(20)),
    ]
    r = jalankan(siswa(1, "A", minat=None), syarat=SYARAT, kriteria=kriteria)[1]
    assert [d.code for d in r.details] == ["C1", "C2", "C4"]
    assert r.completeness == D(100) and r.score == D(
        "81.8"
    )  # 43,5 + 26,25 + 12 = 81,75 -> 81,8 (setengah ke atas)


# ---------------- FR-23 penjelasan ----------------
def test_tc_075_dua_faktor_pendukung_terbesar_dan_status_syarat():
    """Covers: FR-23, UC-13."""
    r = jalankan(siswa(1, "A"))[1]
    assert [f["criterion"] for f in r.supporting_factors] == ["C1", "C2"]  # 30,45 dan 26,25
    assert r.supporting_factors[0]["contribution"] == "30.45"


def test_tc_076_saran_untuk_r_di_bawah_ambang_berformat_tepat():
    """Covers: FR-23, UC-13."""
    r = jalankan(siswa(1, "A", nilai=85, ml=3, pm=2, minat=2, prestasi=1))[1]
    teks = [s["text"] for s in r.suggestions]
    assert teks == [
        "Tingkatkan Minat bidang (saat ini 2, minimal 3)",
        "Tingkatkan Prestasi terverifikasi (saat ini 1, minimal 3)",
    ]


def test_tc_077_r_tepat_06_tidak_memicu_saran_dan_data_kosong_ditandai():
    """Covers: FR-23, UC-13."""
    r = jalankan(siswa(1, "A", nilai=85, ml=3, pm=3, minat=3, prestasi=3))[1]
    assert r.suggestions == []  # C3 = 0,6 dan C4 = 0,6 tepat di ambang
    r2 = jalankan(siswa(2, "B", minat=None))[2]
    assert r2.missing_data == [
        {"criterion": "C3", "text": "Minat bidang: data belum ada. Isi kuesioner minat untuk melengkapinya."}
    ]
    assert all(s["text"].startswith("Tingkatkan") for s in r2.suggestions)
    assert not any("Minat bidang" in s["text"] for s in r2.suggestions)


def test_saran_c2_memakai_koma_desimal_indonesia():
    """Covers: FR-23, UC-13."""
    r = jalankan(siswa(1, "A", nilai=85, ml=3, pm=1, minat=5, prestasi=5))[1]  # c2 = 2 -> r 0,5
    assert [s["text"] for s in r.suggestions] == ["Tingkatkan Kompetensi terkait (saat ini 2, minimal 2,4)"]


def test_prestasi_menunggu_tidak_dihitung_dan_ditandai_tc052():
    """Covers: FR-16, FR-22, UC-13 (BR-14)."""
    r = jalankan(siswa(1, "A", prestasi=0, menunggu=2))[1]
    c4 = {d.code: d for d in r.details}["C4"]
    assert c4.raw == D(0) and not c4.missing
    assert "menunggu verifikasi" in c4.note and "2" in c4.note
    assert {d.code: d.note for d in r.details}["C1"] == ""


def test_skor_dapat_direkonstruksi_dari_detail_nfr12():
    """Covers: FR-22, NFR-12."""
    r = jalankan(siswa(2, "B", "XI", nilai=84, ml=3, pm=3, minat=None, prestasi=0))[2]
    hadir = [d for d in r.details if not d.missing]
    skor = sum(d.weight * d.normalized for d in hadir) / sum(d.weight for d in hadir) * 100
    assert e.bulatkan_skor(skor) == r.score == D("64.9")
    assert sum(d.weight for d in hadir) / sum(d.weight for d in r.details) * 100 == r.completeness


def test_snapshot_params_dan_json_serializable():
    """Covers: FR-20, NFR-12."""
    import json

    snap = e.snapshot(SYARAT, KRITERIA, PARAM)
    json.dumps(snap)
    assert snap["params"] == {
        "completeness_threshold": "70",
        "suggestion_threshold": "0.6",
        "quota": 2,
        "scales": {"C1": 100, "C2": 4, "C3": 5, "C4": 5},
    }
    assert [k["code"] for k in snap["criteria"]] == ["C1", "C2", "C3", "C4"]
    assert snap["requirements"][1]["min_value"] == "80"
    r = jalankan(siswa(1, "A", nilai=72, ml=2))[1]
    json.dumps(r.failed_requirements)


def test_validasi_konfigurasi_total_bobot_dan_kode():
    """Covers: FR-19, FR-20."""
    with pytest.raises(ValueError, match="100"):
        e.validasi_kriteria([e.Criterion("C1", D(60)), e.Criterion("C2", D(30))])
    with pytest.raises(ValueError, match="duplikat"):
        e.validasi_kriteria([e.Criterion("C1", D(50)), e.Criterion("C1", D(50))])
    with pytest.raises(ValueError, match="minimal"):
        e.validasi_kriteria([])
    e.validasi_kriteria([e.Criterion("C1", D(50)), e.Criterion("C4", D(50))])
