"""Tes paket 5.3: FR-20..FR-24 dan FR-26 (TC-063..TC-081, TC-086, TC-087). ID TC mengikuti SRS Bab 5.

Data: contoh sintetis SRS Bab 8.10 (siswa A: 81,7; siswa B: 64,9; siswa C: gagal syarat).
"""

import time
from decimal import Decimal as D

import pytest
from django.urls import reverse

from audit.models import AppendOnlyError, AuditLog, EventType
from competitions.models import CompetitionCriterion, CompetitionRequirement
from grading.models import Competency, Grade, StudentCompetency
from profiles import services as profil
from recommendations.models import Recommendation, RecommendationDetail, RecommendationRun
from tests.factories import (
    add_member,
    kategori,
    make_admin,
    make_assignment,
    make_class,
    make_competition,
    make_components,
    make_student,
    make_subject,
    make_teacher,
    make_year,
)

pytestmark = pytest.mark.django_db


def _komp(code):
    return Competency.objects.get(code=code)


def _isi_nilai(ta, student, guru_user, nilai):
    for c in ta.components.all():
        Grade.objects.create(component=c, student=student, score=D(nilai), entered_by=guru_user)


def _rubrik(student, year, guru_user, ml, pm=None):
    for code, r in (("matematika_logika", ml), ("pemecahan_masalah", pm)):
        if r is not None:
            StudentCompetency.objects.create(
                student=student, competency=_komp(code), academic_year=year, rubric=r, assessed_by=guru_user
            )


def _minat(student, akademik):
    jawab = {k.pk: 3 for k in profil.daftar_kategori()}
    jawab[kategori().pk] = akademik
    profil.simpan_minat(student, jawab)


def _prestasi(student, guru_user, tingkat):
    a = profil.ajukan_prestasi(
        student,
        {
            "name": "Juara",
            "category": str(kategori().pk),
            "level": str(tingkat),
            "year": "2025",
            "evidence_url": "https://contoh.example/b",
        },
    )
    profil.putuskan_prestasi(guru_user, a.pk, "verifikasi")


def _pasang_konfigurasi(c, mat):
    CompetitionRequirement.objects.create(competition=c, req_type="GRADE_LEVEL", grade_levels=["X", "XI"])
    CompetitionRequirement.objects.create(
        competition=c, req_type="MIN_SUBJECT_SCORE", subject=mat, min_value=D(80)
    )
    CompetitionRequirement.objects.create(
        competition=c, req_type="MIN_COMPETENCY", competency=_komp("matematika_logika"), min_value=D(3)
    )
    ml, pm = _komp("matematika_logika").pk, _komp("pemecahan_masalah").pk
    for kode, bobot, mapel, komp in (
        ("C1", 35, [mat.pk], []),
        ("C2", 30, [], [ml, pm]),
        ("C3", 20, [], []),
        ("C4", 15, [], []),
    ):
        CompetitionCriterion.objects.create(
            competition=c, code=kode, weight=bobot, related_subject_ids=mapel, related_competency_ids=komp
        )


@pytest.fixture
def dunia():
    """Pembina guru1 (Matematika X-A); guru2 non-pembina (XI-A). Siswa A, C di X-A; B di XI-A (SRS 8.10)."""
    year = make_year()
    xa, xia = make_class(year, "X-A", "X"), make_class(year, "XI-A", "XI")
    mat = make_subject("MAT", "Matematika")
    gu, guru = make_teacher("guru1", "Pak Pembina")
    gu2, guru2 = make_teacher("guru2", "Bu Lain")
    ta_a = make_assignment(guru, mat, xa)
    ta_b = make_assignment(guru2, mat, xia)
    make_components(ta_a)
    make_components(ta_b)
    sa, a = make_student("siswa_a", "Ayu")
    sb, b = make_student("siswa_b", "Budi")
    sc, c = make_student("siswa_c", "Cahya")
    add_member(xa, a), add_member(xia, b), add_member(xa, c)
    _isi_nilai(ta_a, a, gu, 87), _isi_nilai(ta_b, b, gu2, 84), _isi_nilai(ta_a, c, gu, 72)
    _rubrik(a, year, gu, 4, 3), _rubrik(b, year, gu2, 3, 3), _rubrik(c, year, gu, 2, 3)
    _minat(a, 4), _minat(c, 5)  # siswa B belum mengisi kuesioner
    _prestasi(a, gu, 3), _prestasi(c, gu, 2)
    komp = make_competition(guru, "Olimpiade Matematika Tingkat Kota", quota=2)
    _pasang_konfigurasi(komp, mat)
    return dict(
        year=year, xa=xa, xia=xia, mat=mat, gu=gu, guru=guru, gu2=gu2, guru2=guru2, sa=sa, a=a, sb=sb, b=b,
        sc=sc, c=c, komp=komp, admin=make_admin(), ta_a=ta_a,
    )  # fmt: skip


