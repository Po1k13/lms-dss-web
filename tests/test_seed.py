"""Tes seed_demo (Keputusan-Proyek.md §7): isi, label sintetis, arketipe, determinisme."""

from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db.models import Sum

from academics.models import AcademicYear, ClassMember, SchoolClass, Subject, TeachingAssignment
from accounts.models import DataSource, Role, Student, Teacher, User
from grading import services
from grading.models import Grade, StudentCompetency

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded():
    call_command("seed_demo", "--seed", "42")


def test_isi_seed_sesuai_spesifikasi(seeded):
    assert User.objects.filter(role=Role.ADMIN).count() == 1
    assert Teacher.objects.count() == 6 and Student.objects.count() == 90
    aktif = AcademicYear.objects.get(is_active=True)
    assert str(aktif) == "2026/2027 Ganjil" and AcademicYear.objects.count() == 2
    assert sorted(SchoolClass.objects.filter(academic_year=aktif).values_list("name", flat=True)) == [
        "X-A",
        "X-B",
        "XI-A",
    ]
    assert Subject.objects.count() == 6
    assert TeachingAssignment.objects.filter(school_class__academic_year=aktif).count() == 18
    assert ClassMember.objects.filter(school_class__academic_year=aktif).count() == 90
    assert Grade.objects.count() > 3000 and StudentCompetency.objects.count() > 800


def test_semua_data_berlabel_sintetis(seeded):
    assert not User.objects.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert not Student.objects.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert not Grade.objects.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert not StudentCompetency.objects.exclude(data_source=DataSource.SYNTHETIC).exists()


def test_akun_demo_dapat_login_dan_siswa_lain_tidak(seeded, client, password):
    for u in ("admin_demo", "guru_demo", "siswa_demo"):
        assert client.login(username=u, password=password)
        client.logout()
    lain = User.objects.filter(role=Role.SISWA).exclude(username="siswa_demo").first()
    assert not lain.has_usable_password()


def test_arketipe_nilai_matematika(seeded):
    xa = TeachingAssignment.objects.get(
        school_class__name="X-A", school_class__academic_year__is_active=True, subject__code="MAT"
    )
    xb = TeachingAssignment.objects.get(
        school_class__name="X-B", school_class__academic_year__is_active=True, subject__code="MAT"
    )
    rekap_a = services.rekap_kelas(xa)
    rekap_b = services.rekap_kelas(xb)
    assert sum(1 for _, n in rekap_a if not n.complete) == 2  # 28 dari 30 lengkap
    assert sum(1 for _, n in rekap_b if not n.complete) == 6  # 24 dari 30 lengkap
    nilai = {s.user.username: n for s, n in rekap_a}
    assert any(n.complete and n.value == Decimal(80) for n in nilai.values())  # tepat di batas
    assert any(n.complete and n.value == Decimal(72) for n in nilai.values())  # gagal syarat


def test_nilai_kosong_bukan_nol(seeded):
    assert not Grade.objects.filter(score=0).exists()


def test_idempoten_tanpa_reset(seeded):
    jumlah = Grade.objects.count()
    call_command("seed_demo", "--seed", "42")
    assert Grade.objects.count() == jumlah and User.objects.filter(role=Role.SISWA).count() == 90


def test_deterministik_dengan_reset(seeded):
    total1 = Grade.objects.aggregate(t=Sum("score"))["t"]
    n1 = StudentCompetency.objects.count()
    call_command("seed_demo", "--seed", "42", "--reset")
    assert Grade.objects.aggregate(t=Sum("score"))["t"] == total1
    assert StudentCompetency.objects.count() == n1


def test_seed_lain_menghasilkan_data_berbeda(seeded):
    total1 = Grade.objects.aggregate(t=Sum("score"))["t"]
    call_command("seed_demo", "--seed", "7", "--reset")
    assert Grade.objects.aggregate(t=Sum("score"))["t"] != total1


# ---------------- paket 5.2: minat dan prestasi ----------------
def test_seed_minat_prestasi_berlabel_sintetis_dan_arketipe(seeded):
    from profiles import services as prof
    from profiles.models import Achievement, StudentInterest

    assert not StudentInterest.objects.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert not Achievement.objects.exclude(data_source=DataSource.SYNTHETIC).exists()
    assert not StudentInterest.objects.filter(score=0).exists()  # kosong tidak pernah nol
    # data tidak lengkap: tidak ada kuesioner (kosong), bukan skor nol
    kosong = Student.objects.filter(interests__isnull=True).count()
    assert kosong == 3  # satu per kelas
    # minat tinggi tetapi nilai sedang: skor akademik 5
    st = Student.objects.filter(interests__score=5, interests__category__code="akademik_olimpiade").first()
    assert st is not None
    # prestasi menunggu verifikasi ada di tiap kelas dan tidak dihitung SPK
    menunggu = Achievement.objects.filter(status="MENUNGGU")
    assert menunggu.count() == 6
    assert all(not prof.prestasi_terverifikasi(a.student).filter(pk=a.pk).exists() for a in menunggu)
    assert Achievement.objects.filter(status="DITOLAK").exclude(verification_note="").count() == 3
    # sebagian siswa punya dua versi minat; versi lama tetap tersimpan
    assert (
        StudentInterest.objects.filter(version=2).exists()
        and StudentInterest.objects.filter(version=1).exists()
    )
    versi, _, _ = prof.minat_terbaru(Student.objects.get(user__username="siswa_demo"))
    assert versi == 2


def test_seed_profil_deterministik_dan_idempoten(seeded):
    from profiles.models import Achievement, StudentInterest

    n_minat, n_pres = StudentInterest.objects.count(), Achievement.objects.count()
    skor = list(StudentInterest.objects.order_by("id").values_list("score", flat=True))
    call_command("seed_demo", "--seed", "42")  # tanpa reset: tidak menggandakan
    assert StudentInterest.objects.count() == n_minat and Achievement.objects.count() == n_pres
    call_command("seed_demo", "--seed", "42", "--reset")
    assert StudentInterest.objects.count() == n_minat and Achievement.objects.count() == n_pres
    assert list(StudentInterest.objects.order_by("id").values_list("score", flat=True)) == skor


def test_seed_menambah_profil_pada_database_paket_51(seeded):
    """Database yang sudah punya data paket 5.1 mendapat minat/prestasi tanpa --reset."""
    from profiles.models import Achievement, StudentInterest

    Achievement.objects.all().delete()
    StudentInterest.objects.all().delete()
    call_command("seed_demo", "--seed", "42")
    assert StudentInterest.objects.exists() and Achievement.objects.exists()


# ---------------- paket 5.3: kompetisi dan rekomendasi pada data seed ----------------
def test_seed_empat_kompetisi_lengkap_dengan_pembina_syarat_dan_bobot(seeded):
    from competitions.models import Competition

    daftar = {c.name: c for c in Competition.objects.select_related("coach__user")}
    assert set(daftar) == {
        "Olimpiade Matematika Tingkat Kota",
        "Lomba Karya Tulis Ilmiah",
        "Kompetisi Robotika",
        "Lomba Debat Bahasa Inggris",
    }
    for c in daftar.values():
        assert c.coach.user.role == Role.GURU and c.quota >= 1
        assert sum(k.weight for k in c.criteria.all()) == 100
    olim = daftar["Olimpiade Matematika Tingkat Kota"]
    assert olim.coach.user.username == "guru_demo" and olim.status == "DIBUKA"
    assert {k.code: int(k.weight) for k in olim.criteria.all()} == {"C1": 35, "C2": 30, "C3": 20, "C4": 15}
    assert sorted(r.req_type for r in olim.requirements.all()) == [
        "GRADE_LEVEL",
        "MIN_COMPETENCY",
        "MIN_SUBJECT_SCORE",
    ]
    assert daftar["Lomba Debat Bahasa Inggris"].status == "DIRENCANAKAN"


