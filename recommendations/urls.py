from django.urls import path

from recommendations import views

app_name = "recommendations"

urlpatterns = [
    path("jalankan/", views.run_create, name="run-create"),
    path("kandidat/", views.candidate_list, name="candidate-list"),
    path("kandidat/<int:pk>/", views.candidate_detail, name="candidate-detail"),
    path("kandidat/<int:pk>/validasi/", views.review_create, name="review-create"),
    path("riwayat/", views.run_history, name="run-history"),
    path("saya/", views.result_view, name="result-view"),
    path("saya/<int:student_id>/", views.result_view, name="result-view"),
]