def _jalankan(client, dunia, akun=None):
    client.force_login(akun or dunia["gu"])
    return client.post(reverse("recommendations:run-create"), {"kompetisi": dunia["komp"].pk}, follow=True)


def _hasil(dunia, run=None):
    run = run or RecommendationRun.objects.latest("id")
    return {r.student.user.username: r for r in run.results.select_related("student__user")}


# ---------------- FR-20 ----------------
def test_tc_063_pembina_jalankan_run_tersimpan_dengan_snapshot(client, dunia):
    """Covers: FR-20, UC-13, NFR-12."""
    r = _jalankan(client, dunia)
    assert r.status_code == 200 and "Rekomendasi selesai dijalankan untuk 3 siswa" in r.content.decode()
    run = RecommendationRun.objects.get()
    assert run.run_by == dunia["gu"] and run.run_at and run.academic_year == dunia["year"]
    assert run.competition == dunia["komp"] and run.candidate_count == 3
    assert [x["req_type"] for x in run.snapshot_requirements] == [
        "GRADE_LEVEL",
        "MIN_SUBJECT_SCORE",
        "MIN_COMPETENCY",
    ]
    assert {k["code"]: k["weight"] for k in run.snapshot_criteria} == {
        "C1": "35",
        "C2": "30",
        "C3": "20",
        "C4": "15",
    }
    assert run.snapshot_params["quota"] == 2 and run.snapshot_params["completeness_threshold"] == "70"
    log = AuditLog.objects.get(event_type=EventType.RECOMMENDATION_RUN)
    assert log.user == dunia["gu"] and log.entity_id == run.pk and log.after["scored"] == 2


def test_tc_064_guru_bukan_pembina_403_dan_audit(client, dunia):
    """Covers: FR-20, UC-13, BR-16."""
    r = _jalankan(client, dunia, dunia["gu2"])
    assert r.status_code == 403
    assert not RecommendationRun.objects.exists()
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["gu2"]).exists()


def test_run_oleh_admin_dan_siswa_403(client, dunia):
    """Covers: FR-20, UC-13, BR-16 (admin tidak menjalankan; hanya baca)."""
    for akun in (dunia["admin"], dunia["sa"]):
        assert _jalankan(client, dunia, akun).status_code == 403
    assert not RecommendationRun.objects.exists()


def test_tc_065_tanpa_kriteria_atau_total_bobot_salah_run_dibatalkan(client, dunia):
    """Covers: FR-20, UC-13, BR-18."""
    CompetitionCriterion.objects.filter(competition=dunia["komp"], code="C4").update(weight=10)  # total 95
    r = _jalankan(client, dunia)
    assert "Total bobot harus 100" in r.content.decode()
    assert not RecommendationRun.objects.exists()
    CompetitionCriterion.objects.filter(competition=dunia["komp"]).delete()
    r2 = _jalankan(client, dunia)
    assert "belum memiliki kriteria" in r2.content.decode()
    assert (
        not RecommendationRun.objects.exists()
        and not AuditLog.objects.filter(event_type=EventType.RECOMMENDATION_RUN).exists()
    )