def test_seed_kompetisi_idempoten_dan_reset_menghapus_riwayat_demo(seeded, client):
    from competitions.models import Competition
    from recommendations.models import RecommendationRun

    gd = User.objects.get(username="guru_demo")
    olim = Competition.objects.get(name="Olimpiade Matematika Tingkat Kota")
    client.force_login(gd)
    client.post("/rekomendasi/jalankan/", {"kompetisi": olim.pk})
    assert RecommendationRun.objects.count() == 1
    call_command("seed_demo", "--seed", "42")  # tanpa reset: tidak menggandakan
    assert Competition.objects.count() == 4 and RecommendationRun.objects.count() == 1
    call_command("seed_demo", "--seed", "42", "--reset")
    assert Competition.objects.count() == 4 and RecommendationRun.objects.count() == 0


def test_rekomendasi_pada_data_seed_menampilkan_semua_status(seeded, client):
    """Demo path langkah 4: pembina menjalankan rekomendasi pada data seed."""
    from competitions.models import Competition
    from recommendations.models import Recommendation

    client.force_login(User.objects.get(username="guru_demo"))
    olim = Competition.objects.get(name="Olimpiade Matematika Tingkat Kota")
    r = client.post("/rekomendasi/jalankan/", {"kompetisi": olim.pk})
    assert r.status_code == 302
    status = {}
    for rec in Recommendation.objects.all():
        status[rec.status] = status.get(rec.status, 0) + 1
    assert sum(status.values()) == 90
    assert status["MEMENUHI"] > 0 and status["TIDAK_MEMENUHI"] > 0 and status["PERLU_DILENGKAPI"] > 0
    top = Recommendation.objects.filter(rank=1).get()
    assert top.in_quota and top.score is not None
    # arketipe tepat di batas (nilai Matematika 80, rubrik 3) lolos filter dan berskor
    batas = Recommendation.objects.get(student__user__username="siswa_006")  # indeks 5 di X-A
    assert batas.status == "MEMENUHI" and batas.score is not None


def test_robotika_pada_data_seed_menghasilkan_data_tidak_cukup(seeded, client):
    from competitions.models import Competition
    from recommendations.models import Recommendation

    client.force_login(User.objects.get(username="guru_04"))
    robotika = Competition.objects.get(name="Kompetisi Robotika")
    client.post("/rekomendasi/jalankan/", {"kompetisi": robotika.pk})
    assert Recommendation.objects.filter(status="DATA_TIDAK_CUKUP", rank__isnull=True).exists()


def test_menu_pembina_hanya_untuk_guru_pembina(seeded, client):
    client.force_login(User.objects.get(username="guru_demo"))
    assert "Jalankan Rekomendasi" in client.get("/", follow=True).content.decode()
    client.force_login(User.objects.get(username="guru_02"))  # mengampu Matematika XI-A, bukan pembina
    assert "Jalankan Rekomendasi" not in client.get("/", follow=True).content.decode()


# ---------------- akun demo selalu sesuai DEMO_PASSWORD ----------------
def test_seed_demo_menyamakan_kata_sandi_akun_demo_dengan_env(seeded, client, monkeypatch):
    """Database lama dengan kata sandi berbeda tetap bisa login setelah seed_demo dijalankan lagi."""
    lama = "Demo-Uji-2026!"
    baru = "Kata-Sandi-Baru-2027!"
    assert client.login(username="admin_demo", password=lama)
    client.logout()
    monkeypatch.setenv("DEMO_PASSWORD", baru)
    call_command("seed_demo", "--seed", "42")  # tanpa reset: akun lama dipertahankan
    for u in ("admin_demo", "guru_demo", "siswa_demo"):
        assert client.login(username=u, password=baru), u
        client.logout()
    assert not client.login(username="admin_demo", password=lama)


def test_seed_demo_mengaktifkan_kembali_akun_demo_nonaktif(seeded, client, password):
    from accounts.models import User

    User.objects.filter(username="guru_demo").update(is_active=False)
    assert not client.login(username="guru_demo", password=password)
    call_command("seed_demo", "--seed", "42")
    assert client.login(username="guru_demo", password=password)


def test_sinkron_akun_demo_tidak_menyentuh_akun_lain(seeded):
    from accounts.models import User
    from dashboard import seeding

    lain = User.objects.get(username="guru_02")
    hash_lama = lain.password
    seeding.sinkron_akun_demo("Apa-Saja-2026!")
    lain.refresh_from_db()
    assert lain.password == hash_lama
    assert seeding.sinkron_akun_demo("Apa-Saja-2026!") == 0  # idempoten
