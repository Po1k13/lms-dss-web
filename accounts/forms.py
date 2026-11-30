from django import forms
from django.contrib.auth.forms import AuthenticationForm

from accounts.models import Role

PESAN_UMUM = (
    "Username atau kata sandi tidak sesuai, atau akun tidak aktif. Periksa kembali atau hubungi Admin."
)


class LoginForm(AuthenticationForm):
    """Formulir masuk dengan pesan galat umum (tidak menyebut bidang mana yang salah)."""

    error_messages = {"invalid_login": PESAN_UMUM, "inactive": PESAN_UMUM}
    username = forms.CharField(
        label="Username",
        widget=forms.TextInput(
            attrs={"class": "form-control", "autocomplete": "username", "autofocus": True}
        ),
    )
    password = forms.CharField(
        label="Kata sandi",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "current-password"}),
    )


class AkunBaruForm(forms.Form):
    username = forms.CharField(
        label="Username", max_length=150, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    full_name = forms.CharField(
        label="Nama lengkap", max_length=150, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    role = forms.ChoiceField(
        label="Role",
        choices=[(Role.GURU, "Guru"), (Role.SISWA, "Siswa")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    password = forms.CharField(
        label="Kata sandi awal",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
        help_text="Harus memenuhi validator kata sandi sistem; pengguna dapat menggantinya sendiri.",
    )


class AkunUbahForm(forms.Form):
    full_name = forms.CharField(
        label="Nama lengkap", max_length=150, widget=forms.TextInput(attrs={"class": "form-control"})
    )


class ResetPasswordForm(forms.Form):
    password = forms.CharField(
        label="Kata sandi baru",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )
