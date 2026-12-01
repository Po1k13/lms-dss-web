"""Tes paket 5.1 (batch 1): FR-01, FR-02, FR-03, FR-06, FR-07, FR-34. ID TC mengikuti SRS Bab 5."""

import pytest
from django.urls import reverse

from academics.models import AcademicYear, ClassMember
from accounts.models import Role, User
from audit.models import AppendOnlyError, AuditLog, EventType
from tests.factories import (
    PW,
    add_member,
    make_admin,
    make_assignment,
    make_class,
    make_student,
    make_subject,
    make_teacher,
    make_user,
    make_year,
)

pytestmark = pytest.mark.django_db


# ---------------- FR-01 login dan logout ----------------
def test_tc_001_login_benar_diarahkan_ke_dashboard_sesuai_role(client):
    """Covers: FR-01, UC-01, UC-17 — tiap role masuk dan diarahkan ke dashboard role masing-masing."""
    from tests.factories import make_student, make_teacher

    make_user("a1", Role.ADMIN)
    make_teacher("g1")
    make_student("s1")
    for username, tujuan, judul in (
        ("a1", "dashboard:admin-view", "Dashboard Admin"),
        ("g1", "dashboard:teacher-view", "Dashboard Guru"),
        ("s1", "dashboard:student-view", "Dashboard Siswa"),
    ):
        r = client.post(
            reverse("accounts:session-login"), {"username": username, "password": PW}, follow=True
        )
        assert r.redirect_chain[-1][0] == reverse(tujuan)
        assert judul in r.content.decode()
        # beranda ("/") juga mengarah ke dashboard role yang sama
        assert client.get(reverse("home")).headers["Location"] == reverse(tujuan)
        client.post(reverse("accounts:session-logout"))


def test_beranda_tanpa_login_diarahkan_ke_halaman_login(client):
    """Covers: FR-01, UC-01."""
    r = client.get(reverse("home"))
    assert r.status_code == 302 and reverse("accounts:session-login") in r["Location"]


def test_tc_002_logout_mengakhiri_sesi_dan_halaman_terproteksi_ke_login(client):
    """Covers: FR-01, UC-01 — setelah Logout, halaman terproteksi diarahkan ke login."""
    make_user("a1", Role.ADMIN)
    client.post(reverse("accounts:session-login"), {"username": "a1", "password": PW})
    client.post(reverse("accounts:session-logout"))
    r = client.get(reverse("home"))
    assert r.status_code == 302 and reverse("accounts:session-login") in r["Location"]


def test_tc_003_login_salah_ditolak_pesan_umum_dan_tercatat_audit(client):
    """Covers: FR-01, UC-01, FR-34 — pesan umum dan LOGIN_FAILED tercatat."""
    make_user("s1", Role.SISWA)
    r = client.post(reverse("accounts:session-login"), {"username": "s1", "password": "salah"})
    html = r.content.decode()
    assert "tidak sesuai" in html and "password" not in html.split("tidak sesuai")[0][-80:].lower()
    e = AuditLog.objects.get(event_type=EventType.LOGIN_FAILED)
    assert e.user is None and "s1" in e.detail


def test_tc_004_akun_nonaktif_ditolak(client):
    """Covers: FR-01, UC-01."""
    make_user("off", Role.SISWA, is_active=False)
    r = client.post(reverse("accounts:session-login"), {"username": "off", "password": PW})
    assert "tidak sesuai" in r.content.decode()
    assert "_auth_user_id" not in client.session


# ---------------- FR-02 RBAC ----------------
def test_tc_005_siswa_buka_url_admin_403_dan_audit(client):
    """Covers: FR-02, UC-01, BR-02 — 403 dan ACCESS_DENIED tercatat."""
    u, _ = make_student()
    client.force_login(u)
    r = client.get(reverse("accounts:user-list"))
    assert r.status_code == 403
    e = AuditLog.objects.get(event_type=EventType.ACCESS_DENIED)
    assert e.user == u and e.entity == "accounts:user-list"


