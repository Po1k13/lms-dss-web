"""Data uji sintetis yang deterministik (Keputusan-Proyek.md §7).

Semua baris berlabel `data_source=synthetic`.

Paket 5.1 mengisi akun, periode, kelas, mapel, guru, siswa, komponen, nilai, dan rubrik kompetensi.
Paket 5.2 menambah minat dan prestasi (`seed_profil`). Paket 5.3 menambah 4 kompetisi (`seed_kompetisi`).
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.utils import timezone
from faker import Faker

from academics.models import AcademicYear, ClassMember, SchoolClass, Subject, TeachingAssignment
from accounts.models import DataSource, Role, Student, Teacher, User
from competitions import services as kompetisi_services
from competitions.models import Competition, CompetitionCriterion, CompetitionRequirement
from grading.models import AssessmentComponent, Competency, Grade, StudentCompetency
from profiles.models import Achievement, AchievementStatus, InterestCategory, StudentInterest
from recommendations.models import (
    Recommendation,
    RecommendationDetail,
    RecommendationReview,
    RecommendationRun,
)

SYN = DataSource.SYNTHETIC
PERIODE_AKTIF = ("2026/2027", "GANJIL")
PERIODE_LALU = ("2025/2026", "GENAP")
KELAS = [("X-A", "X"), ("X-B", "X"), ("XI-A", "XI")]
MAPEL = [
    ("MAT", "Matematika"),
    ("FIS", "Fisika"),
    ("INF", "Informatika"),
    ("BIN", "Bahasa Indonesia"),
    ("BIG", "Bahasa Inggris"),
    ("SBD", "Seni Budaya"),
]
KOMPONEN = [("Tugas", 20), ("UTS", 30), ("UAS", 50)]
SISWA_PER_KELAS = 30
GURU = ["guru_demo", "guru_02", "guru_03", "guru_04", "guru_05", "guru_06"]
# mapel -> {kelas: guru}
PENGAMPU = {
    "MAT": {"X-A": "guru_demo", "X-B": "guru_demo", "XI-A": "guru_02"},
    "FIS": {k: "guru_03" for k, _ in KELAS},
    "INF": {k: "guru_04" for k, _ in KELAS},
    "BIN": {k: "guru_05" for k, _ in KELAS},
    "BIG": {k: "guru_06" for k, _ in KELAS},
    "SBD": {k: "guru_05" for k, _ in KELAS},
}
# Arketipe siswa (Keputusan-Proyek.md §7): tujuh pertama di tiap kelas; sisanya "umum"
ARKETIPE = [
    "kuat_matematika",
    "kuat_bahasa",
    "minat_tinggi_nilai_sedang",
    "data_tidak_lengkap",
    "prestasi_menunggu",
    "tepat_di_batas",
    "gagal_syarat",
]
# indeks siswa dengan UAS Matematika kosong (nilai akhir "belum lengkap")
UAS_MAT_KOSONG = {"X-A": {3, 13}, "X-B": {3, 13, 14, 15, 16, 17}, "XI-A": {3}}
BAHASA = {"BIN", "BIG"}


@dataclass
class Hasil:
    akun_baru: int = 0
    domain_dibuat: bool = False
    siswa: int = 0
    guru: int = 0
    nilai: int = 0
    rubrik: int = 0
    minat: int = 0
    prestasi: int = 0
    kompetisi: int = 0


def _klip(x, lo=0, hi=100):
    return max(lo, min(hi, x))


KOMPETISI = [
    # nama, penyelenggara, kode kategori, tingkat, pembina, kuota, status, syarat nilai (kode mapel, min)
    (
        "Olimpiade Matematika Tingkat Kota",
        "Dinas Pendidikan (contoh)",
        "akademik_olimpiade",
        2,
        "guru_demo",
        3,
        "DIBUKA",
        ("MAT", 80, 3),
    ),
    (
        "Lomba Karya Tulis Ilmiah",
        "Balai Bahasa (contoh)",
        "karya_tulis_inovasi",
        3,
        "guru_05",
        3,
        "DIBUKA",
        None,
    ),
    (
        "Kompetisi Robotika",
        "Komunitas Robotik (contoh)",
        "robotika_rekayasa",
        3,
        "guru_04",
        2,
        "DIBUKA",
        None,
    ),
    (
        "Lomba Debat Bahasa Inggris",
        "Lembaga Bahasa (contoh)",
        "bahasa_debat",
        2,
        "guru_06",
        2,
        "DIRENCANAKAN",
        ("BIG", 75, None),
    ),
]


def reset_domain():
    """Hapus data sintetis domain (urutan menghormati FK PROTECT).

    Akun demo yang punya jejak audit dipertahankan.
    """
    nama_kompetisi = [k[0] for k in KOMPETISI]
    # riwayat rekomendasi tambah-saja: hapus lewat manajer dasar (hanya untuk data demo)
    for model, filt in (
        (RecommendationReview, {"recommendation__run__competition__name__in": nama_kompetisi}),
        (RecommendationDetail, {"recommendation__run__competition__name__in": nama_kompetisi}),
        (Recommendation, {"run__competition__name__in": nama_kompetisi}),
        (RecommendationRun, {"competition__name__in": nama_kompetisi}),
    ):
        model._base_manager.filter(**filt).delete()
    CompetitionCriterion.objects.filter(competition__name__in=nama_kompetisi).delete()
    CompetitionRequirement.objects.filter(competition__name__in=nama_kompetisi).delete()
    Competition.objects.filter(name__in=nama_kompetisi).delete()
    Achievement.objects.filter(data_source=SYN).delete()
    StudentInterest.objects.filter(data_source=SYN).delete()
    StudentCompetency.objects.filter(data_source=SYN).delete()
    Grade.objects.filter(data_source=SYN).delete()
    AssessmentComponent.objects.filter(
        teaching_assignment__school_class__academic_year__year_label__in=[PERIODE_AKTIF[0], PERIODE_LALU[0]]
    ).delete()
    for model in (ClassMember, TeachingAssignment):
        model.objects.filter(
            school_class__academic_year__year_label__in=[PERIODE_AKTIF[0], PERIODE_LALU[0]]
        ).delete()
    SchoolClass.objects.filter(academic_year__year_label__in=[PERIODE_AKTIF[0], PERIODE_LALU[0]]).delete()
    AcademicYear.objects.filter(year_label__in=[PERIODE_AKTIF[0], PERIODE_LALU[0]]).delete()
    Subject.objects.filter(code__in=[c for c, _ in MAPEL]).delete()
    Student.objects.filter(data_source=SYN, user__audit_entries__isnull=True).delete()
    Teacher.objects.filter(data_source=SYN, user__audit_entries__isnull=True).delete()
    User.objects.filter(data_source=SYN, audit_entries__isnull=True).delete()


def _akun(username, role, nama, password, hasil):
    user, dibuat = User.objects.get_or_create(
        username=username, defaults={"role": role, "full_name": nama, "data_source": SYN}
    )
    if dibuat:
        user.set_password(password)
        user.save(update_fields=["password"])
        hasil.akun_baru += 1
    return user


AKUN_DEMO = ("admin_demo", "guru_demo", "siswa_demo")


def sinkron_akun_demo(password: str) -> int:
    """Samakan kata sandi dan status aktif tiga akun demo dengan DEMO_PASSWORD (data sintetis).

    `seed_demo` hanya memberi kata sandi saat akun dibuat; bila `.env` diubah atau database lama dipakai,
    kata sandi di database bisa berbeda dari `.env`. Fungsi ini idempoten dan mengembalikan jumlah akun yang
    diperbaiki. Hanya berlaku untuk tiga akun demo tetap, bukan akun lain.
    """
    diperbaiki = 0
    for user in User.objects.filter(username__in=AKUN_DEMO):
        ubah = []
        if not user.check_password(password):
            user.set_password(password)
            ubah.append("password")
        if not user.is_active:
            user.is_active = True
            ubah.append("is_active")
        if ubah:
            user.save(update_fields=ubah)
            diperbaiki += 1
    return diperbaiki


AKHIRAN_LAMA = " (fiktif)"


def rapikan_nama() -> int:
    """Hapus akhiran "(fiktif)" pada nama akun sintetis dari database versi lama; idempoten.

    Status sintetis tetap tercatat pada `data_source`.
    """
    n = 0
    for user in User.objects.filter(data_source=DataSource.SYNTHETIC, full_name__endswith=AKHIRAN_LAMA):
        user.full_name = user.full_name.removesuffix(AKHIRAN_LAMA)
        user.save(update_fields=["full_name"])
        n += 1
    return n


def seed_domain(seed: int, password: str) -> Hasil:
    rng = random.Random(seed)
    fake = Faker("id_ID")
    fake.seed_instance(seed)
    hasil = Hasil()

    admin = _akun("admin_demo", Role.ADMIN, "Bu Rina", password, hasil)
    guru_user = {}
    for uname in GURU:
        nama = "Pak Dimas" if uname == "guru_demo" else f"{fake.first_name()} {fake.last_name()}"
        u = _akun(uname, Role.GURU, nama, password, hasil)
        Teacher.objects.get_or_create(user=u, defaults={"data_source": SYN})
        guru_user[uname] = u
    hasil.guru = len(GURU)

    aktif, _ = AcademicYear.objects.get_or_create(
        year_label=PERIODE_AKTIF[0], semester=PERIODE_AKTIF[1], defaults={"is_active": False}
    )
    lalu, _ = AcademicYear.objects.get_or_create(
        year_label=PERIODE_LALU[0], semester=PERIODE_LALU[1], defaults={"is_active": False}
    )
    if not AcademicYear.objects.filter(is_active=True).exists():
        aktif.is_active = True
        aktif.save(update_fields=["is_active"])
    subjects = {c: Subject.objects.get_or_create(code=c, defaults={"name": n})[0] for c, n in MAPEL}
    kompetensi = list(Competency.objects.order_by("id"))

    # ---- siswa (sekali untuk kedua periode) ----
    siswa_per_kelas: dict[str, list[tuple[Student, str, float]]] = {}
    nomor = 0
    for nama_kelas, _ in KELAS:
        daftar = []
        for idx in range(SISWA_PER_KELAS):
            nomor += 1
            if nomor == 1:
                username, nama = "siswa_demo", "Alya"
                pw = password
            else:
                username, nama = f"siswa_{nomor:03d}", f"{fake.first_name()} {fake.last_name()}"
                pw = None  # akun tanpa kata sandi: tidak untuk login
            user, dibuat = User.objects.get_or_create(
                username=username, defaults={"role": Role.SISWA, "full_name": nama, "data_source": SYN}
            )
            if dibuat:
                user.password = make_password(pw)
                user.save(update_fields=["password"])
                hasil.akun_baru += 1
            st, _ = Student.objects.get_or_create(user=user, defaults={"data_source": SYN})
            arketipe = ARKETIPE[idx] if idx < len(ARKETIPE) else "umum"
            dasar = _klip(rng.gauss(74, 7), 55, 95)
            if arketipe == "minat_tinggi_nilai_sedang":
                dasar = _klip(dasar, 62, 70)
            daftar.append((st, arketipe, dasar))
        siswa_per_kelas[nama_kelas] = daftar
        hasil.siswa += len(daftar)

    # ---- kelas, penugasan, komponen, nilai ----
    nilai_baru, rubrik_baru = [], []
    sekarang = timezone.now()
    for periode, label in ((aktif, "aktif"), (lalu, "lalu")):
        for nama_kelas, jenjang in KELAS:
            kelas, _ = SchoolClass.objects.get_or_create(
                academic_year=periode, name=nama_kelas, defaults={"grade_level": jenjang}
            )
            for st, _, _ in siswa_per_kelas[nama_kelas]:
                ClassMember.objects.get_or_create(school_class=kelas, student=st)
            for kode, subj in subjects.items():
                guru = guru_user[PENGAMPU[kode][nama_kelas]]
                ta, _ = TeachingAssignment.objects.get_or_create(
                    school_class=kelas, subject=subj, defaults={"teacher": guru.teacher}
                )
                komp = [
                    AssessmentComponent.objects.get_or_create(
                        teaching_assignment=ta, name=n, defaults={"weight": Decimal(w)}
                    )[0]
                    for n, w in KOMPONEN
                ]
                for idx, (st, arketipe, dasar) in enumerate(siswa_per_kelas[nama_kelas]):
                    target = dasar + rng.gauss(0, 4)
                    if kode == "MAT" and arketipe == "kuat_matematika":
                        target += 14
                    if kode in BAHASA and arketipe == "kuat_bahasa":
                        target += 14
                    if kode == "MAT" and arketipe == "kuat_bahasa":
                        target -= 4
                    if label == "lalu":
                        target -= max(0.0, rng.gauss(3, 3))
                    nilai = [int(_klip(round(target + rng.gauss(0, 4)))) for _ in komp]
                    if label == "aktif" and kode == "MAT":
                        if arketipe == "tepat_di_batas":
                            nilai = [80, 80, 80]
                        elif arketipe == "gagal_syarat":
                            nilai = [72, 72, 72]
                    kosong_uas = (
                        (kode == "MAT" and idx in UAS_MAT_KOSONG[nama_kelas])
                        or (arketipe == "data_tidak_lengkap" and kode in {"MAT", "FIS", "INF"})
                    ) and label == "aktif"
                    for j, c in enumerate(komp):
                        if kosong_uas and c.name == "UAS":
                            continue  # komponen kosong: tidak ada baris (bukan nol)
                        nilai_baru.append(
                            Grade(
                                component=c,
                                student=st,
                                score=Decimal(nilai[j]),
                                entered_by=guru,
                                updated_at=sekarang - timedelta(days=rng.randint(1, 60)),
                                data_source=SYN,
                            )
                        )
            if label != "aktif":
                continue
            for st, arketipe, dasar in siswa_per_kelas[nama_kelas]:
                n_komp = 6 if arketipe == "data_tidak_lengkap" else len(kompetensi)
                for kom in kompetensi[:n_komp]:
                    r = int(_klip(round(1 + (dasar - 55) / 14 + rng.gauss(0, 0.5)), 1, 4))
                    if arketipe == "kuat_matematika" and kom.code in {
                        "matematika_logika",
                        "pemecahan_masalah",
                    }:
                        r = 4
                    if arketipe == "kuat_bahasa" and kom.code in {"bahasa", "komunikasi"}:
                        r = 4
                    if kom.code == "matematika_logika":
                        if arketipe == "gagal_syarat":
                            r = 2
                        elif arketipe == "tepat_di_batas":
                            r = 3
                    rubrik_baru.append(
                        StudentCompetency(
                            student=st,
                            competency=kom,
                            academic_year=aktif,
                            rubric=r,
                            assessed_by=guru_user["guru_demo"],
                            data_source=SYN,
                            assessed_at=sekarang - timedelta(days=rng.randint(1, 30)),
                        )
                    )
    # hapus duplikasi bila dijalankan ulang tanpa --reset sudah ditangani oleh pemeriksaan di pemanggil
    Grade.objects.bulk_create(nilai_baru, batch_size=500, ignore_conflicts=True)
    StudentCompetency.objects.bulk_create(rubrik_baru, batch_size=500)
    hasil.nilai, hasil.rubrik = len(nilai_baru), len(rubrik_baru)
    hasil.domain_dibuat = True
    _ = admin
    return hasil


# ---------------- paket 5.2: minat dan prestasi ----------------
# indeks kategori (urutan migrasi data): 0 akademik, 1 sains, 2 teknologi, 3 robotika, 4 seni,
# 5 bahasa & debat, 6 olahraga, 7 kewirausahaan, 8 karya tulis
MINAT_ARKETIPE = {
    "kuat_matematika": {0: 5, 1: 4, 2: 4},
    "kuat_bahasa": {5: 5, 8: 4},
    "minat_tinggi_nilai_sedang": {0: 5, 1: 5, 2: 4},  # minat tinggi, nilai sedang (62-70)
}
# arketipe -> [(nama, kategori, tingkat, tahun, peringkat, status, catatan)]
PRESTASI_ARKETIPE = {
    "kuat_matematika": [("Juara 2 Olimpiade Matematika Kota", 0, 2, 2025, "Juara 2", "TERVERIFIKASI", "")],
    "kuat_bahasa": [("Finalis Debat Bahasa Inggris Kota", 5, 2, 2025, "Finalis", "TERVERIFIKASI", "")],
    "prestasi_menunggu": [
        ("Peserta Lomba Karya Ilmiah Provinsi", 8, 3, 2026, "Peserta", "MENUNGGU", ""),
        ("Juara 1 Lomba Robotik Sekolah", 3, 1, 2026, "Juara 1", "MENUNGGU", ""),
    ],
    "tepat_di_batas": [
        ("Juara 3 Olimpiade Sains Sekolah", 0, 2, 2025, "Juara 3", "TERVERIFIKASI", ""),
        ("Lomba Poster Sekolah", 4, 1, 2024, "Peserta", "DITOLAK", "Bukti tidak terbaca"),
    ],
}


def seed_profil(seed: int) -> Hasil:
    """Minat (versi bertanggal) dan prestasi sintetis; idempoten (dilewati bila minat sintetis sudah ada).

    Memakai pengacak sendiri (seed + 1) agar data paket 5.1 tidak berubah. Arketipe = tujuh siswa pertama
    (urut pembuatan) tiap kelas periode aktif; data_tidak_lengkap sengaja tanpa kuesioner (kosong, bukan nol).
    """
    hasil = Hasil()
    if StudentInterest.objects.filter(data_source=SYN).exists():
        return hasil
    rng = random.Random(seed + 1)
    kategori = list(InterestCategory.objects.order_by("id"))
    sekarang = timezone.now()
    minat, prestasi = [], []
    for kelas in SchoolClass.objects.filter(academic_year__is_active=True).order_by("name"):
        verifikator = User.objects.get(username=PENGAMPU["MAT"][kelas.name])
        anggota = ClassMember.objects.filter(school_class=kelas).select_related("student")
        for idx, m in enumerate(anggota.order_by("id")):
            st = m.student
            arketipe = ARKETIPE[idx] if idx < len(ARKETIPE) else "umum"
            if arketipe != "data_tidak_lengkap":
                dasar = MINAT_ARKETIPE.get(arketipe, {})
                skor = {
                    i: dasar.get(i, rng.randint(1, 3 if arketipe in MINAT_ARKETIPE else 5)) for i in range(9)
                }
                versi_lama = idx % 5 == 0  # sebagian siswa punya dua versi (riwayat tetap tersimpan)
                if versi_lama:
                    lama = {i: _klip(v + rng.choice([-1, 0, 1]), 1, 5) for i, v in skor.items()}
                    waktu = sekarang - timedelta(days=rng.randint(60, 90))
                    minat += [
                        StudentInterest(
                            student=st,
                            category=k,
                            version=1,
                            score=lama[i],
                            submitted_at=waktu,
                            data_source=SYN,
                        )
                        for i, k in enumerate(kategori)
                    ]
                waktu = sekarang - timedelta(days=rng.randint(1, 30))
                minat += [
                    StudentInterest(
                        student=st,
                        category=k,
                        version=2 if versi_lama else 1,
                        score=skor[i],
                        submitted_at=waktu,
                        data_source=SYN,
                    )
                    for i, k in enumerate(kategori)
                ]
            daftar = list(PRESTASI_ARKETIPE.get(arketipe, []))
            if arketipe == "umum" and rng.random() < 0.2:
                daftar.append(
                    (
                        f"Peserta Lomba {kategori[(c := rng.randint(0, 8))].name}",
                        c,
                        rng.randint(1, 3),
                        2025,
                        "Peserta",
                        "TERVERIFIKASI",
                        "",
                    )
                )
            for nama, c, tingkat, tahun, rank, status, catatan in daftar:
                dibuat = sekarang - timedelta(days=rng.randint(5, 40))
                final = status != "MENUNGGU"
                prestasi.append(
                    Achievement(
                        student=st,
                        category=kategori[c],
                        name=nama,
                        level=tingkat,
                        year=tahun,
                        rank=rank,
                        evidence_url=f"https://contoh.example/bukti/{st.pk}-{len(prestasi) + 1}",
                        status=AchievementStatus(status),
                        verified_by=verifikator if final else None,
                        verified_at=dibuat + timedelta(days=2) if final else None,
                        verification_note=catatan,
                        created_at=dibuat,
                        data_source=SYN,
                    )
                )
    StudentInterest.objects.bulk_create(minat, batch_size=500)
    Achievement.objects.bulk_create(prestasi)
    hasil.minat, hasil.prestasi = len(minat), len(prestasi)
    return hasil


# ---------------- paket 5.3: kompetisi ----------------
def seed_kompetisi() -> Hasil:
    """4 kompetisi demo beserta pembina, syarat, dan bobot (template bidang); idempoten per nama.

    Tidak membuat run: guru pembina menjalankannya pada demo path langkah 4. Kompetisi dilewati bila
    guru pembina atau mapel yang dirujuk belum ada.
    """
    hasil = Hasil()
    for nama, penyelenggara, kode_kat, tingkat, pembina, kuota, status, nilai in KOMPETISI:
        if Competition.objects.filter(name=nama).exists():
            continue
        guru = Teacher.objects.filter(user__username=pembina).first()
        if guru is None:
            continue
        c = Competition.objects.create(
            name=nama,
            organizer=penyelenggara,
            category=InterestCategory.objects.get(code=kode_kat),
            level=tingkat,
            coach=guru,
            quota=kuota,
            status=status,
            registration_start=date(2026, 11, 20),
            registration_end=date(2026, 12, 5),
            event_start=date(2027, 1, 15),
            event_end=date(2027, 1, 16),
            url="https://contoh.example/" + kode_kat,
        )
        CompetitionRequirement.objects.create(competition=c, req_type="GRADE_LEVEL", grade_levels=["X", "XI"])
        if nilai:
            mapel = Subject.objects.filter(code=nilai[0]).first()
            if mapel:
                CompetitionRequirement.objects.create(
                    competition=c, req_type="MIN_SUBJECT_SCORE", subject=mapel, min_value=Decimal(nilai[1])
                )
            if nilai[2]:
                kom = Competency.objects.get(code="matematika_logika")
                CompetitionRequirement.objects.create(
                    competition=c, req_type="MIN_COMPETENCY", competency=kom, min_value=Decimal(nilai[2])
                )
        for kode, t in kompetisi_services.template_untuk(c).items():
            CompetitionCriterion.objects.create(
                competition=c,
                code=kode,
                weight=Decimal(t["weight"]),
                related_subject_ids=list(t["subjects"]),
                related_competency_ids=list(t["competencies"]),
            )
        hasil.kompetisi += 1
    return hasil
