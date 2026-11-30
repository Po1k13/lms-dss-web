"""Perintah `python manage.py seed_demo --seed 42`: data uji sintetis yang deterministik.

Paket 5.1: akun demo, periode, kelas, mapel, guru, ±90 siswa, komponen, nilai, dan rubrik kompetensi.
Paket 5.2: minat (versi bertanggal) dan prestasi. Paket 5.3: 4 kompetisi dengan pembina, syarat, bobot.
Semua baris berlabel `data_source = synthetic`.
Kata sandi akun demo dibaca dari DEMO_PASSWORD (.env.example); siswa lain tidak memiliki kata sandi.
"""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from dotenv import dotenv_values

from academics.models import AcademicYear
from dashboard import seeding


def _sandi_contoh() -> str:
    """Nilai DEMO_PASSWORD pada .env.example; diketahui siapa pun yang membaca repositori."""
    return dotenv_values(settings.BASE_DIR / ".env.example").get("DEMO_PASSWORD") or ""


class Command(BaseCommand):
    help = "Mengisi basis data dengan data uji sintetis yang deterministik (Keputusan-Proyek.md §7)."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42, help="seed pengacak (bawaan 42)")
        parser.add_argument(
            "--reset", action="store_true", help="hapus data sintetis domain sebelum mengisi ulang"
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        password = os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError(
                "DEMO_PASSWORD belum diatur. Salin .env.example menjadi .env lalu jalankan lagi."
            )
        if settings.ONLINE and (len(password) < 12 or password == _sandi_contoh()):
            raise CommandError(
                "Aplikasi online: DEMO_PASSWORD harus minimal 12 karakter dan bukan nilai pada .env.example."
            )
        if opts["reset"]:
            seeding.reset_domain()
            self.stdout.write(
                "Data sintetis domain lama dihapus (akun demo dengan jejak audit dipertahankan)."
            )
        sudah_ada = AcademicYear.objects.filter(
            year_label=seeding.PERIODE_AKTIF[0], semester=seeding.PERIODE_AKTIF[1]
        ).exists()
        if sudah_ada:
            self.stdout.write("Data sintetis sudah ada; gunakan --reset untuk mengisi ulang.")
            r = seeding.rapikan_nama()
            if r:
                self.stdout.write(f"{r} nama akun dirapikan.")
            n = seeding.sinkron_akun_demo(password)
            if n:
                self.stdout.write(
                    self.style.WARNING(f"Kata sandi {n} akun demo disamakan dengan DEMO_PASSWORD pada .env.")
                )
            k = seeding.seed_kompetisi()
            if k.kompetisi:
                self.stdout.write(self.style.SUCCESS(f"{k.kompetisi} kompetisi ditambahkan."))
            p = seeding.seed_profil(opts["seed"])
            if p.minat:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Minat dan prestasi ditambahkan: {p.minat} minat, {p.prestasi} prestasi."
                    )
                )
            return
        h = seeding.seed_domain(opts["seed"], password)
        seeding.sinkron_akun_demo(password)
        p = seeding.seed_profil(opts["seed"])
        h.minat, h.prestasi = p.minat, p.prestasi
        h.kompetisi = seeding.seed_kompetisi().kompetisi
        self.stdout.write(
            self.style.SUCCESS(
                f"seed_demo selesai (seed={opts['seed']}): {h.akun_baru} akun, {h.guru} guru, "
                f"{h.siswa} siswa, "
                f"{h.nilai} nilai, {h.rubrik} rubrik, {h.minat} minat, {h.prestasi} prestasi, "
                f"{h.kompetisi} kompetisi."
            )
        )