def test_tc_007_belum_login_diarahkan_ke_login_tanpa_data(client):
    """Covers: FR-02, UC-01."""
    r = client.get(reverse("accounts:user-list"))
    assert r.status_code == 302 and "masuk" in r["Location"]
    assert not AuditLog.objects.filter(event_type=EventType.ACCESS_DENIED).exists()


def test_tc_008_sidebar_hanya_menu_role(client):
    """Covers: FR-02, UC-01 — menu sidebar sesuai role."""
    a = make_admin()
    g, _ = make_teacher()
    s, _ = make_student()
    client.force_login(a)
    html = client.get(reverse("home"), follow=True).content.decode()
    assert "Audit Log" in html and "Penilaian" not in html
    client.force_login(g)
    html = client.get(reverse("home"), follow=True).content.decode()
    assert "Penilaian" in html and "Audit Log" not in html
    client.force_login(s)
    html = client.get(reverse("home"), follow=True).content.decode()
    assert "Kuesioner Minat" in html and "Audit Log" not in html and "Penilaian" not in html


# ---------------- FR-03 kelola akun ----------------
def test_tc_009_admin_buat_akun_guru_valid(client):
    """Covers: FR-03, UC-02 — akun GURU aktif beserta profil dan waktu pembuatan tercatat."""
    client.force_login(make_admin())
    r = client.post(
        reverse("accounts:user-create"),
        {"username": "guru_baru", "full_name": "Guru Baru", "role": "GURU", "password": "Katasandi-Kuat-77"},
    )
    assert r.status_code == 302
    u = User.objects.get(username="guru_baru")
    assert u.role == Role.GURU and u.is_active and u.date_joined and u.teacher
    assert u.password != "Katasandi-Kuat-77"


def test_tc_010_username_duplikat_ditolak(client):
    """Covers: FR-03, UC-02."""
    make_user("dup", Role.SISWA)
    client.force_login(make_admin())
    r = client.post(
        reverse("accounts:user-create"),
        {"username": "DUP", "full_name": "X", "role": "SISWA", "password": "Katasandi-Kuat-77"},
    )
    assert r.status_code == 200 and "sudah dipakai" in r.content.decode()
    assert User.objects.filter(username__iexact="dup").count() == 1


def test_tc_011_nonaktifkan_akun_tidak_bisa_login_data_tetap(client):
    """Covers: FR-03, UC-02."""
    s, siswa = make_student("sw")
    admin = make_admin()
    client.force_login(admin)
    r = client.post(reverse("accounts:user-deactivate", args=[s.pk]), {"aktif": "0"})
    assert r.status_code == 302
    s.refresh_from_db()
    assert not s.is_active and User.objects.filter(pk=s.pk).exists() and siswa.user_id == s.pk
    client.logout()
    r = client.post(reverse("accounts:session-login"), {"username": "sw", "password": PW})
    assert "tidak sesuai" in r.content.decode()


def test_tc_012_reset_kata_sandi_lama_tak_berlaku(client):
    """Covers: FR-03, UC-02."""
    s, _ = make_student("sw")
    client.force_login(make_admin())
    r = client.post(reverse("accounts:user-reset", args=[s.pk]), {"password": "Sandi-Baru-Kuat-88"})
    assert r.status_code == 302
    s.refresh_from_db()
    assert not s.check_password(PW) and s.check_password("Sandi-Baru-Kuat-88")


def test_admin_tak_bisa_menonaktifkan_akun_sendiri(client):
    a = make_admin()
    client.force_login(a)
    client.post(reverse("accounts:user-deactivate", args=[a.pk]), {"aktif": "0"})
    a.refresh_from_db()
    assert a.is_active


def test_kata_sandi_lemah_ditolak_validator(client):
    client.force_login(make_admin())
    r = client.post(
        reverse("accounts:user-create"),
        {"username": "x1", "full_name": "X", "role": "SISWA", "password": "12345"},
    )
    assert r.status_code == 200 and not User.objects.filter(username="x1").exists()