def test_tc_066_ubah_bobot_setelah_run_tidak_mengubah_run_lama(client, dunia):
    """Covers: FR-20, FR-18, FR-19, UC-13, NFR-12 (juga TC-059: run lama tidak terpengaruh)."""
    _jalankan(client, dunia)
    run = RecommendationRun.objects.get()
    skor_lama = {k: v.score for k, v in _hasil(dunia, run).items()}
    # Admin mengubah bobot dan syarat lewat halaman
    client.force_login(dunia["admin"])
    client.post(
        reverse("competitions:criteria-edit", args=[dunia["komp"].pk]),
        {
            "use_C1": "on", "weight_C1": "50", "subjects_C1": [str(dunia["mat"].pk)],
            "use_C4": "on", "weight_C4": "50",
        },
    )  # fmt: skip
    client.post(reverse("competitions:requirement-edit", args=[dunia["komp"].pk]), {})
    run.refresh_from_db()
    assert {k["code"]: k["weight"] for k in run.snapshot_criteria} == {
        "C1": "35",
        "C2": "30",
        "C3": "20",
        "C4": "15",
    }
    assert len(run.snapshot_requirements) == 3
    assert {k: v.score for k, v in _hasil(dunia, run).items()} == skor_lama
    # run baru memakai konfigurasi baru; run lama tetap
    _jalankan(client, dunia)
    assert RecommendationRun.objects.count() == 2
    baru = RecommendationRun.objects.latest("id")
    assert [k["code"] for k in baru.snapshot_criteria] == ["C1", "C4"] and baru.snapshot_requirements == []


# ---------------- FR-21 ----------------
def test_tc_067_068_status_memenuhi_dan_tidak_memenuhi_dengan_syarat_gagal(client, dunia):
    """Covers: FR-21, UC-13."""
    _jalankan(client, dunia)
    h = _hasil(dunia)
    assert h["siswa_a"].status == "MEMENUHI" and h["siswa_b"].status == "MEMENUHI"
    c = h["siswa_c"]
    assert c.status == "TIDAK_MEMENUHI" and c.score is None and c.rank is None and not c.in_quota
    assert [f["req_type"] for f in c.failed_requirements] == ["MIN_SUBJECT_SCORE", "MIN_COMPETENCY"]
    assert not c.details.exists()  # tidak dihitung SAW


def test_tc_069_data_syarat_kosong_perlu_dilengkapi(client, dunia):
    """Covers: FR-21, UC-13."""
    StudentCompetency.objects.filter(student=dunia["b"]).delete()  # B belum dinilai kompetensinya
    _jalankan(client, dunia)
    b = _hasil(dunia)["siswa_b"]
    assert b.status == "PERLU_DILENGKAPI" and b.score is None and b.failed_requirements == []
    assert b.missing_data[0]["req_type"] == "MIN_COMPETENCY"


def test_tc_070_nilai_tepat_batas_terpenuhi(client, dunia):
    """Covers: FR-21, UC-13."""
    Grade.objects.filter(student=dunia["c"]).update(score=D(80))
    StudentCompetency.objects.filter(student=dunia["c"], competency=_komp("matematika_logika")).update(
        rubric=3
    )
    _jalankan(client, dunia)
    assert _hasil(dunia)["siswa_c"].status == "MEMENUHI"


# ---------------- FR-22 ----------------
def test_tc_071_siswa_a_kelengkapan_100_skor_817(client, dunia):
    """Covers: FR-22, UC-13."""
    _jalankan(client, dunia)
    a = _hasil(dunia)["siswa_a"]
    assert a.completeness == D(100) and a.score == D("81.7") and a.rank == 1 and a.in_quota
    k = {d.criterion_code: d for d in a.details.all()}
    assert (k["C1"].raw_value, k["C2"].raw_value, k["C3"].raw_value, k["C4"].raw_value) == (
        D(87), D("3.5"), D(4), D(3),
    )  # fmt: skip
    assert (k["C1"].contribution, k["C2"].contribution) == (D("30.45"), D("26.25"))


