from django.urls import path

from competitions import views

app_name = "competitions"

urlpatterns = [
    path("", views.competition_edit, name="competition-edit"),
    path("baru/", views.competition_create, name="competition-create"),
    path("<int:pk>/", views.competition_edit, name="competition-edit"),
    path("<int:pk>/syarat/", views.requirement_edit, name="requirement-edit"),
    path("<int:pk>/kriteria/", views.criteria_edit, name="criteria-edit"),
]
