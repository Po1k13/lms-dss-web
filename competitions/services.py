"""Aturan bisnis kompetisi, syarat wajib, dan kriteria SAW.

Covers: FR-17, FR-18, FR-19, UC-12, BR-16..BR-18, TM-01, TM-13, TM-19.

Perubahan syarat dan kriteria dicatat di audit log (REQUIREMENT_CHANGE / CRITERIA_CHANGE) dengan isi
sebelum dan sesudah. Run yang sudah selesai tidak terpengaruh karena menyimpan snapshot sendiri (FR-20).
"""

from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction

from academics.models import Subject
from accounts.models import Teacher
from audit import services as audit
from audit.models import EventType
from competitions.models import (
    Competition,
    CompetitionCriterion,
    CompetitionRequirement,
    CompetitionStatus,
)
from grading.models import Competency
from profiles.models import InterestCategory

JENJANG = ("X", "XI", "XII")
KODE_KRITERIA = ("C1", "C2", "C3", "C4")


def polos(d) -> str:
    """Desimal tanpa notasi ilmiah dan tanpa nol di belakang (80.00 -> '80')."""
    return format(Decimal(d).normalize(), "f")


def validasi_bobot(daftar):
    """daftar = [(kode, bobot)]: total tepat 100 dan minimal satu kriteria (BR-18). Melempar ValueError."""
    if not daftar:
        raise ValueError("Tetapkan minimal satu kriteria.")
    total = sum((b for _, b in daftar), Decimal(0))
    if total != 100:
        selisih = Decimal(100) - total
        arah = "kurang" if selisih > 0 else "lebih"
        raise ValueError(f"Total bobot harus 100 (saat ini {polos(total)}; {arah} {polos(abs(selisih))}).")


# Template bidang (FR-19, TM-01): usulan bobot dan pemetaan terkait; Admin dapat mengubahnya.
# kode kategori -> (bobot C1..C4, kode mapel C1, kode kompetensi C2)
TEMPLATE_BIDANG = {
    "akademik_olimpiade": ((35, 30, 20, 15), ["MAT"], ["matematika_logika", "pemecahan_masalah"]),
    "karya_tulis_inovasi": ((25, 35, 25, 15), ["BIN"], ["penelitian_penulisan", "bahasa"]),
    "robotika_rekayasa": ((30, 30, 25, 15), ["FIS", "INF"], ["pemrograman_teknologi", "pemecahan_masalah"]),
    "bahasa_debat": ((25, 35, 25, 15), ["BIG"], ["bahasa", "komunikasi"]),
}
TEMPLATE_UMUM = ((25, 25, 25, 25), [], [])


def daftar_kompetisi():
    return Competition.objects.select_related("category", "coach__user").order_by("id")


def daftar_guru():
    return Teacher.objects.select_related("user").filter(user__is_active=True).order_by("user__full_name")


# ---------------- FR-17 ----------------
def _tanggal(data, kunci, galat, label):
    mentah = (data.get(kunci) or "").strip()
    if not mentah:
        return None
    try:
        return date.fromisoformat(mentah)
    except ValueError:
        galat[kunci] = f"{label} bukan tanggal yang valid."
        return None


def _bilangan(mentah, minimum, maksimum):
    mentah = str(mentah or "").strip()
    if not mentah.lstrip("-").isdigit():
        return None
    nilai = int(mentah)
    return nilai if minimum <= nilai <= maksimum else None


