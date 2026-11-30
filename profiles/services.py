"""Aturan bisnis minat dan prestasi.

Covers: FR-14..FR-16, UC-09..UC-11, BR-12..BR-15, TM-12, TM-24, TM-28.

Data kosong tidak pernah menjadi nol: siswa tanpa kuesioner tidak punya baris `StudentInterest`
(`minat_terbaru` mengembalikan None). Hanya prestasi TERVERIFIKASI yang dipakai SPK; yang MENUNGGU
tidak dihitung dan ditandai (`prestasi_menunggu`). Pelanggaran akses memunculkan PermissionDenied;
handler 403 terpusat mencatat ACCESS_DENIED di audit log.
"""

import os
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone

from academics import services as akademik
from profiles.models import Achievement, AchievementStatus, InterestCategory, StudentInterest

# TM-24: batas berkas bukti (disetujui 9 Nov 2026)
EKSTENSI_BUKTI = (".pdf", ".png", ".jpg", ".jpeg")
UKURAN_BUKTI_MAKS = 5 * 1024 * 1024
TAHUN_MIN, TAHUN_MAKS = 1990, 2100

TINGKAT = [
    (1, "1 — Sekolah"),
    (2, "2 — Kabupaten/kota"),
    (3, "3 — Provinsi"),
    (4, "4 — Nasional"),
    (5, "5 — Internasional"),
]


def daftar_kategori():
    return list(InterestCategory.objects.order_by("id"))


# ---------------- FR-14 minat ----------------
def minat_terbaru(student):
    """(versi, {category_id: skor}, waktu) versi terbaru, atau None bila belum pernah mengisi."""
    versi = StudentInterest.objects.filter(student=student).aggregate(v=Max("version"))["v"]
    if versi is None:
        return None
    baris = list(StudentInterest.objects.filter(student=student, version=versi))
    return versi, {b.category_id: b.score for b in baris}, max(b.submitted_at for b in baris)


def simpan_minat(student, jawaban: dict, data_source="manual") -> int:
    """Simpan satu pengisian sebagai versi baru; semua kategori wajib, skor 1-5 (TM-12).

    `jawaban`: {category_id: nilai mentah}. Melempar ValidationError({str(category_id): pesan}).
    """
    kategori = daftar_kategori()
    galat, bersih = {}, {}
    for k in kategori:
        mentah = str(jawaban.get(k.pk, "")).strip()
        if mentah == "":
            galat[str(k.pk)] = f"Pilih skor untuk kategori {k.name}."
            continue
        if not mentah.isdigit() or not 1 <= int(mentah) <= 5:
            galat[str(k.pk)] = f"Skor {k.name} harus bilangan bulat 1 sampai 5."
            continue
        bersih[k.pk] = int(mentah)
    if galat:
        raise ValidationError(galat)
    for _ in range(3):  # ulangi bila dua simpan bersamaan berebut nomor versi
        try:
            with transaction.atomic():
                versi = (
                    StudentInterest.objects.filter(student=student).aggregate(v=Max("version"))["v"] or 0
                ) + 1
                sekarang = timezone.now()
                StudentInterest.objects.bulk_create(
                    StudentInterest(
                        student=student,
                        category=k,
                        version=versi,
                        score=bersih[k.pk],
                        submitted_at=sekarang,
                        data_source=data_source,
                    )
                    for k in kategori
                )
                return versi
        except IntegrityError:
            continue
    raise ValidationError({"__all__": "Penyimpanan bersamaan gagal. Coba simpan lagi."})


# ---------------- FR-15 prestasi ----------------
def daftar_prestasi(student):
    return (
        Achievement.objects.filter(student=student).select_related("category").order_by("-created_at", "-id")
    )


def ajukan_prestasi(student, data: dict, berkas=None, data_source="manual") -> Achievement:
    """Ajukan prestasi berstatus MENUNGGU. Melempar ValidationError({field: pesan})."""
    galat = {}
    nama = (data.get("name") or "").strip()
    if not nama:
        galat["name"] = "Nama prestasi wajib diisi."
    elif len(nama) > 200:
        galat["name"] = "Nama prestasi maksimal 200 karakter."

    kategori = None
    kid = str(data.get("category") or "")
    if kid.isdigit():
        kategori = InterestCategory.objects.filter(pk=int(kid)).first()
    if kategori is None:
        galat["category"] = "Pilih bidang prestasi."

    level = str(data.get("level") or "")
    if not level.isdigit() or not 1 <= int(level) <= 5:
        galat["level"] = "Tingkat harus 1 sampai 5."

    tahun = str(data.get("year") or "")
    if not tahun.isdigit() or not TAHUN_MIN <= int(tahun) <= TAHUN_MAKS:
        galat["year"] = f"Tahun harus berupa angka {TAHUN_MIN} sampai {TAHUN_MAKS}."
    elif int(tahun) > date.today().year:
        galat["year"] = "Tahun tidak boleh melebihi tahun berjalan."

    peringkat = (data.get("rank") or "").strip()
    if len(peringkat) > 50:
        galat["rank"] = "Peringkat maksimal 50 karakter."

    tautan = (data.get("evidence_url") or "").strip()
    if tautan:
        if len(tautan) > 200:
            galat["evidence_url"] = "Tautan maksimal 200 karakter."
        else:
            try:
                URLValidator(schemes=["http", "https"])(tautan)
            except ValidationError:
                galat["evidence_url"] = "Tautan tidak valid; awali dengan http:// atau https://."

    if berkas:
        ext = os.path.splitext(berkas.name)[1].lower()
        if ext not in EKSTENSI_BUKTI:
            galat["evidence_file"] = "Jenis berkas harus PDF, PNG, atau JPG."
        elif berkas.size > UKURAN_BUKTI_MAKS:
            galat["evidence_file"] = "Ukuran berkas maksimal 5 MB."
    elif not tautan:
        galat["evidence_file"] = "Isi bukti berupa berkas atau tautan."
    if galat:
        raise ValidationError(galat)

    return Achievement.objects.create(
        student=student,
        category=kategori,
        name=nama,
        level=int(level),
        year=int(tahun),
        rank=peringkat,
        evidence_file=berkas if berkas else "",
        evidence_url=tautan,
        data_source=data_source,
    )


