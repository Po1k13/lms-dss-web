from django.urls import path

from academics import views

app_name = "academics"

urlpatterns = [
    path("", views.year_list, name="year-list"),
    path("kelas-saya/", views.class_list, name="class-list"),
    path("periode/baru/", views.year_create, name="year-create"),
    path("periode/<int:pk>/aktif/", views.year_activate, name="year-activate"),
    path("kelas/baru/", views.class_create, name="class-create"),
    path("mapel/baru/", views.subject_create, name="subject-create"),
    path("pengampu/baru/", views.assignment_create, name="assignment-create"),
    path("anggota/tambah/", views.member_add, name="member-add"),
]
