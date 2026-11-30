"""Data referensi: 10 kompetensi (Keputusan-Proyek.md §4.1)."""

from django.db import migrations

KOMPETENSI = [
    ("matematika_logika", "Matematika & logika"),
    ("sains", "Sains"),
    ("pemrograman_teknologi", "Pemrograman & teknologi"),
    ("bahasa", "Bahasa"),
    ("desain_kreativitas", "Desain & kreativitas"),
    ("penelitian_penulisan", "Penelitian & penulisan ilmiah"),
    ("komunikasi", "Komunikasi"),
    ("kerja_sama_tim", "Kerja sama tim"),
    ("pemecahan_masalah", "Pemecahan masalah"),
    ("kepemimpinan", "Kepemimpinan"),
]


def isi(apps, schema_editor):
    Competency = apps.get_model("grading", "Competency")
    for code, name in KOMPETENSI:
        Competency.objects.get_or_create(code=code, defaults={"name": name})


def hapus(apps, schema_editor):
    apps.get_model("grading", "Competency").objects.filter(code__in=[c for c, _ in KOMPETENSI]).delete()


class Migration(migrations.Migration):
    dependencies = [("grading", "0001_initial")]
    operations = [migrations.RunPython(isi, hapus)]
