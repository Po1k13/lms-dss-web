"""Penanganan error terpusat. Covers: FR-02, BR-02 — 403 + audit log ACCESS_DENIED."""

from django.shortcuts import redirect, render

from audit import services as audit
from audit.models import EventType


def page_not_found(request, exception=None):
    """Halaman 404 bertema; tidak dicatat sebagai akses ditolak."""
    return render(request, "errors/404.html", status=404)


def server_error(request):
    """Halaman 500 mandiri (tanpa menu) agar tetap tampil walau konteks aplikasi bermasalah."""
    return render(request, "errors/500.html", status=500)


def permission_denied(request, exception=None):
    match = getattr(request, "resolver_match", None)
    route = match.view_name if match and match.view_name else request.path
    audit.record(
        EventType.ACCESS_DENIED,
        user=getattr(request, "user", None),
        entity=route[:50],
        detail=f"{request.method} {request.path}",
    )
    return render(request, "errors/403.html", status=403)


def depan(request):
    """Halaman depan untuk pengunjung; pengguna yang sudah masuk diarahkan ke dashboard-nya."""
    if request.user.is_authenticated:
        return redirect("home")
    bobot = [
        ("c1", "Nilai mapel", 35),
        ("c2", "Kompetensi", 30),
        ("c3", "Minat bidang", 20),
        ("c4", "Prestasi terverifikasi", 15),
    ]
    return render(request, "depan.html", {"bobot": bobot})
