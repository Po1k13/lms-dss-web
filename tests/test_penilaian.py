"""Tes paket 5.1 (batch 2): FR-08..FR-13, TC-006, TC-110. ID TC mengikuti SRS Bab 5."""

import json
from decimal import Decimal

import pytest
from django.urls import reverse

from audit.models import AuditLog, EventType
from grading import services
from grading.models import AssessmentComponent, Grade, StudentCompetency
from tests.factories import (
    PW,
    add_member,
    kompetensi,
    make_admin,
    make_assignment,
    make_class,
    make_components,
    make_student,
    make_subject,
    make_teacher,
    make_year,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def dunia():
    """Satu guru pengampu Matematika X-A (komponen Tugas 20, UTS 30, UAS 50), dua siswa, satu guru lain."""
    year = make_year()
    xa, xib = make_class(year, "X-A"), make_class(year, "XI-A", "XI")
    mat = make_subject()
    gu, guru = make_teacher("guru1")
    gu2, guru2 = make_teacher("guru2")
    ta = make_assignment(guru, mat, xa)
    ta_lain = make_assignment(guru2, mat, xib)
    komp = make_components(ta)
    su1, s1 = make_student("siswa1", "Siswa Satu")
    su2, s2 = make_student("siswa2", "Siswa Dua")
    su3, s3 = make_student("luar", "Siswa Luar")
    add_member(xa, s1), add_member(xa, s2), add_member(xib, s3)
    return dict(
        year=year,
        xa=xa,
        xib=xib,
        mat=mat,
        gu=gu,
        guru=guru,
        gu2=gu2,
        guru2=guru2,
        ta=ta,
        ta_lain=ta_lain,
        komp=komp,
        su1=su1,
        s1=s1,
        su2=su2,
        s2=s2,
        su3=su3,
        s3=s3,
    )


def _post_nilai(client, ta, student, comp, nilai):
    return client.post(
        reverse("grading:grade-input"), {"ta": ta.pk, f"n_{student.pk}_{comp.pk}": nilai}, follow=True
    )


# ---------------- FR-08 ----------------
def test_tc_024_guru_simpan_komponen_total_100(client, dunia):
    """Covers: FR-08, UC-05, BR-07."""
    ta = dunia["ta"]
    AssessmentComponent.objects.filter(teaching_assignment=ta).delete()
    client.force_login(dunia["gu"])
    r = client.post(
        reverse("grading:component-edit"),
        {"ta": ta.pk, "nama": ["Tugas", "UTS", "UAS"], "bobot": ["20", "30", "50"]},
    )
    assert r.status_code == 302
    assert ta.components.count() == 3 and sum(c.weight for c in ta.components.all()) == 100


def test_tc_025_total_bobot_bukan_100_ditolak_dengan_selisih(client, dunia):
    """Covers: FR-08, UC-05, BR-07."""
    ta = dunia["ta"]
    client.force_login(dunia["gu"])
    r = client.post(
        reverse("grading:component-edit"),
        {"ta": ta.pk, "nama": ["Tugas", "UTS", "UAS"], "bobot": ["20", "30", "40"]},
        follow=True,
    )
    assert "selisih 10%" in r.content.decode()
    assert sorted(c.weight for c in ta.components.all()) == [20, 30, 50]  # tidak berubah


def test_tc_026_guru_bukan_pengampu_ditolak_403(client, dunia):
    """Covers: FR-08, UC-05, BR-06."""
    client.force_login(dunia["gu2"])
    r = client.get(reverse("grading:component-edit") + f"?ta={dunia['ta'].pk}")
    assert r.status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["gu2"]).exists()


def test_komponen_dengan_nilai_tak_boleh_dihapus_dan_nama_ganda(dunia):
    from django.core.exceptions import ValidationError

    ta, (c1, *_), s1 = dunia["ta"], dunia["komp"], dunia["s1"]
    services.simpan_nilai(dunia["gu"], c1, s1, "80")
    with pytest.raises(ValidationError, match="sudah memiliki nilai"):
        services.simpan_komponen(ta, [("UTS", "50"), ("UAS", "50")])
    with pytest.raises(ValidationError, match="ganda"):
        services.simpan_komponen(ta, [("A", "50"), ("a", "50")])
    with pytest.raises(ValidationError, match="angka"):
        services.simpan_komponen(ta, [("A", "x"), ("B", "100")])
    with pytest.raises(ValidationError, match="minimal satu"):
        services.simpan_komponen(ta, [])


