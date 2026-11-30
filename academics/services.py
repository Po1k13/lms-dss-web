"""Aturan bisnis data akademik. Covers: FR-06, FR-07, BR-05, BR-06."""

from django.core.exceptions import ValidationError
from django.db import transaction

from academics.models import AcademicYear, ClassMember, SchoolClass, TeachingAssignment
from accounts.models import Student


def periode_aktif():
    return AcademicYear.objects.filter(is_active=True).first()


@transaction.atomic
def aktifkan_periode(periode: AcademicYear) -> AcademicYear:
    """Jadikan satu-satunya periode aktif; periode aktif sebelumnya dinonaktifkan (BR-05)."""
    AcademicYear.objects.filter(is_active=True).exclude(pk=periode.pk).update(is_active=False)
    periode.is_active = True
    periode.save(update_fields=["is_active"])
    return periode


def nonaktifkan_periode(periode: AcademicYear):
    """Menonaktifkan periode aktif tanpa pengganti ditolak; harus tepat satu periode aktif."""
    if periode.is_active:
        raise ValidationError(
            "Harus ada tepat satu periode aktif. Aktifkan periode lain untuk menggantikannya."
        )
    return periode


def kelas_diampu(guru_user):
    """Penugasan guru pada periode aktif (BR-06)."""
    return TeachingAssignment.objects.filter(
        teacher__user=guru_user, school_class__academic_year__is_active=True
    ).select_related("subject", "school_class")


def guru_mengampu_kelas(guru_user, school_class) -> bool:
    return TeachingAssignment.objects.filter(teacher__user=guru_user, school_class=school_class).exists()


def siswa_anggota_kelas(student, school_class) -> bool:
    return ClassMember.objects.filter(student=student, school_class=school_class).exists()


def tambah_anggota(school_class: SchoolClass, student) -> ClassMember:
    obj, dibuat = ClassMember.objects.get_or_create(school_class=school_class, student=student)
    if not dibuat:
        raise ValidationError("Siswa sudah menjadi anggota kelas ini.")
    return obj


def siswa_diampu_guru(guru_user, student) -> bool:
    """True bila siswa anggota kelas periode aktif yang diampu guru (BR-06)."""
    return ClassMember.objects.filter(
        student=student,
        school_class__academic_year__is_active=True,
        school_class__assignments__teacher__user=guru_user,
    ).exists()


def siswa_diampu_qs(guru_user):
    """Queryset Student pada kelas periode aktif yang diampu guru."""
    return Student.objects.filter(
        memberships__school_class__academic_year__is_active=True,
        memberships__school_class__assignments__teacher__user=guru_user,
    ).distinct()


def populasi_aktif():
    """(periode aktif, [(siswa, jenjang, nama kelas)]) semua anggota kelas periode aktif (TM-08)."""
    tahun = periode_aktif()
    if tahun is None:
        return None, []
    anggota = (
        ClassMember.objects.filter(school_class__academic_year=tahun)
        .select_related("student__user", "school_class")
        .order_by("school_class__name", "student__user__full_name")
    )
    return tahun, [(m.student, m.school_class.grade_level, m.school_class.name) for m in anggota]