@transaction.atomic
def simpan_kompetisi(data: dict, instance: Competition | None = None) -> Competition:
    """Buat atau ubah kompetisi; wajib tepat satu guru pembina (BR-16). ValidationError({field: pesan})."""
    galat = {}
    nama = (data.get("name") or "").strip()
    if not nama:
        galat["name"] = "Nama kompetisi wajib diisi."
    elif len(nama) > 200:
        galat["name"] = "Nama kompetisi maksimal 200 karakter."
    penyelenggara = (data.get("organizer") or "").strip()
    if not penyelenggara:
        galat["organizer"] = "Penyelenggara wajib diisi."
    elif len(penyelenggara) > 200:
        galat["organizer"] = "Penyelenggara maksimal 200 karakter."
    kategori = None
    if str(data.get("category") or "").isdigit():
        kategori = InterestCategory.objects.filter(pk=int(data["category"])).first()
    if kategori is None:
        galat["category"] = "Pilih bidang kompetisi."
    tingkat = _bilangan(data.get("level"), 1, 5)
    if tingkat is None:
        galat["level"] = "Tingkat harus 1 sampai 5."
    kuota = _bilangan(data.get("quota"), 1, 100000)
    if kuota is None:
        galat["quota"] = "Kuota harus bilangan bulat minimal 1."
    pembina = None
    if str(data.get("coach") or "").isdigit():
        pembina = daftar_guru().filter(pk=int(data["coach"])).first()
    if pembina is None:
        galat["coach"] = "Tetapkan tepat satu guru pembina."
    status = data.get("status") or CompetitionStatus.DIRENCANAKAN
    if status not in CompetitionStatus.values:
        galat["status"] = "Status tidak valid."
    reg_mulai = _tanggal(data, "registration_start", galat, "Pendaftaran mulai")
    reg_selesai = _tanggal(data, "registration_end", galat, "Pendaftaran selesai")
    acara_mulai = _tanggal(data, "event_start", galat, "Pelaksanaan mulai")
    acara_selesai = _tanggal(data, "event_end", galat, "Pelaksanaan selesai")
    if reg_mulai and reg_selesai and reg_selesai < reg_mulai:
        galat["registration_end"] = "Pendaftaran selesai tidak boleh sebelum pendaftaran mulai."
    if acara_mulai and acara_selesai and acara_selesai < acara_mulai:
        galat["event_end"] = "Pelaksanaan selesai tidak boleh sebelum pelaksanaan mulai."
    tautan = (data.get("url") or "").strip()
    if tautan:
        try:
            URLValidator(schemes=["http", "https"])(tautan)
        except ValidationError:
            galat["url"] = "Tautan tidak valid; awali dengan http:// atau https://."
        if len(tautan) > 200:
            galat["url"] = "Tautan maksimal 200 karakter."
    if galat:
        raise ValidationError(galat)
    obj = instance or Competition()
    obj.name, obj.organizer, obj.category, obj.level = nama, penyelenggara, kategori, tingkat
    obj.coach, obj.quota, obj.status = pembina, kuota, status
    obj.registration_start, obj.registration_end = reg_mulai, reg_selesai
    obj.event_start, obj.event_end, obj.url = acara_mulai, acara_selesai, tautan
    obj.save()
    return obj


# ---------------- FR-18 syarat ----------------
def _ringkas_syarat(c: Competition):
    return [
        {
            "req_type": r.req_type,
            "subject_id": r.subject_id,
            "competency_id": r.competency_id,
            "category_id": r.category_id,
            "grade_levels": r.grade_levels,
            "min_value": polos(r.min_value) if r.min_value is not None else None,
        }
        for r in c.requirements.order_by("id")
    ]


def _desimal(mentah):
    try:
        return Decimal(str(mentah).strip().replace(",", "."))
    except InvalidOperation:
        return None


@transaction.atomic
def simpan_syarat(user, c: Competition, data) -> list[CompetitionRequirement]:
    """Ganti seluruh syarat kompetisi dengan isian form (satu syarat per tipe). `data` = QueryDict/dict.

    Tipe aktif bila kotak `use_<tipe>` dicentang. Parameter divalidasi per tipe (BR-17); rubrik 1-4.
    """
    getlist = data.getlist if hasattr(data, "getlist") else lambda k: data.get(k, [])
    galat, baru = {}, []
    if data.get("use_GRADE_LEVEL"):
        pilih = [j for j in getlist("grade_levels") if j in JENJANG]
        if not pilih:
            galat["grade_levels"] = "Pilih minimal satu jenjang kelas."
        else:
            baru.append(
                CompetitionRequirement(competition=c, req_type="GRADE_LEVEL", grade_levels=sorted(pilih))
            )
    spesifikasi = (
        ("MIN_SUBJECT_SCORE", "subject", Subject, "subject", 0, 100, "nilai minimum (0 sampai 100)"),
        ("MIN_COMPETENCY", "competency", Competency, "competency", 1, 4, "rubrik minimum (1 sampai 4)"),
        (
            "MIN_ACHIEVEMENT_LEVEL",
            "category",
            InterestCategory,
            "category",
            1,
            5,
            "tingkat minimum (1 sampai 5)",
        ),
    )
    for tipe, kolom, model, prefiks, lo, hi, label in spesifikasi:
        if not data.get(f"use_{tipe}"):
            continue
        rujukan = None
        pk = str(data.get(f"{prefiks}_{tipe}") or "")
        if pk.isdigit():
            rujukan = model.objects.filter(pk=int(pk)).first()
        if rujukan is None:
            galat[tipe] = "Pilih mapel, kompetensi, atau bidang untuk syarat ini."
            continue
        nilai = _desimal(data.get(f"min_{tipe}"))
        if nilai is None or not (lo <= nilai <= hi):
            galat[tipe] = f"Isi {label}."
            continue
        baru.append(CompetitionRequirement(competition=c, req_type=tipe, min_value=nilai, **{kolom: rujukan}))
    if galat:
        raise ValidationError(galat)
    sebelum = _ringkas_syarat(c)
    c.requirements.all().delete()
    CompetitionRequirement.objects.bulk_create(baru)
    sesudah = _ringkas_syarat(c)
    audit.record(
        EventType.REQUIREMENT_CHANGE,
        user=user,
        entity="competitions",
        entity_id=c.pk,
        before=sebelum,
        after=sesudah,
        detail=f"Syarat kompetisi {c.name} diubah.",
    )
    return list(c.requirements.order_by("id"))


