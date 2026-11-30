"""View akun. Covers: FR-01, FR-02, FR-03, UC-01, UC-02."""

from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts import services
from accounts.forms import AkunBaruForm, AkunUbahForm, LoginForm, ResetPasswordForm
from accounts.models import Role, User
from config.permissions import role_required


class SessionLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class SessionLogoutView(LogoutView):
    """Keluar lewat POST (Django 5)."""


def _pesan_validasi(form, exc: ValidationError):
    if hasattr(exc, "error_dict"):
        for field, errs in exc.message_dict.items():
            for e in errs:
                form.add_error(field if field in form.fields else None, e)
    else:
        for e in exc.messages:
            form.add_error("password" if "password" in form.fields else None, e)


@role_required(Role.ADMIN)
def user_list(request):
    qs = User.objects.exclude(role=Role.ADMIN).order_by("role", "username")
    role = request.GET.get("role", "")
    if role in (Role.GURU, Role.SISWA):
        qs = qs.filter(role=role)
    return render(request, "accounts/user_list.html", {"users": qs, "role": role})


@role_required(Role.ADMIN)
def user_create(request):
    form = AkunBaruForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.buat_akun(**form.cleaned_data)
        except ValidationError as exc:
            _pesan_validasi(form, exc)
        else:
            messages.success(request, "Akun berhasil disimpan.")
            return redirect("accounts:user-list")
    return render(request, "accounts/user_form.html", {"form": form, "judul": "Tambah akun"})


@role_required(Role.ADMIN)
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.role == Role.ADMIN:
        raise PermissionDenied
    form = AkunUbahForm(request.POST or None, initial={"full_name": user.full_name})
    if request.method == "POST" and form.is_valid():
        services.ubah_akun(user, form.cleaned_data["full_name"])
        messages.success(request, "Akun berhasil diperbarui.")
        return redirect("accounts:user-list")
    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "judul": f"Ubah akun {user.username}", "akun": user},
    )


@role_required(Role.ADMIN)
@require_POST
def user_deactivate(request, pk):
    user = get_object_or_404(User, pk=pk)
    aktif = request.POST.get("aktif") == "1"
    try:
        services.ubah_status(user, aktif, request.user)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, "Akun diaktifkan." if aktif else "Akun dinonaktifkan.")
    return redirect("accounts:user-list")


@role_required(Role.ADMIN)
def user_reset(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.role == Role.ADMIN:
        raise PermissionDenied
    form = ResetPasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.reset_password(user, form.cleaned_data["password"])
        except ValidationError as exc:
            _pesan_validasi(form, exc)
        else:
            messages.success(request, "Kata sandi berhasil direset.")
            return redirect("accounts:user-list")
    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "judul": f"Reset kata sandi {user.username}", "akun": user},
    )
