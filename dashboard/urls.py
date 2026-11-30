from django.urls import path

from dashboard import views

app_name = "dashboard"

urlpatterns = [
    path("admin/", views.admin_view, name="admin-view"),
    path("guru/", views.teacher_view, name="teacher-view"),
    path("siswa/", views.student_view, name="student-view"),
]
