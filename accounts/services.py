"""Aturan bisnis akun. Covers: FR-03, UC-02, BR-01, BR-03."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import DataSource, Role, Student, Teacher, User

ROLE_DAPAT_DIBUAT = (Role.GURU, Role.SISWA)


@transaction.atomic
def buat_akun(username, full_name, role, password, data_source=DataSource.MANUAL) -> User:
    """Buat akun guru atau siswa beserta profilnya. Username unik; kata sandi lolos validator (BR-03)."""
    username = (username or "").strip()
    if not username:
        raise ValidationError({"username": "Username wajib diisi."})
    if User.objects.filter(username__iexact=username).exists():
        raise ValidationError({"username": "Username sudah dipakai. Gunakan username lain."})
    if role not in ROLE_DAPAT_DIBUAT:
        raise ValidationError({"role": "Role hanya boleh Guru atau Siswa."})
    user = User(username=username, full_name=full_name.strip(), role=role, data_source=data_source)
    validate_password(password, user)
    user.set_password(password)
    user.save()
    profil = Teacher if role == Role.GURU else Student
    profil.objects.create(user=user, data_source=data_source)
    return user


def ubah_akun(user: User, full_name: str) -> User:
    user.full_name = full_name.strip()
    user.save(update_fields=["full_name"])
    return user


def ubah_status(user: User, aktif: bool, oleh: User) -> User:
    """Aktifkan atau nonaktifkan akun. Admin tidak boleh menonaktifkan akunnya sendiri."""
    if not aktif and user.pk == oleh.pk:
        raise ValidationError("Anda tidak dapat menonaktifkan akun Anda sendiri.")
    user.is_active = aktif
    user.save(update_fields=["is_active"])
    return user


def reset_password(user: User, password_baru: str) -> User:
    """Kata sandi lama tidak berlaku setelah reset (FR-03)."""
    validate_password(password_baru, user)
    user.set_password(password_baru)
    user.save(update_fields=["password"])
    return user