def bisa_lihat_bukti(user, ach: Achievement) -> bool:
    """Pemilik prestasi atau guru yang mengampu kelas siswa tersebut."""
    if user.is_siswa_role:
        return ach.student.user_id == user.pk
    if user.is_guru_role:
        return akademik.siswa_diampu_guru(user, ach.student)
    return False


# ---------------- FR-16 verifikasi ----------------
def prestasi_untuk_guru(user, status=None):
    """Prestasi siswa pada kelas periode aktif yang diampu guru (BR-06)."""
    qs = Achievement.objects.filter(student__in=akademik.siswa_diampu_qs(user)).select_related(
        "student__user", "category", "verified_by"
    )
    if status:
        qs = qs.filter(status=status)
    return qs.order_by("created_at", "id")


def prestasi_guru_atau_403(user, pk) -> Achievement:
    """Ambil prestasi bila siswanya di kelas yang diampu; selain itu 403 (404 bila tidak ada)."""
    ach = get_object_or_404(Achievement.objects.select_related("student__user", "category"), pk=pk)
    if not akademik.siswa_diampu_guru(user, ach.student):
        raise PermissionDenied
    return ach


@transaction.atomic
def putuskan_prestasi(user, pk, aksi: str, catatan: str = "") -> Achievement:
    """Verifikasi atau tolak prestasi MENUNGGU. Catatan wajib saat tolak (BR-15).

    Prestasi yang sudah final tidak diubah; revisi = pengajuan baru (TM-28).
    """
    ach = prestasi_guru_atau_403(user, pk)
    catatan = (catatan or "").strip()
    if aksi not in ("verifikasi", "tolak"):
        raise ValidationError("Aksi tidak dikenal.")
    if ach.status != AchievementStatus.MENUNGGU:
        raise ValidationError("Prestasi ini sudah diputuskan dan tidak dapat diubah.")
    if aksi == "tolak" and not catatan:
        raise ValidationError("Catatan penolakan wajib diisi.")
    ach.status = AchievementStatus.TERVERIFIKASI if aksi == "verifikasi" else AchievementStatus.DITOLAK
    ach.verified_by = user
    ach.verified_at = timezone.now()
    ach.verification_note = catatan
    ach.save(update_fields=["status", "verified_by", "verified_at", "verification_note"])
    return ach


# ---------------- untuk SPK (paket 5.3) ----------------
def prestasi_terverifikasi(student):
    """Hanya TERVERIFIKASI yang dipakai SPK (BR-14)."""
    return Achievement.objects.filter(student=student, status=AchievementStatus.TERVERIFIKASI)


def prestasi_menunggu(student):
    """Tidak dihitung SPK; ditandai (TC-052)."""
    return Achievement.objects.filter(student=student, status=AchievementStatus.MENUNGGU)


# ---------------- pengumpulan massal untuk SPK ----------------
def minat_terbaru_massal(student_ids) -> dict:
    """{student_id: {category_id: skor}} versi terbaru; siswa tanpa kuesioner tidak ada di hasil (kosong)."""
    terbaru = dict(
        StudentInterest.objects.filter(student_id__in=student_ids)
        .values("student_id")
        .annotate(v=Max("version"))
        .values_list("student_id", "v")
    )
    hasil: dict = {}
    for b in StudentInterest.objects.filter(student_id__in=list(terbaru)):
        if b.version == terbaru[b.student_id]:
            hasil.setdefault(b.student_id, {})[b.category_id] = b.score
    return hasil


def prestasi_massal(student_ids):
    """(tingkat tertinggi TERVERIFIKASI {(siswa, kategori): tingkat}, jumlah MENUNGGU {(siswa, kategori): n}).

    Hanya TERVERIFIKASI yang dihitung SPK; MENUNGGU hanya dihitung untuk penandaan (BR-14).
    """
    tertinggi: dict = {}
    menunggu: dict = {}
    for a in Achievement.objects.filter(student_id__in=student_ids).exclude(status=AchievementStatus.DITOLAK):
        kunci = (a.student_id, a.category_id)
        if a.status == AchievementStatus.TERVERIFIKASI:
            tertinggi[kunci] = max(tertinggi.get(kunci, 0), a.level)
        else:
            menunggu[kunci] = menunggu.get(kunci, 0) + 1
    return tertinggi, menunggu
