"""Data referensi: 9 kategori minat = bidang kompetisi (Keputusan-Proyek.md §4.1)."""

from django.db import migrations

KATEGORI = [
    ("akademik_olimpiade", "Akademik & olimpiade"),
    ("sains_penelitian", "Sains & penelitian"),
    ("teknologi_pemrograman", "Teknologi & pemrograman"),
    ("robotika_rekayasa", "Robotika & rekayasa"),
    ("seni_desain", "Seni & desain"),
    ("bahasa_debat", "Bahasa & debat"),
    ("olahraga", "Olahraga"),
    ("kewirausahaan", "Kewirausahaan"),
    ("karya_tulis_inovasi", "Karya tulis & inovasi"),
]


def isi(apps, schema_editor):
    InterestCategory = apps.get_model("profiles", "InterestCategory")
    for code, name in KATEGORI:
        InterestCategory.objects.get_or_create(code=code, defaults={"name": name})


def hapus(apps, schema_editor):
    apps.get_model("profiles", "InterestCategory").objects.filter(code__in=[c for c, _ in KATEGORI]).delete()


class Migration(migrations.Migration):
    dependencies = [("profiles", "0001_minat_prestasi")]
    operations = [migrations.RunPython(isi, hapus)]
