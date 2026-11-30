"""View minat dan prestasi. Covers: FR-14..FR-16, UC-09..UC-11."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.models import Role
from config.permissions import role_required
from profiles import services
from profiles.models import Achievement, AchievementStatus


def _siswa(request):
    """Siswa diambil dari akun yang login, bukan dari parameter URL (BR-12, NFR-03)."""
    student = getattr(request.user, "student", None)
    if student is None:
        raise PermissionDenied
    return student


# ---------------- FR-14 ----------------
@role_required(Role.SISWA)
def interest_fill(request):
    student = _siswa(request)
    kategori = services.daftar_kategori()
    terbaru = services.minat_terbaru(student)
    nilai = dict(terbaru[1]) if terbaru else {}
    galat = {}
    if request.method == "POST":
        jawaban = {k.pk: request.POST.get(f"m_{k.pk}", "") for k in kategori}
        try:
            versi = services.simpan_minat(student, jawaban)
        except ValidationError as exc:
            galat = exc.message_dict
            nilai = {pk: v for pk, v in jawaban.items() if str(v).isdigit()}
            messages.error(
                request, "Masih ada kategori yang belum diisi atau tidak valid. Periksa isian Anda."
            )
        else:
            messages.success(request, f"Kuesioner tersimpan sebagai versi {versi}.")
            return redirect("profiles:interest-fill")
    baris = [
        {
            "kategori": k,
            "nama": f"m_{k.pk}",
            "nilai": int(nilai[k.pk]) if k.pk in nilai else None,
            "galat": (galat.get(str(k.pk)) or [None])[0],
        }
        for k in kategori
    ]
    return render(
        request,
        "profiles/interest_form.html",
        {
            "baris": baris,
            "terbaru": terbaru,
            "skor": range(1, 6),
            "galat_umum": (galat.get("__all__") or [None])[0],
        },
    )


# ---------------- FR-15 ----------------
@role_required(Role.SISWA)
def achievement_create(request):
    student = _siswa(request)
    galat, isian = {}, {}
    if request.method == "POST":
        isian = request.POST.dict()
        try:
            services.ajukan_prestasi(student, isian, request.FILES.get("evidence_file"))
        except ValidationError as exc:
            galat = {k: v[0] for k, v in exc.message_dict.items()}
            messages.error(request, "Prestasi belum tersimpan. Periksa isian yang ditandai.")
        else:
            messages.success(request, "Prestasi berhasil diajukan dan menunggu verifikasi.")
            return redirect("profiles:achievement-create")
    return render(
        request,
        "profiles/achievement_form.html",
        {
            "daftar": services.daftar_prestasi(student),
            "kategori": services.daftar_kategori(),
            "tingkat": services.TINGKAT,
            "galat": galat,
            "isian": isian,
        },
    )


@role_required(Role.SISWA, Role.GURU)
def achievement_evidence(request, pk):
    """Unduh berkas bukti hanya untuk pemilik atau guru kelas terkait; selain itu 403."""
    ach = get_object_or_404(Achievement.objects.select_related("student__user"), pk=pk)
    if not services.bisa_lihat_bukti(request.user, ach):
        raise PermissionDenied
    if not ach.evidence_file:
        raise Http404("Tidak ada berkas bukti.")
    try:
        return FileResponse(ach.evidence_file.open("rb"), as_attachment=False)
    except FileNotFoundError as exc:
        raise Http404("Berkas bukti tidak ditemukan.") from exc


# ---------------- FR-16 ----------------
@role_required(Role.GURU)
def achievement_verify(request, pk=None):
    if pk is not None:
        services.prestasi_guru_atau_403(request.user, pk)  # IDOR: di luar kelas diampu -> 403 + audit
    if request.method == "POST":
        if pk is None:
            raise Http404
        try:
            ach = services.putuskan_prestasi(
                request.user, pk, request.POST.get("aksi", ""), request.POST.get("catatan", "")
            )
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            if ach.status == AchievementStatus.TERVERIFIKASI:
                messages.success(request, "Prestasi diverifikasi dan dapat dipakai SPK.")
            else:
                messages.success(request, "Prestasi ditolak dengan catatan.")
        return redirect(reverse("profiles:achievement-verify"))
    menunggu = services.prestasi_untuk_guru(request.user, AchievementStatus.MENUNGGU)
    selesai = services.prestasi_untuk_guru(request.user).exclude(status=AchievementStatus.MENUNGGU)
    return render(
        request,
        "profiles/achievement_verify.html",
        {"menunggu": menunggu, "selesai": selesai.order_by("-verified_at")[:50]},
    )
