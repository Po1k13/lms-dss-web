from django.urls import path

from grading import views

app_name = "grading"

urlpatterns = [
    path("komponen/", views.component_edit, name="component-edit"),
    path("nilai/", views.grade_input, name="grade-input"),
    path("nilai/rekap/", views.final_view, name="final-view"),
    path("nilai/riwayat/", views.grade_history, name="grade-history"),
    path("kompetensi/", views.competency_assess, name="competency-assess"),
    path("saya/", views.student_summary, name="student-summary"),
    path("saya/<int:student_id>/", views.student_summary, name="student-summary"),
]
