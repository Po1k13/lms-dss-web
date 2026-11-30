from django.urls import path

from profiles import views

app_name = "profiles"

urlpatterns = [
    path("minat/", views.interest_fill, name="interest-fill"),
    path("prestasi/", views.achievement_create, name="achievement-create"),
    path("prestasi/<int:pk>/bukti/", views.achievement_evidence, name="achievement-evidence"),
    path("prestasi/verifikasi/", views.achievement_verify, name="achievement-verify"),
    path("prestasi/verifikasi/<int:pk>/", views.achievement_verify, name="achievement-verify"),
]
