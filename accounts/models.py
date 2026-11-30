"""Model akun. Custom user dibuat sebelum migrasi pertama (Desain-Database.md, tabel `users`).

Covers: FR-01, FR-03. Profil `Student` dan `Teacher` terhubung satu-satu ke akun.
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    GURU = "GURU", "Guru"
    SISWA = "SISWA", "Siswa"


class DataSource(models.TextChoices):
    SYNTHETIC = "synthetic", "Sintetis"
    MANUAL = "manual", "Manual"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, username, password=None, *, role, full_name="", **extra):
        if not username:
            raise ValueError("Username wajib diisi.")
        if role not in Role.values:
            raise ValueError(f"Role tidak dikenal: {role}")
        user = self.model(username=username, role=role, full_name=full_name, **extra)
        user.set_password(password)  # hash bawaan Django (NFR-01)
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, username):
        return self.get(**{self.model.USERNAME_FIELD: username})


class User(AbstractBaseUser):
    """Akun pengguna dengan tepat satu role (BR-01). Akun nonaktif tidak dapat login."""

    username = models.CharField("username", max_length=150, unique=True)
    full_name = models.CharField("nama lengkap", max_length=150)
    role = models.CharField("role", max_length=5, choices=Role.choices)
    is_active = models.BooleanField("aktif", default=True)
    date_joined = models.DateTimeField("tanggal bergabung", default=timezone.now)
    data_source = models.CharField(
        "sumber data", max_length=9, choices=DataSource.choices, default=DataSource.MANUAL
    )

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["full_name", "role"]

    objects = UserManager()

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(condition=Q(role__in=Role.values), name="ck_users_role"),
            models.CheckConstraint(
                condition=Q(data_source__in=DataSource.values), name="ck_users_data_source"
            ),
        ]
        indexes = [models.Index(fields=["role"], name="ix_users_role")]

    def __str__(self):
        return self.username

    @property
    def inisial(self) -> str:
        """Huruf awal nama tanpa sapaan, untuk avatar (mis. "Pak Dimas" -> "D")."""
        kata = [k for k in self.full_name.split() if k not in ("Pak", "Bu")]
        return (kata[0][0] if kata else self.username[:1]).upper()

    @property
    def is_admin_role(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_guru_role(self) -> bool:
        return self.role == Role.GURU

    @property
    def is_siswa_role(self) -> bool:
        return self.role == Role.SISWA


class Student(models.Model):
    """Profil siswa (tabel `students`). Atribut demografis sengaja tidak disimpan (BR-32)."""

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="student")
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "students"
        constraints = [
            models.CheckConstraint(
                condition=Q(data_source__in=DataSource.values), name="ck_students_data_source"
            ),
        ]

    def __str__(self):
        return self.user.full_name or self.user.username


class Teacher(models.Model):
    """Profil guru (tabel `teachers`)."""

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="teacher")
    data_source = models.CharField(max_length=9, choices=DataSource.choices, default=DataSource.MANUAL)

    class Meta:
        db_table = "teachers"
        constraints = [
            models.CheckConstraint(
                condition=Q(data_source__in=DataSource.values), name="ck_teachers_data_source"
            ),
        ]

    def __str__(self):
        return self.user.full_name or self.user.username
