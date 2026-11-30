"""Model data akademik. Covers: FR-06, FR-07 (tabel academic_years, classes, subjects,
teaching_assignments, class_members; Desain-Database.md Bab 3)."""

from django.db import models
from django.db.models import Q


class Semester(models.TextChoices):
    GANJIL = "GANJIL", "Ganjil"
    GENAP = "GENAP", "Genap"


class GradeLevel(models.TextChoices):
    X = "X", "X"
    XI = "XI", "XI"
    XII = "XII", "XII"


class AcademicYear(models.Model):
    year_label = models.CharField("tahun ajaran", max_length=9)
    semester = models.CharField(max_length=6, choices=Semester.choices)
    is_active = models.BooleanField("aktif", default=False)

    class Meta:
        db_table = "academic_years"
        constraints = [
            models.UniqueConstraint(fields=["year_label", "semester"], name="uq_academic_years_period"),
            # tepat satu periode aktif: paling banyak satu di database (BR-05)
            models.UniqueConstraint(
                fields=["is_active"], condition=Q(is_active=True), name="uq_academic_years_one_active"
            ),
            models.CheckConstraint(
                condition=Q(semester__in=Semester.values), name="ck_academic_years_semester"
            ),
        ]

    def __str__(self):
        return f"{self.year_label} {self.get_semester_display()}"


class SchoolClass(models.Model):
    """Kelas (tabel `classes`); dinamai SchoolClass karena `Class` membingungkan (TM-27)."""

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="classes")
    name = models.CharField(max_length=50)
    grade_level = models.CharField(max_length=3, choices=GradeLevel.choices)

    class Meta:
        db_table = "classes"
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "name"], name="uq_classes_year_name"),
            models.CheckConstraint(
                condition=Q(grade_level__in=GradeLevel.values), name="ck_classes_grade_level"
            ),
        ]

    def __str__(self):
        return self.name


class Subject(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = "subjects"

    def __str__(self):
        return self.name


class TeachingAssignment(models.Model):
    teacher = models.ForeignKey("accounts.Teacher", on_delete=models.PROTECT, related_name="assignments")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="assignments")
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="assignments", db_column="class_id"
    )

    class Meta:
        db_table = "teaching_assignments"
        constraints = [
            models.UniqueConstraint(fields=["school_class", "subject"], name="uq_ta_class_subject"),
        ]
        indexes = [models.Index(fields=["teacher"], name="ix_ta_teacher")]

    def __str__(self):
        return f"{self.subject} · {self.school_class}"


class ClassMember(models.Model):
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="members", db_column="class_id"
    )
    student = models.ForeignKey("accounts.Student", on_delete=models.PROTECT, related_name="memberships")

    class Meta:
        db_table = "class_members"
        constraints = [
            models.UniqueConstraint(fields=["school_class", "student"], name="uq_class_members"),
        ]
        indexes = [models.Index(fields=["student"], name="ix_class_members_student")]

    def __str__(self):
        return f"{self.student} di {self.school_class}"