def test_tc_072_siswa_b_c3_kosong_c4_nol_skor_649(client, dunia):
    """Covers: FR-22, UC-13 (NFR-12: skor direkonstruksi dari detail)."""
    _jalankan(client, dunia)
    b = _hasil(dunia)["siswa_b"]
    assert b.completeness == D(80) and b.score == D("64.9") and b.rank == 2 and b.in_quota
    k = {d.criterion_code: d for d in b.details.all()}
    assert k["C3"].is_missing and k["C3"].raw_value is None
    assert not k["C4"].is_missing and k["C4"].raw_value == 0 and k["C4"].contribution == 0
    hadir = [d for d in b.details.all() if not d.is_missing]
    skor = sum(d.weight * d.normalized for d in hadir) / sum(d.weight for d in hadir) * 100
    assert skor.quantize(D("0.1")) == b.score


def test_tc_073_kelengkapan_di_bawah_70_data_tidak_cukup_tanpa_peringkat(client, dunia):
    """Covers: FR-22, UC-13."""
    CompetitionRequirement.objects.filter(competition=dunia["komp"]).delete()
    CompetitionCriterion.objects.filter(competition=dunia["komp"]).delete()
    ml, pm = _komp("matematika_logika").pk, _komp("pemecahan_masalah").pk
    for kode, bobot, mapel, komp in (
        ("C1", 20, [dunia["mat"].pk], []),
        ("C2", 20, [], [ml, pm]),
        ("C3", 35, [], []),
        ("C4", 25, [], []),
    ):
        CompetitionCriterion.objects.create(
            competition=dunia["komp"],
            code=kode,
            weight=bobot,
            related_subject_ids=mapel,
            related_competency_ids=komp,
        )
    _jalankan(client, dunia)
    b = _hasil(dunia)["siswa_b"]  # C3 (35) kosong -> kelengkapan 65%
    assert b.status == "DATA_TIDAK_CUKUP" and b.completeness == D(65) and b.score is None and b.rank is None
    assert [m["criterion"] for m in b.missing_data] == ["C3"]


def test_tc_074_urutan_peringkat_dan_kuota(client, dunia):
    """Covers: FR-22, UC-13 (tiebreak diuji lengkap di tes engine dan oracle)."""
    _jalankan(client, dunia)
    h = _hasil(dunia)
    assert (h["siswa_a"].rank, h["siswa_b"].rank, h["siswa_c"].rank) == (1, 2, None)
    assert [h[u].in_quota for u in ("siswa_a", "siswa_b", "siswa_c")] == [True, True, False]


def test_prestasi_menunggu_tidak_dihitung_dan_ditandai_tc052(client, dunia):
    """Covers: FR-16, FR-22, UC-13 (BR-14)."""
    profil.ajukan_prestasi(
        dunia["b"],
        {"name": "Menunggu", "category": str(kategori().pk), "level": "4", "year": "2026",
         "evidence_url": "https://contoh.example/m"},
    )  # fmt: skip
    _jalankan(client, dunia)
    c4 = _hasil(dunia)["siswa_b"].details.get(criterion_code="C4")
    assert c4.raw_value == 0 and "1 prestasi menunggu verifikasi" in c4.note


def test_siswa_tanpa_kelas_aktif_tidak_ikut_populasi(client, dunia):
    """Covers: FR-20, UC-13 (TM-08: populasi = anggota kelas periode aktif)."""
    make_student("lepas", "Tanpa Kelas")
    _jalankan(client, dunia)
    assert RecommendationRun.objects.get().candidate_count == 3


# ---------------- FR-23 ----------------
def _detail(client, dunia, username, akun=None):
    rec = _hasil(dunia)[username]
    client.force_login(akun or dunia["gu"])
    return client.get(reverse("recommendations:candidate-detail", args=[rec.pk]))