# ---------------- FR-02 (TC-006) ----------------
def test_tc_006_guru_bukan_pengampu_buka_input_nilai_kelas_lain_403(client, dunia):
    """Covers: FR-02, UC-06, BR-06 — guru bukan pengampu XI-A membuka URL input nilai kelas XI-A."""
    client.force_login(dunia["gu"])
    r = client.get(reverse("grading:grade-input") + f"?ta={dunia['ta_lain'].pk}")
    assert r.status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, entity="grading:grade-input").exists()


# ---------------- FR-09 ----------------
def test_tc_027_input_nilai_85_tersimpan(client, dunia):
    """Covers: FR-09, UC-06."""
    client.force_login(dunia["gu"])
    r = _post_nilai(client, dunia["ta"], dunia["s1"], dunia["komp"][0], "85")
    assert "berhasil disimpan" in r.content.decode()
    assert Grade.objects.get(student=dunia["s1"]).score == Decimal("85")


@pytest.mark.parametrize("nilai", ["105", "-1", "abc", "100,01"])
def test_tc_028_nilai_tidak_valid_ditolak(client, dunia, nilai):
    """Covers: FR-09, UC-06, BR-08."""
    client.force_login(dunia["gu"])
    r = _post_nilai(client, dunia["ta"], dunia["s1"], dunia["komp"][0], nilai)
    assert not Grade.objects.exists()
    assert "0–100" in r.content.decode()


def test_tc_029_siswa_di_luar_kelas_ditolak_403_dan_audit(client, dunia):
    """Covers: FR-09, UC-06, BR-06 — siswa bukan anggota kelas yang diampu."""
    client.force_login(dunia["gu"])
    r = client.post(
        reverse("grading:grade-input"),
        {"ta": dunia["ta"].pk, f"n_{dunia['s3'].pk}_{dunia['komp'][0].pk}": "90"},
    )
    assert r.status_code == 403 and not Grade.objects.exists()
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["gu"]).exists()


def test_kosong_tidak_dianggap_nol(client, dunia):
    client.force_login(dunia["gu"])
    _post_nilai(client, dunia["ta"], dunia["s1"], dunia["komp"][0], "")
    assert not Grade.objects.exists()


# ---------------- FR-10 ----------------
def test_tc_030_nilai_akhir_dihitung_dari_bobot(dunia):
    """Covers: FR-10, UC-06, BR-09 — Tugas 40% bernilai 80 dan Ujian 60% bernilai 90 → 86."""
    ta = dunia["ta"]
    AssessmentComponent.objects.filter(teaching_assignment=ta).delete()
    tugas, ujian = make_components(ta, (("Tugas", 40), ("Ujian", 60)))
    services.simpan_nilai(dunia["gu"], tugas, dunia["s1"], "80")
    services.simpan_nilai(dunia["gu"], ujian, dunia["s1"], "90")
    n = services.nilai_akhir(ta, dunia["s1"])
    assert n.complete and n.value == Decimal("86") and n.label == "86,0"


def test_tc_031_komponen_kosong_belum_lengkap_bukan_nol(client, dunia):
    """Covers: FR-10, UC-06, BR-09."""
    c = dunia["komp"]
    services.simpan_nilai(dunia["gu"], c[0], dunia["s1"], "90")
    services.simpan_nilai(dunia["gu"], c[2], dunia["s1"], "80")  # UTS kosong
    n = services.nilai_akhir(dunia["ta"], dunia["s1"])
    assert not n.complete and n.value is None and n.missing == ["UTS"] and n.label == "Belum lengkap"
    client.force_login(dunia["gu"])
    html = client.get(reverse("grading:final-view") + f"?ta={dunia['ta'].pk}").content.decode()
    assert "Belum lengkap" in html and "0,0" not in html


def test_tc_032_komponen_diisi_menjadi_lengkap(dunia):
    """Covers: FR-10, UC-06."""
    c = dunia["komp"]
    services.simpan_nilai(dunia["gu"], c[0], dunia["s1"], "100")
    services.simpan_nilai(dunia["gu"], c[2], dunia["s1"], "100")
    assert not services.nilai_akhir(dunia["ta"], dunia["s1"]).complete
    services.simpan_nilai(dunia["gu"], c[1], dunia["s1"], "100")
    n = services.nilai_akhir(dunia["ta"], dunia["s1"])
    assert n.complete and n.value == Decimal("100")


