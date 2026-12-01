"""Rute tingkat proyek. Nama route tiap app mengikuti `<app>:<resource>-<aksi>` (matriks traceability SRS)."""

from django.urls import include, path

from config.views import depan
from dashboard.views import home

urlpatterns = [
    path("", depan, name="depan"),
    path("beranda/", home, name="home"),
    path("dashboard/", include("dashboard.urls")),
    path("akun/", include("accounts.urls")),
    path("akademik/", include("academics.urls")),
    path("penilaian/", include("grading.urls")),
    path("profil/", include("profiles.urls")),
    path("kompetisi/", include("competitions.urls")),
    path("rekomendasi/", include("recommendations.urls")),
    path("audit/", include("audit.urls")),
]

handler403 = "config.views.permission_denied"
handler404 = "config.views.page_not_found"
handler500 = "config.views.server_error"