def test_tc_075_detail_kontribusi_faktor_pendukung_dan_status_syarat(client, dunia):
    """Covers: FR-23, UC-13."""
    _jalankan(client, dunia)
    isi = _detail(client, dunia, "siswa_a").content.decode()
    assert "81,7" in isi or "81.7" in isi
    for teks in (
        "30,45",
        "26,25",
        "Faktor pendukung",
        "Nilai mapel terkait",
        "Kompetensi terkait",
        "Terpenuhi",
    ):
        assert teks in isi or teks.replace(",", ".") in isi
    rec = _hasil(dunia)["siswa_a"]
    assert [f["criterion"] for f in rec.supporting_factors] == ["C1", "C2"]


def test_tc_076_saran_untuk_kriteria_di_bawah_ambang(client, dunia):
    """Covers: FR-23, UC-13."""
    Grade.objects.filter(student=dunia["a"]).update(
        score=D(81)
    )  # C1 = 0,81 (aman); minat dan prestasi rendah
    _minat(dunia["a"], 2)
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    assert [s["text"] for s in rec.suggestions] == ["Tingkatkan Minat bidang (saat ini 2, minimal 3)"]
    assert (
        "Tingkatkan Minat bidang (saat ini 2, minimal 3)"
        in _detail(client, dunia, "siswa_a").content.decode()
    )


def test_tc_077_r_tepat_06_tanpa_saran_dan_data_kosong_ditandai(client, dunia):
    """Covers: FR-23, UC-13."""
    _minat(dunia["a"], 3)  # r = 0,6 tepat di ambang -> tanpa saran; prestasi level 3 = 0,6 juga
    _jalankan(client, dunia)
    assert _hasil(dunia)["siswa_a"].suggestions == []
    isi = _detail(client, dunia, "siswa_b").content.decode()
    assert "data belum ada" in isi and "Isi kuesioner minat untuk melengkapinya." in isi


# ---------------- FR-24 ----------------
def test_tc_078_filter_kelas_dan_rentang_skor(client, dunia):
    """Covers: FR-24, UC-14."""
    _jalankan(client, dunia)
    k = dunia["komp"].pk
    url = reverse("recommendations:candidate-list")
    isi = client.get(f"{url}?kompetisi={k}&kelas=XI-A").content.decode()
    assert "Budi" in isi and "Ayu" not in isi and "Cahya" not in isi
    isi2 = client.get(f"{url}?kompetisi={k}&skor_min=70&skor_maks=90").content.decode()
    assert "Ayu" in isi2 and "Budi" not in isi2 and "Cahya" not in isi2
    isi3 = client.get(f"{url}?kompetisi={k}&status=TIDAK_MEMENUHI").content.decode()
    assert "Cahya" in isi3 and "Ayu" not in isi3
    isi4 = client.get(f"{url}?kompetisi={k}&validasi=belum").content.decode()
    assert "Ayu" in isi4 and "Budi" in isi4
    assert "Filter aktif:" in isi4 and "Validasi: Belum divalidasi" in isi4
    assert "Filter aktif:" not in client.get(f"{url}?kompetisi={k}").content.decode()


def test_tc_079_grafik_kontribusi_dari_detail_tersimpan(client, dunia):
    """Covers: FR-24, UC-14."""
    _jalankan(client, dunia)
    isi = _detail(client, dunia, "siswa_a").content.decode()
    assert 'id="grafik-data"' in isi and '"kontribusi": [30.45, 26.25, 16.0, 9.0]' in isi


def test_tc_080_admin_baca_saja(client, dunia):
    """Covers: FR-24, UC-14."""
    _jalankan(client, dunia)
    client.force_login(dunia["admin"])
    r = client.get(reverse("recommendations:candidate-list") + f"?kompetisi={dunia['komp'].pk}")
    isi = r.content.decode()
    assert r.status_code == 200 and "baca saja" in isi and "Ayu" in isi
    assert "Jalankan rekomendasi" not in isi


