"""Halaman audit log untuk Admin. Covers: FR-34, UC-19."""

from datetime import datetime, time

from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from audit.models import AuditLog, EventType
from audit.ringkasan import daftar_nama, ringkas
from config.permissions import role_required


def _tanggal(teks, akhir=False):
    try:
        d = datetime.strptime(teks, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(datetime.combine(d, time.max if akhir else time.min))


@role_required("ADMIN")
def log_list(request):
    qs = AuditLog.objects.select_related("user").order_by("-created_at", "-id")
    jenis = request.GET.get("jenis", "")
    if jenis in EventType.values:
        qs = qs.filter(event_type=jenis)
    dari, sampai = _tanggal(request.GET.get("dari")), _tanggal(request.GET.get("sampai"), akhir=True)
    if dari:
        qs = qs.filter(created_at__gte=dari)
    if sampai:
        qs = qs.filter(created_at__lte=sampai)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    nama = daftar_nama()
    for e in page:
        e.sebelum_teks, e.sesudah_teks = ringkas(e.before, nama), ringkas(e.after, nama)
        # Entri lama tidak dapat diubah; akhiran nama versi lama hanya dihilangkan saat ditampilkan.
        e.detail_tampil = e.detail.replace(" (fiktif)", "")
    ctx = {
        "page": page,
        "jenis": jenis,
        "dari": request.GET.get("dari", ""),
        "sampai": request.GET.get("sampai", ""),
        "jenis_pilihan": EventType.choices,
    }
    return render(request, "audit/log_list.html", ctx)
