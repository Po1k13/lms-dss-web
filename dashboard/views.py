"""Dashboard per role. Covers: FR-30, FR-31, FR-32, UC-17; FR-01 (login diarahkan sesuai role)."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.models import Role
from config.permissions import role_required
from dashboard import services

_TUJUAN = {
    Role.ADMIN: "dashboard:admin-view",
    Role.GURU: "dashboard:teacher-view",
    Role.SISWA: "dashboard:student-view",
}


@login_required
def home(request):
    """Beranda: arahkan ke dashboard sesuai role (TC-001)."""
    return redirect(_TUJUAN[request.user.role])


def _tambah_url(daftar):
    for item in daftar:
        item["url"] = reverse(item["url_nama"], args=item.get("args", [])) + item.get("query", "")
    return daftar


@role_required(Role.ADMIN)
def admin_view(request):
    data = services.ringkasan_admin()
    _tambah_url(data["perlu_tindakan"])
    grafik = {
        "minat": {
            "labels": [m["nama"] for m in data["minat"]],
            "data": [m["jumlah"] for m in data["minat"]],
        },
        "validasi": {
            "labels": [b["c"].name for b in data["per_kompetisi"] if b["validasi"]],
            "seri": [
                {
                    "label": label,
                    "data": [b["validasi"][kode] for b in data["per_kompetisi"] if b["validasi"]],
                }
                for kode, label in services.URUT_STATUS_VALIDASI
            ],
        },
    }
    return render(request, "dashboard/admin.html", {"d": data, "grafik": grafik})


@role_required(Role.GURU)
def teacher_view(request):
    data = services.ringkasan_guru(request.user)
    _tambah_url(data["perlu_tindakan"])
    grafik = {
        nama_kelas: {
            "labels": [b["nama"] for b in baris if b["rata"] is not None],
            "data": [b["rata"] for b in baris if b["rata"] is not None],
        }
        for nama_kelas, baris in data["grafik_kompetensi"].items()
    }
    return render(
        request,
        "dashboard/teacher.html",
        {"d": data, "grafik": grafik, "kelas_pertama": data["kelas"][0].name if data["kelas"] else ""},
    )


@role_required(Role.SISWA)
def student_view(request):
    """Siswa diambil dari akun yang login, bukan dari URL (BR-12, NFR-03)."""
    student = getattr(request.user, "student", None)
    if student is None:
        raise PermissionDenied
    data = services.ringkasan_siswa_dashboard(student)
    _tambah_url(data["perlu_tindakan"])
    grafik = {
        "nilai": {"labels": list(data["nilai_aktif"]), "data": list(data["nilai_aktif"].values())},
        "radar": {
            "labels": [n for n, r in data["rubrik"]],
            "data": [r for _, r in data["rubrik"]],  # None = belum dinilai (celah di radar, bukan nol)
        },
    }
    return render(request, "dashboard/student.html", {"d": data, "grafik": grafik})
