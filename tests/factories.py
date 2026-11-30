"""Pembuat data uji sederhana (tanpa pustaka tambahan)."""

from decimal import Decimal

from academics.models import AcademicYear, ClassMember, SchoolClass, Subject, TeachingAssignment
from accounts.models import Role, Student, Teacher, User
from competitions.models import Competition
from grading.models import AssessmentComponent, Competency
from profiles.models import InterestCategory

PW = "Demo-Uji-2026!"


def make_user(username, role, full_name="", password=PW, **kw):
    return User.objects.create_user(username, password, role=role, full_name=full_name or username, **kw)


def make_admin(username="admin1"):
    return make_user(username, Role.ADMIN)


def make_teacher(username="guru1", full_name=""):
    u = make_user(username, Role.GURU, full_name)
    return u, Teacher.objects.create(user=u)


def make_student(username="siswa1", full_name=""):
    u = make_user(username, Role.SISWA, full_name)
    return u, Student.objects.create(user=u)


def make_year(label="2026/2027", semester="GANJIL", active=True):
    return AcademicYear.objects.create(year_label=label, semester=semester, is_active=active)


def make_class(year, name="X-A", level="X"):
    return SchoolClass.objects.create(academic_year=year, name=name, grade_level=level)


def make_subject(code="MAT", name="Matematika"):
    return Subject.objects.get_or_create(code=code, defaults={"name": name})[0]


def make_assignment(teacher, subject, school_class):
    return TeachingAssignment.objects.create(teacher=teacher, subject=subject, school_class=school_class)


def add_member(school_class, student):
    return ClassMember.objects.create(school_class=school_class, student=student)


def make_components(assignment, spec=(("Tugas", 20), ("UTS", 30), ("UAS", 50))):
    return [
        AssessmentComponent.objects.create(teaching_assignment=assignment, name=n, weight=Decimal(w))
        for n, w in spec
    ]


def kompetensi(n=10):
    """10 kompetensi referensi berasal dari migrasi data."""
    return list(Competency.objects.order_by("id")[:n])


def kategori(code="akademik_olimpiade"):
    """9 kategori minat/bidang berasal dari migrasi data."""
    return InterestCategory.objects.get(code=code)


def make_competition(coach, name="Olimpiade Matematika", category=None, **kw):
    data = {
        "organizer": "Dinas Pendidikan (contoh)",
        "category": category or kategori(),
        "level": 2,
        "quota": 2,
        "status": "DIBUKA",
    }
    data.update(kw)
    return Competition.objects.create(name=name, coach=coach, **data)
