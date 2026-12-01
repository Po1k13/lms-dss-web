"""Tampilan sisi LMS: kartu mapel, lomba dibuka, agenda, perjalanan hasil, dan lomba binaan."""

from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from competitions.models import Competition, CompetitionStatus
from dashboard import services as dasbor
from grading import services as penilaian
from grading.models import Grade
from profiles import services as profil
from recommendations import services as rekomendasi
from tests.factories import make_student
from tests.test_rekomendasi import _hasil, _jalankan, dunia  # noqa: F401  (fixture dunia)
from tests.test_validasi import _validasi

pytestmark = pytest.mark.django_db


def _html(client, akun, rute):
    client.force_login(akun)
    r = client.get(reverse(rute))
    assert r.status_code == 200
    return r.content.decode()


def test_kartu_mapel_nilai_kosong_bukan_nol(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17, BR-09."""
    a = dunia["a"]
    (k,) = penilaian.kartu_mapel(a)
    assert k["lengkap"] and k["akhir"] == D("87")
    Grade.objects.filter(student=a).order_by("-id").first().delete()
    (k,) = penilaian.kartu_mapel(a)
    assert not k["lengkap"] and k["akhir"] is None
    assert [x["nilai"] for x in k["komponen"]].count("–") == 1
    html = _html(client, dunia["sa"], "dashboard:student-view")
    assert "Belum lengkap" in html and "87,0" not in html


def test_siswa_tanpa_kelas_dan_data_tetap_terbuka(client):
    """Covers: FR-32, FR-27, UC-17 (NFR-05)."""
    akun, _ = make_student("baru", "Siswa Baru")
    html = _html(client, akun, "dashboard:student-view")
    for teks in ("Belum ada mapel", "Hasil belum tersedia", "Belum ada lomba yang dibuka", "Belum ada kabar"):
        assert teks in html
    html = _html(client, akun, "recommendations:result-view")
    assert "Hasil belum tersedia" in html and "Belum terdaftar di kelas periode aktif" in html


def test_lomba_dibuka_hanya_data_sendiri_tanpa_putusan(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17, BR-12, BR-26."""
    Competition.objects.update(status=CompetitionStatus.DIRENCANAKAN)
    html = _html(client, dunia["sa"], "dashboard:student-view")
    assert "Belum ada lomba yang dibuka" in html
    Competition.objects.update(status=CompetitionStatus.DIBUKA)
    _jalankan(client, dunia)
    for akun in (dunia["sa"], dunia["sb"]):
        html = _html(client, akun, "dashboard:student-view")
        assert "punyamu:" in html
        # sebelum divalidasi tidak ada putusan lolos, skor, atau peringkat
        for teks in ("Terpenuhi", "terpenuhi", "Dipilih", "Belum dipilih", "81,7", "64,9", "Peringkat"):
            assert teks not in html


def test_pendaftaran_lewat_ditandai_dan_keluar_dari_agenda(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17."""
    hari = timezone.localdate()
    Competition.objects.update(
        status=CompetitionStatus.DIBUKA,
        registration_start=None,
        registration_end=hari + timedelta(days=3),
        event_start=None,
        event_end=None,
    )
    assert "ditutup" in str(dasbor.ringkasan_siswa_dashboard(dunia["a"])["agenda"])
    Competition.objects.update(registration_end=hari - timedelta(days=1))
    d = dasbor.ringkasan_siswa_dashboard(dunia["a"])
    assert all(not a["nanti"] for a in d["agenda"]) and all(b["lewat"] for b in d["lomba"])
    assert "Pendaftaran sudah ditutup." in _html(client, dunia["sa"], "dashboard:student-view")


def test_hasil_dipilih_dan_belum_dipilih(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, BR-26."""
    _jalankan(client, dunia)
    rec = _hasil(dunia)
    _validasi(client, rec["siswa_a"], "SETUJUI", akun=dunia["gu"])
    _validasi(client, rec["siswa_b"], "TOLAK", "kuota terbatas", akun=dunia["gu"])
    a = _html(client, dunia["sa"], "recommendations:result-view")
    assert "Siap lomba" in a and ">Dipilih<" in a and "Terpenuhi" in a
    b = _html(client, dunia["sb"], "recommendations:result-view")
    assert "Siap lomba" not in b and "Belum dipilih" in b and ">Dipilih<" not in b
    assert "kuota terbatas" not in b
    db = _html(client, dunia["sb"], "dashboard:student-view")
    assert "sudah keluar" in db and "Kamu terpilih" not in db
    assert "Kamu terpilih" in _html(client, dunia["sa"], "dashboard:student-view")


def test_tinjau_ulang_tidak_membuka_hasil(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16, BR-26."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_a"], "TINJAU_ULANG", "cek lagi", akun=dunia["gu"])
    assert "Hasil belum tersedia" in _html(client, dunia["sa"], "recommendations:result-view")
    assert "Hasil belum tersedia" in _html(client, dunia["sa"], "dashboard:student-view")


def test_peluang_naik_sesuai_ambang_saran(password):
    """Covers: FR-23, FR-27."""
    call_command("seed_demo", "--seed", "42")
    guru = User.objects.get(username="guru_demo")
    k = Competition.objects.filter(coach__user=guru).first()
    run = rekomendasi.jalankan_rekomendasi(guru, k.pk)
    for rec in run.results.filter(rank__isnull=False):
        naik = rekomendasi.peluang_naik(rec, rec.details.all())
        assert {n["kode"].upper() for n in naik} == {s["criterion"] for s in rec.suggestions}
        for n in naik:
            kini, nanti, maks = (float(n[x].replace(",", ".")) for x in ("kini", "nanti", "maks"))
            assert kini < nanti < maks
            assert float(n["lebar_kini"]) + float(n["lebar_tambah"]) == pytest.approx(60, abs=0.05)


def test_lomba_binaan_hanya_milik_pembina(client, dunia):  # noqa: F811
    """Covers: FR-31, UC-17, BR-16."""
    html = _html(client, dunia["gu"], "dashboard:teacher-view")
    assert "Rekomendasi belum dijalankan" in html
    _jalankan(client, dunia)
    html = _html(client, dunia["gu"], "dashboard:teacher-view")
    assert "Lomba yang dibina" in html and "81,7" in html and "Rekomendasi belum dijalankan" not in html
    lain = _html(client, dunia["gu2"], "dashboard:teacher-view")
    assert "81,7" not in lain and "Lomba yang dibina" not in lain


def test_kesiapan_data_menghitung_prestasi_menunggu(client, dunia):  # noqa: F811
    """Covers: FR-27, UC-16."""
    profil.ajukan_prestasi(
        dunia["b"],
        {
            "name": "Lomba Y",
            "category": "1",
            "level": "2",
            "year": "2026",
            "evidence_url": "https://x.example/y",
        },
    )
    html = _html(client, dunia["sb"], "recommendations:result-view")
    assert "1 menunggu dicek guru" in html and "Isi minat" in html