def test_tc_081_guru_bukan_pembina_dan_siswa_403(client, dunia):
    """Covers: FR-24, UC-14."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    urls = [
        reverse("recommendations:candidate-list") + f"?kompetisi={dunia['komp'].pk}",
        reverse("recommendations:candidate-detail", args=[rec.pk]),
        reverse("recommendations:run-history") + f"?kompetisi={dunia['komp'].pk}",
    ]
    for akun in (dunia["gu2"], dunia["sa"]):
        client.force_login(akun)
        for u in urls:
            assert client.get(u).status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["gu2"]).count() == 3


def test_daftar_kosong_sebelum_run_dan_guru_tanpa_kompetisi(client, dunia):
    """Covers: FR-24, UC-14 (NFR-05: empty state)."""
    client.force_login(dunia["gu"])
    isi = client.get(reverse("recommendations:candidate-list")).content.decode()
    assert "Belum ada hasil rekomendasi" in isi
    client.force_login(dunia["gu2"])
    isi2 = client.get(reverse("recommendations:candidate-list")).content.decode()
    assert "belum menjadi pembina" in isi2
    assert "belum menjadi pembina kompetisi" in client.get(
        reverse("recommendations:run-create")
    ).content.decode().replace("Anda belum menjadi pembina kompetisi", "belum menjadi pembina kompetisi")


# ---------------- FR-26 ----------------
def test_tc_086_run_kedua_tampil_dan_run_pertama_tidak_berubah(client, dunia):
    """Covers: FR-26, UC-15."""
    _jalankan(client, dunia)
    pertama = RecommendationRun.objects.get()
    skor = {u: r.score for u, r in _hasil(dunia, pertama).items()}
    Grade.objects.filter(student=dunia["b"]).update(score=D(95))
    _jalankan(client, dunia)
    assert RecommendationRun.objects.count() == 2
    isi = client.get(
        reverse("recommendations:run-history") + f"?kompetisi={dunia['komp'].pk}"
    ).content.decode()
    assert f"#{pertama.pk}" in isi and f"#{RecommendationRun.objects.latest('id').pk}" in isi
    assert {u: r.score for u, r in _hasil(dunia, pertama).items()} == skor


def test_tc_087_riwayat_tambah_saja_tidak_bisa_diubah_atau_dihapus(client, dunia):
    """Covers: FR-26, UC-15, NFR-08."""
    _jalankan(client, dunia)
    run = RecommendationRun.objects.get()
    rec = run.results.first()
    det = rec.details.first()
    for obj in (run, rec, det):
        with pytest.raises(AppendOnlyError):
            obj.save()
        with pytest.raises(AppendOnlyError):
            obj.delete()
    with pytest.raises(AppendOnlyError):
        RecommendationRun.objects.all().delete()
    with pytest.raises(AppendOnlyError):
        Recommendation.objects.update(score=0)
    with pytest.raises(AppendOnlyError):
        RecommendationDetail.objects.all().delete()
    assert RecommendationRun.objects.count() == 1


# ---------------- NFR-04 ----------------
def test_nfr04_run_100_siswa_di_bawah_3_detik(client, dunia):
    """Covers: FR-20, NFR-04 (target awal: 100 siswa x 4 kriteria < 3 detik)."""
    for i in range(100):
        _, s = make_student(f"massal{i:03d}", f"Massal {i:03d}")
        add_member(dunia["xa"], s)
        _isi_nilai(dunia["ta_a"], s, dunia["gu"], 70 + i % 25)
        _rubrik(s, dunia["year"], dunia["gu"], 1 + i % 4, 1 + (i + 1) % 4)
        if i % 3:
            _minat(s, 1 + i % 5)
    client.force_login(dunia["gu"])
    mulai = time.perf_counter()
    r = client.post(reverse("recommendations:run-create"), {"kompetisi": dunia["komp"].pk})
    selesai = time.perf_counter() - mulai
    assert r.status_code == 302
    assert RecommendationRun.objects.get().candidate_count == 103
    assert selesai < 3, f"run 103 siswa memakan {selesai:.2f} detik"