def test_daftar_akun_filter_dan_ubah(client):
    client.force_login(make_admin())
    make_teacher("guru_satu")
    s, _ = make_student("s1")
    r = client.get(reverse("accounts:user-list") + "?role=SISWA")
    html = r.content.decode()
    assert "s1" in html and "guru_satu" not in html
    r = client.post(reverse("accounts:user-edit", args=[s.pk]), {"full_name": "Nama Baru"})
    assert r.status_code == 302
    s.refresh_from_db()
    assert s.full_name == "Nama Baru"


def test_admin_tak_boleh_ubah_atau_reset_admin_lain(client):
    a1, a2 = make_admin("a1"), make_admin("a2")
    client.force_login(a1)
    assert client.get(reverse("accounts:user-edit", args=[a2.pk])).status_code == 403
    assert client.get(reverse("accounts:user-reset", args=[a2.pk])).status_code == 403


# ---------------- FR-06 periode ----------------
def test_tc_019_aktifkan_periode_baru_satu_aktif(client):
    """Covers: FR-06, UC-04, BR-05."""
    lama = make_year("2025/2026", "GENAP", active=True)
    baru = make_year("2026/2027", "GANJIL", active=False)
    client.force_login(make_admin())
    client.post(reverse("academics:year-activate", args=[baru.pk]))
    lama.refresh_from_db(), baru.refresh_from_db()
    assert baru.is_active and not lama.is_active
    assert AcademicYear.objects.filter(is_active=True).count() == 1


def test_tc_020_nonaktifkan_satu_satunya_periode_aktif_ditolak(client):
    """Covers: FR-06, UC-04, BR-05."""
    aktif = make_year(active=True)
    client.force_login(make_admin())
    r = client.post(reverse("academics:year-activate", args=[aktif.pk]), {"aksi": "nonaktifkan"}, follow=True)
    aktif.refresh_from_db()
    assert aktif.is_active and "tepat satu periode aktif" in r.content.decode()


def test_database_menolak_dua_periode_aktif():
    from django.db import IntegrityError, transaction

    make_year("2025/2026", "GENAP", True)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_year("2026/2027", "GANJIL", True)


def test_format_tahun_ajaran_divalidasi(client):
    client.force_login(make_admin())
    r = client.post(
        reverse("academics:year-create"), {"p-year_label": "2026-2027", "p-semester": "GANJIL"}, follow=True
    )
    assert not AcademicYear.objects.exists() and "YYYY/YYYY" in r.content.decode()
    client.post(reverse("academics:year-create"), {"p-year_label": "2026/2027", "p-semester": "GANJIL"})
    assert AcademicYear.objects.filter(year_label="2026/2027").exists()


# ---------------- FR-07 kelas dan mapel ----------------
def test_tc_021_admin_kelola_kelas_mapel_pengampu_anggota(client):
    """Covers: FR-07, UC-04."""
    year = make_year()
    _, guru = make_teacher()
    _, siswa = make_student()
    client.force_login(make_admin())
    client.post(
        reverse("academics:class-create"), {"k-academic_year": year.pk, "k-name": "X-A", "k-grade_level": "X"}
    )
    client.post(reverse("academics:subject-create"), {"m-code": "MAT", "m-name": "Matematika"})
    from academics.models import SchoolClass, Subject

    kelas, mapel = SchoolClass.objects.get(name="X-A"), Subject.objects.get(code="MAT")
    client.post(
        reverse("academics:assignment-create"),
        {"g-teacher": guru.pk, "g-subject": mapel.pk, "g-school_class": kelas.pk},
    )
    client.post(reverse("academics:member-add"), {"a-school_class": kelas.pk, "a-student": siswa.pk})
    assert (
        kelas.assignments.count() == 1
        and ClassMember.objects.filter(school_class=kelas, student=siswa).exists()
    )
    html = client.get(reverse("academics:year-list")).content.decode()
    assert "X-A" in html and "Matematika" in html


