"""Aturan bisnis penilaian dan kompetensi.

Covers: FR-08..FR-13, UC-05..UC-08, BR-06..BR-12.

Data kosong tidak pernah menjadi nol: komponen yang belum dinilai tidak memiliki baris `Grade`,
dan nilai akhir
berstatus "belum lengkap" (BR-09).
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from academics.models import AcademicYear, ClassMember, TeachingAssignment
from academics.services import periode_aktif
from audit import services as audit
from audit.models import AuditLog, EventType
from grading.models import AssessmentComponent, Competency, Grade, StudentCompetency

DUA = Decimal("0.01")


def fmt(d: Decimal) -> str:
    """Tampilkan desimal tanpa notasi ilmiah dan tanpa nol di belakang (mis. 20.00 -> 20)."""
    return format(d.normalize(), "f")


@dataclass
class NilaiAkhir:
    value: Decimal | None
    complete: bool
    missing: list[str] = field(default_factory=list)

    @property
    def label(self):
        return "Belum lengkap" if not self.complete else f"{self.value:.1f}".replace(".", ",")


# ---------------- hak akses data (BR-06) ----------------
def penugasan_guru(user, pk) -> TeachingAssignment:
    """Penugasan milik guru yang login; selain itu 403 (404 bila tidak ada)."""
    ta = get_object_or_404(
        TeachingAssignment.objects.select_related("teacher__user", "subject", "school_class__academic_year"),
        pk=pk,
    )
    if ta.teacher.user_id != user.pk:
        raise PermissionDenied
    return ta


def daftar_penugasan(user):
    return TeachingAssignment.objects.filter(
        teacher__user=user, school_class__academic_year__is_active=True
    ).select_related("subject", "school_class")


# ---------------- FR-08 komponen dan bobot ----------------
def _desimal(teks, nama):
    try:
        return Decimal(str(teks).strip().replace(",", "."))
    except (InvalidOperation, AttributeError):
        raise ValidationError(f"{nama} harus berupa angka.") from None


@transaction.atomic
def simpan_komponen(ta: TeachingAssignment, baris: list[tuple[str, str]]) -> list[AssessmentComponent]:
    """Simpan komponen dan bobot. Total bobot harus tepat 100% (BR-07)."""
    bersih = [(n.strip(), b) for n, b in baris if n.strip() or str(b).strip()]
    if not bersih:
        raise ValidationError("Isi minimal satu komponen penilaian.")
    nama_set, total, data = set(), Decimal("0"), []
    for nama, bobot in bersih:
        if not nama:
            raise ValidationError("Nama komponen tidak boleh kosong.")
        if nama.lower() in nama_set:
            raise ValidationError(f"Nama komponen '{nama}' ganda.")
        nama_set.add(nama.lower())
        w = _desimal(bobot, f"Bobot '{nama}'")
        if w <= 0 or w > 100:
            raise ValidationError(f"Bobot '{nama}' harus lebih dari 0 dan paling besar 100.")
        total += w
        data.append((nama, w))
    if total != 100:
        selisih = fmt(abs(Decimal(100) - total))
        raise ValidationError(f"Total bobot harus 100%. Saat ini {fmt(total)}% (selisih {selisih}%).")
    ada = {c.name.lower(): c for c in ta.components.all()}
    hasil = []
    for nama, w in data:
        c = ada.pop(nama.lower(), None)
        if c:
            c.name, c.weight = nama, w
            c.save(update_fields=["name", "weight"])
        else:
            c = AssessmentComponent.objects.create(teaching_assignment=ta, name=nama, weight=w)
        hasil.append(c)
    for sisa in ada.values():  # komponen yang dibuang hanya boleh bila belum ada nilai
        if sisa.grades.exists():
            raise ValidationError(f"Komponen '{sisa.name}' sudah memiliki nilai dan tidak dapat dihapus.")
        sisa.delete()
    return hasil


# ---------------- FR-09 input nilai, FR-11 riwayat ----------------
def _parse_nilai(raw) -> Decimal:
    teks = str(raw).strip().replace(",", ".")
    try:
        nilai = Decimal(teks)
    except InvalidOperation:
        raise ValidationError("Nilai harus berupa angka 0–100.") from None
    if not nilai.is_finite() or nilai < 0 or nilai > 100:
        raise ValidationError("Nilai harus berada pada rentang 0–100.")
    return nilai.quantize(DUA, rounding=ROUND_HALF_UP)


@transaction.atomic
def simpan_nilai(user, komponen: AssessmentComponent, student, raw) -> Grade | None:
    """Simpan nilai satu komponen. Isian kosong diabaikan (tidak dianggap nol).

    403 bila guru bukan pengampu atau siswa bukan anggota kelas (BR-06). Setiap perubahan dicatat di audit log
    dengan nilai lama dan baru (FR-11).
    """
    ta = komponen.teaching_assignment
    if ta.teacher.user_id != user.pk:
        raise PermissionDenied
    if not ClassMember.objects.filter(school_class=ta.school_class, student=student).exists():
        raise PermissionDenied
    if raw is None or str(raw).strip() == "":
        return None
    nilai = _parse_nilai(raw)
    grade = Grade.objects.filter(component=komponen, student=student).first()
    lama = grade.score if grade else None
    if grade and grade.score == nilai:
        return grade
    if grade:
        grade.score, grade.entered_by = nilai, user
        grade.save(update_fields=["score", "entered_by", "updated_at"])
    else:
        grade = Grade.objects.create(component=komponen, student=student, score=nilai, entered_by=user)
    audit.record(
        EventType.GRADE_CHANGE,
        user=user,
        entity="grades",
        entity_id=grade.pk,
        before={"score": None if lama is None else str(lama)},
        after={"score": str(nilai)},
        detail=f"{student} · {komponen.name} ({ta.subject} {ta.school_class})",
    )
    return grade


def riwayat_nilai(ta: TeachingAssignment):
    ids = list(Grade.objects.filter(component__teaching_assignment=ta).values_list("pk", flat=True))
    return (
        AuditLog.objects.filter(event_type=EventType.GRADE_CHANGE, entity="grades", entity_id__in=ids)
        .select_related("user")
        .order_by("-created_at", "-id")
    )


# ---------------- FR-10 nilai akhir ----------------
def nilai_akhir(ta: TeachingAssignment, student) -> NilaiAkhir:
    """Σ(nilai × bobot) / 100. Komponen tanpa nilai → belum lengkap (bukan nol)."""
    komponen = list(ta.components.all())
    if not komponen:
        return NilaiAkhir(None, False, ["(belum ada komponen)"])
    skor = {g.component_id: g.score for g in Grade.objects.filter(student=student, component__in=komponen)}
    kosong = [c.name for c in komponen if c.pk not in skor]
    if kosong:
        return NilaiAkhir(None, False, kosong)
    total = sum(skor[c.pk] * c.weight for c in komponen) / Decimal(100)
    return NilaiAkhir(total, True)


def rekap_kelas(ta: TeachingAssignment):
    members = ClassMember.objects.filter(school_class=ta.school_class).select_related("student__user")
    return [(m.student, nilai_akhir(ta, m.student)) for m in members.order_by("student__user__full_name")]


# ---------------- FR-12 kompetensi ----------------
def kelas_siswa_diampu(user, student):
    """Kelas periode aktif milik siswa yang diampu guru (BR-06)."""
    return ClassMember.objects.filter(
        student=student,
        school_class__academic_year__is_active=True,
        school_class__assignments__teacher__user=user,
    ).distinct()


def rubrik_terbaru(student) -> dict[int, StudentCompetency]:
    hasil: dict[int, StudentCompetency] = {}
    for sc in StudentCompetency.objects.filter(student=student).order_by("assessed_at", "id"):
        hasil[sc.competency_id] = sc
    return hasil


@transaction.atomic
def nilai_kompetensi(user, student, kompetensi: Competency, rubrik, catatan="") -> StudentCompetency:
    """Simpan rubrik 1–4 untuk satu kompetensi; baris lama tetap tersimpan, yang terbaru dipakai SPK."""
    if not kelas_siswa_diampu(user, student).exists():
        raise PermissionDenied
    try:
        r = int(str(rubrik).strip())
    except ValueError:
        raise ValidationError("Rubrik harus berupa angka 1–4.") from None
    if r < 1 or r > 4:
        raise ValidationError("Rubrik harus berada pada rentang 1–4.")
    periode = periode_aktif()
    if not periode:
        raise ValidationError("Belum ada periode aktif.")
    lama = rubrik_terbaru(student).get(kompetensi.pk)
    sc = StudentCompetency.objects.create(
        student=student,
        competency=kompetensi,
        academic_year=periode,
        rubric=r,
        note=(catatan or "").strip(),
        assessed_by=user,
    )
    audit.record(
        EventType.COMPETENCY_CHANGE,
        user=user,
        entity="student_competencies",
        entity_id=sc.pk,
        before={"rubric": lama.rubric if lama else None},
        after={"rubric": r},
        detail=f"{student} · {kompetensi.name}",
    )
    return sc


# ---------------- FR-13 rekap siswa ----------------
def ringkasan_siswa(student):
    """Nilai akhir per mapel pada periode aktif dan periode sebelumnya, serta rubrik terbaru."""
    aktif = periode_aktif()
    sebelumnya = AcademicYear.objects.exclude(is_active=True).order_by("-year_label", "-semester").first()
    baris: dict[str, dict] = {}
    for m in ClassMember.objects.filter(student=student).select_related("school_class__academic_year"):
        tahun = m.school_class.academic_year
        kunci = (
            "aktif"
            if (aktif and tahun.pk == aktif.pk)
            else ("lalu" if sebelumnya and tahun.pk == sebelumnya.pk else None)
        )
        if not kunci:
            continue
        for ta in m.school_class.assignments.select_related("subject"):
            baris.setdefault(ta.subject.name, {})[kunci] = nilai_akhir(ta, student)
    rubrik = rubrik_terbaru(student)
    daftar_rubrik = [(c, rubrik.get(c.pk)) for c in Competency.objects.order_by("id")]
    return {"aktif": aktif, "lalu": sebelumnya, "mapel": dict(sorted(baris.items())), "rubrik": daftar_rubrik}


def kartu_mapel(student) -> list[dict]:
    """Mapel `student` pada periode aktif: guru, nilai tiap komponen, dan nilai akhir (BR-09, BR-12).

    Urut nilai akhir tertinggi; mapel yang belum lengkap di belakang dan nilainya tidak dianggap nol.
    """
    penugasan = list(
        TeachingAssignment.objects.filter(
            school_class__academic_year__is_active=True, school_class__members__student=student
        )
        .select_related("subject", "teacher__user")
        .prefetch_related("components")
    )
    skor = dict(
        Grade.objects.filter(student=student, component__teaching_assignment__in=penugasan).values_list(
            "component_id", "score"
        )
    )
    hasil = []
    for ta in penugasan:
        komponen = list(ta.components.all())
        lengkap = bool(komponen) and all(c.pk in skor for c in komponen)
        akhir = sum(skor[c.pk] * c.weight for c in komponen) / Decimal(100) if lengkap else None
        hasil.append(
            {
                "nama": ta.subject.name,
                "guru": ta.teacher.user.full_name or ta.teacher.user.username,
                "lengkap": lengkap,
                "akhir": akhir,
                "komponen": [
                    {"nama": c.name, "nilai": fmt(skor[c.pk]).replace(".", ",") if c.pk in skor else "–"}
                    for c in komponen
                ],
            }
        )
    return sorted(hasil, key=lambda m: (m["akhir"] is None, -(m["akhir"] or 0), m["nama"]))


# ---------------- pengumpulan massal untuk SPK (FR-20..FR-22) ----------------
def nilai_akhir_massal(tahun, student_ids, subject_ids) -> dict:
    """{(student_id, subject_id): nilai akhir | None} pada periode `tahun`; None = belum lengkap/belum ada.

    Aturan sama dengan `nilai_akhir` (BR-09): komponen tanpa nilai membuat nilai akhir kosong, bukan nol.
    """
    hasil = {(s, m): None for s in student_ids for m in subject_ids}
    kelas_siswa = dict(
        ClassMember.objects.filter(school_class__academic_year=tahun, student_id__in=student_ids).values_list(
            "student_id", "school_class_id"
        )
    )
    penugasan = list(
        TeachingAssignment.objects.filter(
            school_class_id__in=set(kelas_siswa.values()), subject_id__in=subject_ids
        ).prefetch_related("components")
    )
    peta = {(ta.school_class_id, ta.subject_id): ta for ta in penugasan}
    skor = {
        (g.student_id, g.component_id): g.score
        for g in Grade.objects.filter(
            student_id__in=student_ids, component__teaching_assignment__in=penugasan
        )
    }
    for sid, kid in kelas_siswa.items():
        for m in subject_ids:
            ta = peta.get((kid, m))
            komponen = list(ta.components.all()) if ta else []
            if komponen and all((sid, c.pk) in skor for c in komponen):
                hasil[(sid, m)] = sum(skor[(sid, c.pk)] * c.weight for c in komponen) / Decimal(100)
    return hasil


def rubrik_terbaru_massal(student_ids, competency_ids) -> dict:
    """{(student_id, competency_id): rubrik terbaru 1-4}; pasangan tanpa penilaian tidak ada di hasil."""
    hasil = {}
    baris = StudentCompetency.objects.filter(
        student_id__in=student_ids, competency_id__in=competency_ids
    ).order_by("assessed_at", "id")
    for sc in baris:
        hasil[(sc.student_id, sc.competency_id)] = sc.rubric
    return hasil