# ---------------- FR-11 ----------------
def test_tc_033_ubah_nilai_dicatat_lama_baru_penilai_waktu(dunia):
    """Covers: FR-11, UC-06, BR-10."""
    c = dunia["komp"][0]
    services.simpan_nilai(dunia["gu"], c, dunia["s1"], "80")
    services.simpan_nilai(dunia["gu"], c, dunia["s1"], "85")
    e = AuditLog.objects.filter(event_type=EventType.GRADE_CHANGE).order_by("-id").first()
    assert Decimal(e.before["score"]) == 80 and Decimal(e.after["score"]) == 85
    assert e.user == dunia["gu"] and e.created_at and "Siswa Satu" in e.detail


def test_tc_034_input_pertama_riwayat_lama_kosong(dunia):
    """Covers: FR-11, UC-06."""
    services.simpan_nilai(dunia["gu"], dunia["komp"][0], dunia["s1"], "70")
    e = AuditLog.objects.get(event_type=EventType.GRADE_CHANGE)
    assert e.before == {"score": None} and Decimal(e.after["score"]) == 70


def test_tc_035_riwayat_tidak_dapat_diubah_atau_dihapus(client, dunia):
    """Covers: FR-11, UC-06, NFR-08."""
    from audit.models import AppendOnlyError

    services.simpan_nilai(dunia["gu"], dunia["komp"][0], dunia["s1"], "70")
    client.force_login(dunia["gu"])
    html = client.get(reverse("grading:grade-history") + f"?ta={dunia['ta'].pk}").content.decode()
    assert "Siswa Satu" in html and "Hapus" not in html and "Ubah" not in html
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.filter(event_type=EventType.GRADE_CHANGE).delete()


def test_nilai_sama_tidak_menambah_riwayat(dunia):
    c = dunia["komp"][0]
    services.simpan_nilai(dunia["gu"], c, dunia["s1"], "70")
    services.simpan_nilai(dunia["gu"], c, dunia["s1"], "70,00")
    assert AuditLog.objects.filter(event_type=EventType.GRADE_CHANGE).count() == 1


# ---------------- FR-12 ----------------
def _url_komp(dunia, siswa):
    return reverse("grading:competency-assess") + f"?kelas={dunia['xa'].pk}&siswa={siswa.pk}"


def test_tc_036_rubrik_dan_catatan_tersimpan(client, dunia):
    """Covers: FR-12, UC-07."""
    k = kompetensi()
    client.force_login(dunia["gu"])
    r = client.post(
        reverse("grading:competency-assess"),
        {"siswa": dunia["s1"].pk, "kelas": dunia["xa"].pk, f"r_{k[0].pk}": "3", f"c_{k[0].pk}": "Baik"},
        follow=True,
    )
    assert "berhasil disimpan" in r.content.decode()
    sc = StudentCompetency.objects.get()
    assert sc.rubric == 3 and sc.note == "Baik" and sc.assessed_by == dunia["gu"] and sc.assessed_at
    assert sc.academic_year == dunia["year"]


@pytest.mark.parametrize("rubrik", ["0", "5", "x"])
def test_tc_037_rubrik_di_luar_1_sampai_4_ditolak(client, dunia, rubrik):
    """Covers: FR-12, UC-07, BR-11."""
    k = kompetensi()
    client.force_login(dunia["gu"])
    r = client.post(
        reverse("grading:competency-assess"),
        {"siswa": dunia["s1"].pk, "kelas": dunia["xa"].pk, f"r_{k[0].pk}": rubrik},
        follow=True,
    )
    assert not StudentCompetency.objects.exists() and "1–4" in r.content.decode()


def test_tc_038_siswa_di_luar_kelas_diampu_403(client, dunia):
    """Covers: FR-12, UC-07, BR-06."""
    client.force_login(dunia["gu"])
    assert client.get(_url_komp(dunia, dunia["s3"])).status_code == 403