def test_tc_022_form_kelas_field_wajib_kosong_ditolak(client):
    """Covers: FR-07, UC-04."""
    client.force_login(make_admin())
    r = client.post(reverse("academics:class-create"), {"k-name": "", "k-grade_level": "X"}, follow=True)
    from academics.models import SchoolClass

    assert SchoolClass.objects.count() == 0 and "Nama kelas" in r.content.decode()


def test_tc_023_guru_hanya_melihat_kelas_diampu(client):
    """Covers: FR-07, UC-04, BR-06."""
    year = make_year()
    g1, t1 = make_teacher("g1")
    _, t2 = make_teacher("g2")
    xa, xib = make_class(year, "X-A"), make_class(year, "XI-A", "XI")
    mat = make_subject()
    make_assignment(t1, mat, xa)
    make_assignment(t2, make_subject("FIS", "Fisika"), xib)
    client.force_login(g1)
    html = client.get(reverse("academics:class-list")).content.decode()
    assert "X-A" in html and "XI-A" not in html


def test_siswa_tak_boleh_membuka_halaman_akademik(client):
    u, _ = make_student()
    client.force_login(u)
    assert client.get(reverse("academics:year-list")).status_code == 403
    assert client.get(reverse("academics:class-list")).status_code == 403


def test_tambah_anggota_ganda_ditolak(client):
    year = make_year()
    _, siswa = make_student()
    kelas = make_class(year)
    add_member(kelas, siswa)
    client.force_login(make_admin())
    r = client.post(
        reverse("academics:member-add"), {"a-school_class": kelas.pk, "a-student": siswa.pk}, follow=True
    )
    assert ClassMember.objects.count() == 1 and "sudah" in r.content.decode().lower()


# ---------------- FR-34 audit log ----------------
def test_tc_111_filter_audit_jenis_dan_tanggal(client):
    """Covers: FR-34, UC-19."""
    a = make_admin()
    client.force_login(a)
    client.post(reverse("accounts:session-login"), {"username": "tidak-ada", "password": "x"})
    AuditLog.objects.create(event_type=EventType.GRADE_CHANGE, user=a, detail="uji-nilai")
    html = client.get(reverse("audit:log-list") + "?jenis=GRADE_CHANGE").content.decode()
    assert "uji-nilai" in html and "LOGIN_FAILED" not in html.split("<tbody>")[1]
    html = client.get(reverse("audit:log-list") + "?dari=2999-01-01").content.decode()
    assert "Tidak ada kejadian sesuai filter" in html


def test_tc_112_non_admin_tidak_boleh_buka_audit_log(client):
    """Covers: FR-34, UC-19."""
    for u in (make_teacher("g")[0], make_student("s")[0]):
        client.force_login(u)
        assert client.get(reverse("audit:log-list")).status_code == 403


def test_tc_113_audit_tidak_dapat_diubah_atau_dihapus(client):
    """Covers: FR-34, UC-19, NFR-08."""
    e = AuditLog.objects.create(event_type=EventType.LOGIN, detail="x")
    with pytest.raises(AppendOnlyError):
        e.detail = "ubah"
        e.save()
    with pytest.raises(AppendOnlyError):
        e.delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().update(detail="y")
    client.force_login(make_admin())
    html = client.get(reverse("audit:log-list")).content.decode()
    assert "Hapus" not in html and "Ubah" not in html


def test_audit_menampilkan_perubahan_dalam_kalimat(client):
    """Covers: FR-34, UC-19."""
    a = make_admin()
    AuditLog.objects.create(
        event_type=EventType.GRADE_CHANGE,
        user=a,
        before={"score": "92.00"},
        after={"score": "94.00"},
    )
    AuditLog.objects.create(
        event_type=EventType.CRITERIA_CHANGE,
        user=a,
        before=[],
        after=[{"code": "C3", "weight": "20", "related_subject_ids": []}],
    )
    client.force_login(a)
    html = client.get(reverse("audit:log-list")).content.decode()
    assert "Sebelum: Nilai: 92.00" in html and "Sesudah: Nilai: 94.00" in html
    assert "Sebelum: belum ada" in html and "C3 Minat bidang: bobot 20" in html
    assert "related_subject_ids" not in html
