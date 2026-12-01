"""Tes paket 5.4: FR-30..FR-32 (TC-097..TC-106) dan TC-001. ID TC mengikuti SRS Bab 5.

Memakai dunia contoh dari `tests/test_rekomendasi.py` (siswa A: 81,7; B: 64,9; C: gagal syarat).
"""

import json
import re
from decimal import Decimal as D

import pytest
from django.urls import reverse

from academics.models import TeachingAssignment
from accounts.models import Student, Teacher
from audit.models import AuditLog, EventType
from competitions.models import Competition
from grading.models import Grade
from profiles import services as profil
from recommendations.models import Recommendation
from tests.factories import (
    add_member,
    make_admin,
    make_assignment,
    make_class,
    make_competition,
    make_components,
    make_student,
    make_teacher,
)
from tests.test_rekomendasi import _hasil, _isi_nilai, _jalankan, _minat, dunia  # noqa: F401  (fixture dunia)
from tests.test_validasi import _validasi

pytestmark = pytest.mark.django_db


def _stat(html, kunci):
    m = re.search(rf'id="stat-{kunci}">(\d+)<', html)
    assert m, f"kartu {kunci} tidak ditemukan"
    return int(m.group(1))


def _grafik(html):
    m = re.search(r'<script id="grafik-data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "data grafik tidak ditemukan"
    return json.loads(m.group(1))


def _buka(client, akun, nama):
    client.force_login(akun)
    return client.get(reverse(nama))


# ---------------- FR-30 Admin ----------------
def test_tc_097_kartu_admin_sama_dengan_basis_data(client, dunia):  # noqa: F811
    """Covers: FR-30, UC-17."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")
    html = _buka(client, dunia["admin"], "dashboard:admin-view").content.decode()
    assert _stat(html, "siswa") == Student.objects.count() == 3
    assert _stat(html, "guru") == Teacher.objects.count() == 2
    assert _stat(html, "kelas") == 2
    assert _stat(html, "kompetisi") == Competition.objects.filter(status="DIBUKA").count() == 1
    assert _stat(html, "disetujui") == 1
    assert "Dashboard Admin" in html and "Lihat peringkat" in html


def test_tc_098_grafik_minat_dan_kandidat_dari_data_sistem(client, dunia):  # noqa: F811
    """Covers: FR-30, UC-17."""
    _jalankan(client, dunia)
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI")
    _validasi(client, _hasil(dunia)["siswa_b"], "TOLAK", "Kuota terbatas")
    g = _grafik(_buka(client, dunia["admin"], "dashboard:admin-view").content.decode())
    minat = dict(zip(g["minat"]["labels"], g["minat"]["data"], strict=True))
    assert len(minat) == 9 and minat["Akademik & olimpiade"] == 2  # siswa A dan C; siswa B belum mengisi
    assert g["minat"]["labels"][0] == "Akademik & olimpiade"  # urut menurun
    assert g["validasi"]["labels"] == ["Olimpiade Matematika Tingkat Kota"]
    seri = {s["label"]: s["data"] for s in g["validasi"]["seri"]}
    assert seri == {"Disetujui": [1], "Ditolak": [1], "Tinjau ulang": [0], "Belum divalidasi": [0]}


def test_tc_099_guru_dan_siswa_403_di_dashboard_admin(client, dunia):  # noqa: F811
    """Covers: FR-30, UC-17, FR-02."""
    for akun in (dunia["gu"], dunia["sa"]):
        assert _buka(client, akun, "dashboard:admin-view").status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).count() == 2


def test_tc_100_belum_ada_run_atau_kuesioner_empty_state(client):
    """Covers: FR-30, UC-17 (NFR-05)."""
    admin = make_admin()
    _, guru = make_teacher("g1")
    make_competition(guru)
    html = _buka(client, admin, "dashboard:admin-view").content.decode()
    assert "Belum ada kuesioner minat" in html and "Belum ada hasil rekomendasi" in html
    assert 'id="minat"' not in html and 'id="validasi"' not in html
    assert _stat(html, "disetujui") == 0 and _stat(html, "siswa") == 0
    assert "belum ada run" in html


def test_admin_perlu_tindakan_bobot_belum_lengkap_dan_akses_ditolak(client, dunia):  # noqa: F811
    """Covers: FR-30, UC-17."""
    make_competition(dunia["guru"], "Tanpa Bobot")
    client.force_login(dunia["sa"])
    client.get(reverse("dashboard:admin-view"))  # akses ditolak tercatat
    html = _buka(client, dunia["admin"], "dashboard:admin-view").content.decode()
    assert "Lengkapi bobot Tanpa Bobot" in html and "1 akses ditolak dalam 24 jam terakhir" in html
    assert "Lengkapi bobot Olimpiade Matematika" not in html  # bobotnya sudah 100


# ---------------- FR-31 Guru ----------------
@pytest.fixture
def guru_dua_kelas(dunia):  # noqa: F811
    """guru1 mengampu X-A (siswa A=87, C=72) dan X-B (siswa D belum lengkap, E=80)."""
    xb = make_class(dunia["year"], "X-B", "X")
    ta_b = make_assignment(dunia["guru"], dunia["mat"], xb)
    komp = make_components(ta_b)
    _, d = make_student("siswa_d", "Dimas")
    _, e = make_student("siswa_e", "Eka")
    add_member(xb, d), add_member(xb, e)
    Grade.objects.create(
        component=komp[0], student=d, score=D(90), entered_by=dunia["gu"]
    )  # UTS dan UAS kosong
    _isi_nilai(ta_b, e, dunia["gu"], 80)
    dunia["d"], dunia["e"] = d, e
    return dunia


def test_tc_101_kartu_guru_sesuai_data(client, guru_dua_kelas):
    """Covers: FR-31, UC-17."""
    dunia = guru_dua_kelas  # noqa: F811
    _jalankan(client, dunia)
    sebelum = Recommendation.objects.filter(rank__isnull=False).count()
    profil.ajukan_prestasi(
        dunia["e"],
        {
            "name": "Menunggu E",
            "category": "1",
            "level": "2",
            "year": "2026",
            "evidence_url": "https://x.example/e",
        },
    )
    profil.ajukan_prestasi(
        dunia["b"],
        {
            "name": "Menunggu B",
            "category": "1",
            "level": "2",
            "year": "2026",
            "evidence_url": "https://x.example/b",
        },
    )
    html = _buka(client, dunia["gu"], "dashboard:teacher-view").content.decode()
    assert _stat(html, "kelas") == 2
    assert _stat(html, "siswa") == 4  # A, C (X-A) dan D, E (X-B); B di kelas guru lain
    assert _stat(html, "validasi") == sebelum
    assert _stat(html, "prestasi") == 1  # hanya E (X-B); prestasi menunggu B (kelas guru lain) tidak ikut
    assert "Dashboard Guru" in html


def test_tc_101_rata_nilai_per_kelas_dan_mapel(client, guru_dua_kelas):
    """Covers: FR-31, UC-17."""
    html = _buka(client, guru_dua_kelas["gu"], "dashboard:teacher-view").content.decode()
    assert "79,5" in html and "2/2" in html  # X-A: (87 + 72) / 2
    assert ">80,0<" in html and "1/2" in html  # X-B: hanya siswa E yang lengkap


def test_tc_102_nilai_belum_lengkap_tidak_dihitung_dan_bukan_nol(client, guru_dua_kelas):
    """Covers: FR-31, UC-17, BR-09, BR-29."""
    html = _buka(client, guru_dua_kelas["gu"], "dashboard:teacher-view").content.decode()
    # siswa D (belum lengkap) tidak menurunkan rata-rata X-B menjadi (80 + 0) / 2 = 40
    assert ">40,0<" not in html and ">80,0<" in html
    assert (
        "Lengkapi nilai Matematika kelas X-B" in html
        and '1 siswa berstatus "belum lengkap"' in html.replace("&quot;", '"')
    )

    # tombol Isi nilai langsung membuka kelas yang dimaksud
    ta_b = TeachingAssignment.objects.get(school_class__name="X-B")
    assert f"{reverse('grading:grade-input')}?ta={ta_b.pk}" in html


def test_tc_103_data_kelas_guru_lain_tidak_tampil(client, guru_dua_kelas):
    """Covers: FR-31, UC-17, BR-06."""
    dunia = guru_dua_kelas  # noqa: F811
    html = _buka(client, dunia["gu2"], "dashboard:teacher-view").content.decode()
    assert _stat(html, "kelas") == 1 and _stat(html, "siswa") == 1
    assert ">X-A<" not in html and ">X-B<" not in html and ">XI-A<" in html
    g = _grafik(html)
    assert list(g) == ["XI-A"]


def test_grafik_kompetensi_rata_rata_per_kelas_dari_rubrik_terbaru(client, dunia):  # noqa: F811
    """Covers: FR-31, UC-17."""
    g = _grafik(_buka(client, dunia["gu"], "dashboard:teacher-view").content.decode())
    data = dict(zip(g["X-A"]["labels"], g["X-A"]["data"], strict=True))
    # X-A: siswa A (4, 3) dan C (2, 3): Matematika & logika 3,0; Pemecahan masalah 3,0; lainnya belum dinilai
    assert data == {"Matematika & logika": 3.0, "Pemecahan masalah": 3.0}


def test_guru_tanpa_kelas_empty_state(client):
    """Covers: FR-31, UC-17 (NFR-05)."""
    gu, _ = make_teacher("kosong")
    html = _buka(client, gu, "dashboard:teacher-view").content.decode()
    assert "Belum ada kelas yang diampu" in html


def test_guru_siswa_dan_admin_403_di_dashboard_guru(client, dunia):  # noqa: F811
    """Covers: FR-31, UC-17, FR-02."""
    for akun in (dunia["admin"], dunia["sa"]):
        assert _buka(client, akun, "dashboard:teacher-view").status_code == 403


# ---------------- FR-32 Siswa ----------------
def test_tc_104_dashboard_siswa_menampilkan_nilai_radar_minat_prestasi(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17."""
    html = _buka(client, dunia["sa"], "dashboard:student-view").content.decode()
    assert "Dashboard Siswa" in html and "Matematika" in html and "87,0" in html
    g = _grafik(html)
    assert "<h3>Matematika</h3>" in html and html.count('class="akhir"') == 1
    radar = dict(zip(g["radar"]["labels"], g["radar"]["data"], strict=True))
    assert radar["Matematika & logika"] == 4 and radar["Pemecahan masalah"] == 3
    assert radar["Sains"] is None  # belum dinilai: celah, bukan nol
    assert "Akademik &amp; olimpiade" in html and "versi 1" in html  # ringkasan minat
    assert "Juara" in html and "Terverifikasi" in html  # status prestasi


def test_tc_105_belum_ada_keputusan_bagian_hasil_kosong(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17, BR-26."""
    _jalankan(client, dunia)
    html = _buka(client, dunia["sa"], "dashboard:student-view").content.decode()
    assert "Hasil belum tersedia" in html and "Dipilih" not in html
    _validasi(client, _hasil(dunia)["siswa_a"], "SETUJUI", akun=dunia["gu"])
    html2 = _buka(client, dunia["sa"], "dashboard:student-view").content.decode()
    assert "Dipilih" in html2 and "81,7" in html2 and "Hasil belum tersedia" not in html2
    assert "Peringkat" not in html2


def test_tc_106_tidak_ada_data_siswa_lain(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17, BR-12, NFR-03."""
    html = _buka(client, dunia["sa"], "dashboard:student-view").content.decode()
    for nama in ("Budi", "Cahya", "siswa_b", "siswa_c"):
        assert nama not in html
    assert "84,0" not in html and "72,0" not in html  # nilai akhir siswa B dan C
    html_b = _buka(client, dunia["sb"], "dashboard:student-view").content.decode()
    assert "84,0" in html_b and "87,0" not in html_b


def test_siswa_belum_mengisi_kuesioner_perlu_tindakan(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17."""
    html = _buka(client, dunia["sb"], "dashboard:student-view").content.decode()
    assert "Isi kuesioner minat" in html and "Kuesioner belum diisi" in html
    _minat(dunia["b"], 3)
    html2 = _buka(client, dunia["sb"], "dashboard:student-view").content.decode()
    assert "Isi kuesioner minat" not in html2 and "versi 1" in html2


def test_siswa_prestasi_menunggu_ditandai(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17."""
    profil.ajukan_prestasi(
        dunia["b"],
        {
            "name": "Lomba X",
            "category": "1",
            "level": "2",
            "year": "2026",
            "evidence_url": "https://x.example/b",
        },
    )
    html = _buka(client, dunia["sb"], "dashboard:student-view").content.decode()
    assert "1 prestasi menunggu verifikasi" in html and "Menunggu" in html


def test_guru_dan_admin_403_di_dashboard_siswa(client, dunia):  # noqa: F811
    """Covers: FR-32, UC-17, FR-02."""
    for akun in (dunia["gu"], dunia["admin"]):
        assert _buka(client, akun, "dashboard:student-view").status_code == 403