def test_tc_039_rubrik_baru_dipakai_riwayat_lama_tersimpan_dan_audit(client, dunia):
    """Covers: FR-12, UC-07, BR-11."""
    k = kompetensi()[0]
    services.nilai_kompetensi(dunia["gu"], dunia["s1"], k, 2)
    services.nilai_kompetensi(dunia["gu"], dunia["s1"], k, 4, "naik")
    assert StudentCompetency.objects.filter(student=dunia["s1"]).count() == 2
    assert services.rubrik_terbaru(dunia["s1"])[k.pk].rubric == 4
    e = AuditLog.objects.filter(event_type=EventType.COMPETENCY_CHANGE).order_by("-id").first()
    assert e.before == {"rubric": 2} and e.after == {"rubric": 4}


# ---------------- FR-13 ----------------
def test_tc_040_siswa_lihat_rekap_dan_grafik_dua_periode(client, dunia):
    """Covers: FR-13, UC-08."""
    lalu = make_year("2025/2026", "GENAP", active=False)
    kl = make_class(lalu, "X-A")
    ta_lalu = make_assignment(dunia["guru"], dunia["mat"], kl)
    add_member(kl, dunia["s1"])
    (c_lalu,) = make_components(ta_lalu, (("Ujian", 100),))
    services.simpan_nilai(dunia["gu"], c_lalu, dunia["s1"], "70")
    for c, v in zip(dunia["komp"], ("90", "80", "88"), strict=True):
        services.simpan_nilai(dunia["gu"], c, dunia["s1"], v)
    services.nilai_kompetensi(dunia["gu"], dunia["s1"], kompetensi()[0], 4)
    client.force_login(dunia["su1"])
    r = client.get(reverse("grading:student-summary"))
    html = r.content.decode()
    assert r.status_code == 200 and "Matematika" in html and "Matematika &amp; logika" in html
    data = json.loads(html.split('id="grafik-data" type="application/json">')[1].split("</script>")[0])
    assert data["aktif"] == [pytest.approx(86.0)] and data["lalu"] == [70.0]


def test_tc_041_idor_siswa_lain_ditolak_403_dan_audit(client, dunia):
    """Covers: FR-13, UC-08, NFR-03."""
    client.force_login(dunia["su1"])
    r = client.get(reverse("grading:student-summary", args=[dunia["s2"].pk]))
    assert r.status_code == 403
    assert AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED, user=dunia["su1"]).exists()
    assert client.get(reverse("grading:student-summary", args=[dunia["s1"].pk])).status_code == 200


def test_tc_042_belum_ada_nilai_tampil_empty_state(client, dunia):
    """Covers: FR-13, UC-08."""
    client.force_login(dunia["su2"])
    html = client.get(reverse("grading:student-summary")).content.decode()
    assert "Belum ada nilai" in html and "<canvas" not in html


def test_guru_dan_admin_tak_boleh_buka_rekap_siswa(client, dunia):
    for u in (dunia["gu"], make_admin()):
        client.force_login(u)
        assert client.get(reverse("grading:student-summary")).status_code == 403


# ---------------- FR-34 (TC-110) ----------------
def test_tc_110_kejadian_penting_tercatat_dengan_pelaku_jenis_waktu(client, dunia):
    """Covers: FR-34, UC-19 — login gagal, akses ditolak, perubahan nilai dan kompetensi tercatat.

    Jenis REQUIREMENT_CHANGE, CRITERIA_CHANGE, RECOMMENDATION_RUN, dan REVIEW_DECISION dicakup pada paket 5.3.
    """
    client.post(reverse("accounts:session-login"), {"username": "guru1", "password": "salah"})
    client.post(reverse("accounts:session-login"), {"username": "guru1", "password": PW})
    client.get(reverse("accounts:user-list"))  # guru membuka halaman Admin → 403
    services.simpan_nilai(dunia["gu"], dunia["komp"][0], dunia["s1"], "75")
    services.nilai_kompetensi(dunia["gu"], dunia["s1"], kompetensi()[0], 3)
    client.logout()
    admin = make_admin()
    client.force_login(admin)
    html = client.get(reverse("audit:log-list")).content.decode()
    for jenis in ("LOGIN_FAILED", "LOGIN", "ACCESS_DENIED", "GRADE_CHANGE", "COMPETENCY_CHANGE"):
        assert f"<code>{jenis}</code>" in html
    assert "guru1" in html
    for e in AuditLog.objects.all():
        assert e.event_type and e.created_at