# ---------------- FR-19 kriteria dan bobot ----------------
def _ringkas_kriteria(c: Competition):
    return [
        {
            "code": k.code,
            "weight": polos(k.weight),
            "related_subject_ids": k.related_subject_ids,
            "related_competency_ids": k.related_competency_ids,
        }
        for k in c.criteria.order_by("code")
    ]


def template_untuk(c: Competition) -> dict:
    """Isian awal kriteria dari template bidang: {kode: {weight, subjects, competencies}}."""
    bobot, kode_mapel, kode_komp = TEMPLATE_BIDANG.get(c.category.code, TEMPLATE_UMUM)
    mapel = list(Subject.objects.filter(code__in=kode_mapel).values_list("pk", flat=True))
    komp = list(Competency.objects.filter(code__in=kode_komp).values_list("pk", flat=True))
    return {
        kode: {
            "weight": bobot[i],
            "subjects": mapel if kode == "C1" else [],
            "competencies": komp if kode == "C2" else [],
        }
        for i, kode in enumerate(("C1", "C2", "C3", "C4"))
    }


def kriteria_tersimpan(c: Competition) -> dict:
    return {
        k.code: {
            "weight": polos(k.weight),
            "subjects": k.related_subject_ids,
            "competencies": k.related_competency_ids,
        }
        for k in c.criteria.all()
    }


@transaction.atomic
def simpan_kriteria(user, c: Competition, data) -> list[CompetitionCriterion]:
    """Ganti kriteria dan bobot. Total bobot 100 (BR-18); C1 butuh mapel, C2 butuh kompetensi terkait."""
    getlist = data.getlist if hasattr(data, "getlist") else lambda k: data.get(k, [])
    galat, daftar = {}, []
    for kode in KODE_KRITERIA:
        if not data.get(f"use_{kode}"):
            continue
        bobot = _desimal(data.get(f"weight_{kode}"))
        if bobot is None or bobot <= 0 or bobot > 100:
            galat[kode] = f"Bobot {kode} harus angka lebih dari 0 dan paling besar 100."
            continue
        mapel, komp = [], []
        if kode == "C1":
            mapel = [int(v) for v in getlist("subjects_C1") if str(v).isdigit()]
            ada = set(Subject.objects.filter(pk__in=mapel).values_list("pk", flat=True))
            mapel = [m for m in mapel if m in ada]
            if not mapel:
                galat[kode] = "C1 memerlukan minimal satu mapel terkait."
                continue
        if kode == "C2":
            komp = [int(v) for v in getlist("competencies_C2") if str(v).isdigit()]
            ada = set(Competency.objects.filter(pk__in=komp).values_list("pk", flat=True))
            komp = [m for m in komp if m in ada]
            if not komp:
                galat[kode] = "C2 memerlukan minimal satu kompetensi terkait."
                continue
        daftar.append((kode, bobot, mapel, komp))
    if not galat:
        try:
            validasi_bobot([(k, b) for k, b, _, _ in daftar])
        except ValueError as exc:
            galat["__all__"] = str(exc)
    if galat:
        raise ValidationError(galat)
    sebelum = _ringkas_kriteria(c)
    c.criteria.all().delete()
    CompetitionCriterion.objects.bulk_create(
        CompetitionCriterion(
            competition=c, code=k, weight=b, related_subject_ids=m, related_competency_ids=kp
        )
        for k, b, m, kp in daftar
    )
    audit.record(
        EventType.CRITERIA_CHANGE,
        user=user,
        entity="competitions",
        entity_id=c.pk,
        before=sebelum,
        after=_ringkas_kriteria(c),
        detail=f"Kriteria dan bobot kompetisi {c.name} diubah.",
    )
    return list(c.criteria.order_by("code"))


# ---------------- untuk modul rekomendasi ----------------
def syarat_kompetisi(c: Competition):
    return c.requirements.select_related("subject", "competency", "category").order_by("id")


def kriteria_kompetisi(c: Competition):
    return c.criteria.order_by("code")


def kompetisi_dibina(user):
    """Kompetisi yang dibina guru (TM-02: pembina mewarisi hak Guru)."""
    return (
        Competition.objects.filter(coach__user=user).select_related("category", "coach__user").order_by("id")
    )


def kompetisi_dibuka():
    """Kompetisi berstatus dibuka, pendaftaran yang paling dekat ditutup lebih dulu."""
    daftar = (
        Competition.objects.filter(status=CompetitionStatus.DIBUKA)
        .select_related("category", "coach__user")
        .prefetch_related("requirements__subject", "requirements__competency", "requirements__category")
    )
    return sorted(daftar, key=lambda c: (c.registration_end or date.max, c.name))
