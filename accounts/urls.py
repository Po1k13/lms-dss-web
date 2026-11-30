from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("masuk/", views.SessionLoginView.as_view(), name="session-login"),
    path("keluar/", views.SessionLogoutView.as_view(), name="session-logout"),
    path("pengguna/", views.user_list, name="user-list"),
    path("pengguna/baru/", views.user_create, name="user-create"),
    path("pengguna/<int:pk>/ubah/", views.user_edit, name="user-edit"),
    path("pengguna/<int:pk>/status/", views.user_deactivate, name="user-deactivate"),
    path("pengguna/<int:pk>/reset/", views.user_reset, name="user-reset"),
]
