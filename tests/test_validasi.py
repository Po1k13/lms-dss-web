"""Tes paket 5.3: FR-25..FR-27 (TC-082..TC-091, TC-088). ID TC mengikuti SRS Bab 5.

Memakai dunia contoh SRS 8.10 dari `tests/test_rekomendasi.py` (siswa A: 81,7; B: 64,9; C: gagal syarat).
"""

import pytest
from django.urls import reverse

from audit.models import AppendOnlyError, AuditLog, EventType
from recommendations import services
from recommendations.models import RecommendationReview
from tests.test_rekomendasi import _hasil, _jalankan, _minat, dunia  # noqa: F401  (fixture dunia)

pytestmark = pytest.mark.django_db


def _validasi(client, rec, keputusan, alasan="", akun=None):
    if akun is not None:
        client.force_login(akun)
    return client.post(
        reverse("recommendations:review-create", args=[rec.pk]),
        {"keputusan": keputusan, "alasan": alasan},
        follow=True,
    )


# ---------------- FR-25 validasi ----------------
def test_tc_082_run_baru_semua_belum_divalidasi_tanpa_keputusan_otomatis(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15, BR-24."""
    _jalankan(client, dunia)
    assert not RecommendationReview.objects.exists()
    url = reverse("recommendations:candidate-list") + f"?kompetisi={dunia['komp'].pk}"
    isi = client.get(url).content.decode()
    assert isi.count('badge-neutral">Belum divalidasi') == 2  # dua kandidat berperingkat


def test_tc_083_pembina_setujui_tersimpan_dengan_pelaku_dan_waktu(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15, FR-34."""
    _jalankan(client, dunia)
    r = _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")
    assert "Keputusan tersimpan: Disetujui." in r.content.decode()
    k = RecommendationReview.objects.get()
    assert k.decision == "SETUJUI" and k.reviewed_by == dunia["gu"] and k.reviewed_at and k.reason == ""
    log = AuditLog.objects.get(event_type=EventType.REVIEW_DECISION)
    assert log.user == dunia["gu"] and log.before is None and log.after["decision"] == "SETUJUI"


@pytest.mark.parametrize("keputusan", ["TOLAK", "TINJAU_ULANG"])
def test_tc_084_tolak_atau_tinjau_ulang_tanpa_alasan_ditolak(client, dunia, keputusan):  # noqa: F811
    """Covers: FR-25, UC-15, BR-24."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    for alasan in ("", "   "):
        r = _validasi(client, rec, keputusan, alasan)
        assert "Alasan wajib diisi untuk menolak atau meminta tinjau ulang." in r.content.decode()
    assert not RecommendationReview.objects.exists()
    _validasi(client, rec, keputusan, "Perlu bukti tambahan")
    assert RecommendationReview.objects.get().reason == "Perlu bukti tambahan"


def test_tc_085_admin_dan_guru_bukan_pembina_403_dan_audit(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15, BR-24."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    for akun in (dunia["admin"], dunia["gu2"], dunia["sa"]):
        assert _validasi(client, rec, "SETUJUI", akun=akun).status_code == 403
    assert not RecommendationReview.objects.exists()
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).count() == 3


def test_validasi_hanya_kandidat_berperingkat_dan_keputusan_dikenal(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15."""
    _jalankan(client, dunia)
    c = _hasil(dunia)["siswa_c"]  # TIDAK_MEMENUHI: tanpa peringkat
    assert "Hanya kandidat berperingkat" in _validasi(client, c, "SETUJUI").content.decode()
    a = _hasil(dunia)["siswa_a"]
    assert "Keputusan tidak dikenal." in _validasi(client, a, "HAPUS").content.decode()
    assert not RecommendationReview.objects.exists()


def test_validasi_get_dialihkan_ke_detail(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    r = client.get(reverse("recommendations:review-create", args=[rec.pk]))
    assert r.status_code == 302 and r["Location"] == reverse(
        "recommendations:candidate-detail", args=[rec.pk]
    )


def test_form_validasi_tampil_untuk_pembina_dan_tidak_untuk_admin(client, dunia):  # noqa: F811
    """Covers: FR-25, UC-15."""
    _jalankan(client, dunia)
    url = reverse("recommendations:candidate-detail", args=[_hasil(dunia)["siswa_a"].pk])
    assert "Simpan keputusan" in client.get(url).content.decode()
    client.force_login(dunia["admin"])
    isi = client.get(url).content.decode()
    assert "Simpan keputusan" not in isi and "baca saja" in isi


# ---------------- FR-26 riwayat keputusan ----------------
def test_tc_088_ubah_keputusan_menambah_entri_baru_entri_lama_tetap(client, dunia):  # noqa: F811
    """Covers: FR-26, UC-15, BR-25."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)["siswa_a"]
    _validasi(client, rec, "SETUJUI")
    r = _validasi(client, rec, "TINJAU_ULANG", "Data minat perlu diperbarui")
    assert RecommendationReview.objects.filter(recommendation=rec).count() == 2
    pertama = RecommendationReview.objects.filter(recommendation=rec).order_by("id").first()
    assert pertama.decision == "SETUJUI" and pertama.reason == ""
    assert services.keputusan_berlaku(rec).decision == "TINJAU_ULANG"
    isi = r.content.decode()
    assert "Disetujui" in isi and "Tinjau ulang" in isi and "Data minat perlu diperbarui" in isi
    log = AuditLog.objects.filter(event_type=EventType.REVIEW_DECISION).order_by("id").last()
    assert log.before["decision"] == "SETUJUI" and log.after["decision"] == "TINJAU_ULANG"
    with pytest.raises(AppendOnlyError):
        pertama.save()
    with pytest.raises(AppendOnlyError):
        RecommendationReview.objects.all().delete()


# ---------------- FR-27 hasil siswa ----------------
def _hasil_siswa(client, akun):
    client.force_login(akun)
    return client.get(reverse("recommendations:result-view"))


def test_tc_089_hasil_dipilih_tanpa_peringkat_dan_data_siswa_lain(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, BR-26."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")
    isi = _hasil_siswa(client, dunia["sa"]).content.decode()
    assert "Dipilih" in isi and "81,7" in isi and "Olimpiade Matematika Tingkat Kota" in isi
    assert "menyumbang paling besar (30,45 poin)" in isi and "Semua syarat wajib terpenuhi." in isi
    assert 'label">Peringkat' not in isi and "Dalam kuota" not in isi  # peringkat/kuota disembunyikan
    assert "Budi" not in isi and "Cahya" not in isi and "64,9" not in isi


def test_hasil_ditolak_menjadi_belum_dipilih_dengan_saran(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, TM-10."""
    _minat(dunia["b"], 2)
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_b"], "TOLAK", "Kuota terbatas")
    isi = _hasil_siswa(client, dunia["sb"]).content.decode()
    assert "Belum dipilih" in isi and 'badge-ok fs-5">Dipilih' not in isi
    assert "Tingkatkan Prestasi terverifikasi (saat ini 0, minimal 3)" in isi
    assert "Kuota terbatas" not in isi  # alasan internal guru tidak dibuka ke siswa


def test_tc_090_belum_ada_keputusan_atau_tinjau_ulang_hasil_tidak_tampil(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, TM-10."""
    assert "Hasil belum tersedia" in _hasil_siswa(client, dunia["sa"]).content.decode()
    _jalankan(client, dunia)
    isi1 = _hasil_siswa(client, dunia["sa"]).content.decode()
    assert "Hasil belum tersedia" in isi1 and "81,7" not in isi1
    _validasi(client, _hasil(dunia)["siswa_a"], "TINJAU_ULANG", "Tunggu data")
    isi2 = _hasil_siswa(client, dunia["sa"]).content.decode()
    assert "Hasil belum tersedia" in isi2 and "81,7" not in isi2


def test_tc_091_siswa_akses_hasil_siswa_lain_403_dan_audit(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, BR-12, NFR-03 (IDOR)."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_b"], "SETUJUI")
    client.force_login(dunia["sa"])
    r = client.get(reverse("recommendations:result-view", args=[dunia["b"].pk]))
    assert r.status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["sa"]).exists()
    assert client.get(reverse("recommendations:result-view", args=[dunia["a"].pk])).status_code == 200
    for akun in (dunia["gu"], dunia["admin"]):
        client.force_login(akun)
        assert client.get(reverse("recommendations:result-view")).status_code == 403


def test_hasil_memakai_run_terbaru_yang_sudah_divalidasi(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")
    _jalankan(client, dunia)  # run kedua belum divalidasi: hasil lama tetap tampil
    assert "Dipilih" in _hasil_siswa(client, dunia["sa"]).content.decode()
    assert len(services.hasil_untuk_siswa(dunia["a"])) == 1


# ---------------- FR-34 / TC-110 lengkap ----------------
def test_tc_110_semua_jenis_kejadian_tercatat_dan_tampil_di_audit_log(client, dunia):  # noqa: F811
    """Covers: FR-34, UC-19 (login gagal, akses ditolak, nilai, bobot, run, validasi)."""
    from decimal import Decimal

    from grading import services as penilaian
    from grading.models import AssessmentComponent

    client.post(reverse("accounts:session-login"), {"username": "siswa_a", "password": "salah"})
    client.force_login(dunia["sa"])
    client.get(reverse("recommendations:run-create"))  # siswa membuka halaman guru -> akses ditolak
    komponen = AssessmentComponent.objects.filter(teaching_assignment=dunia["ta_a"]).first()
    penilaian.simpan_nilai(dunia["gu"], komponen, dunia["a"], Decimal(90))  # nilai diubah
    client.force_login(dunia["admin"])
    client.post(
        reverse("competitions:criteria-edit", args=[dunia["komp"].pk]),
        {
            "use_C1": "on",
            "weight_C1": "50",
            "subjects_C1": [str(dunia["mat"].pk)],
            "use_C4": "on",
            "weight_C4": "50",
        },
    )  # bobot diubah
    _jalankan(client, dunia)  # run dijalankan
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")  # kandidat divalidasi
    client.force_login(dunia["admin"])
    isi = client.get(reverse("audit:log-list")).content.decode()
    for jenis in (
        EventType.LOGIN_FAILED,
        EventType.ACCESS_DENIED,
        EventType.GRADE_CHANGE,
        EventType.CRITERIA_CHANGE,
        EventType.RECOMMENDATION_RUN,
        EventType.REVIEW_DECISION,
    ):
        assert AuditLog.objects.filter(event_type=jenis).exists(), jenis
        assert f"<code>{jenis.value}</code>" in isi, jenis.value
