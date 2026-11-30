"""Struktur menu sidebar per role (hanya fitur MVP; Should diberi tag).

Format butir: (label, nama route, tag). Menu datar; submenu menjadi tab di layar (Desain-UI-UX.md Bab 2).
Route yang belum ada (paket kode berikutnya) akan tampil nonaktif.
"""

MENU = {
    "ADMIN": [
        ("", [("Dashboard", "home", "")]),
        (
            "Kelola",
            [
                ("Pengguna", "accounts:user-list", ""),
                ("Akademik", "academics:year-list", ""),
                ("Kompetisi", "competitions:competition-edit", ""),
            ],
        ),
        (
            "Pantau",
            [
                ("Rekomendasi (baca)", "recommendations:candidate-list", ""),
                ("Audit Log", "audit:log-list", ""),
                ("Notifikasi", "notifications:notification-list", "Should"),
            ],
        ),
    ],
    "GURU": [
        ("", [("Dashboard", "home", "")]),
        (
            "Mengajar",
            [
                ("Kelas Saya", "academics:class-list", ""),
                ("Penilaian", "grading:grade-input", ""),
                ("Kompetensi Siswa", "grading:competency-assess", ""),
                ("Verifikasi Prestasi", "profiles:achievement-verify", ""),
            ],
        ),
        (
            "Pembina kompetisi",
            [
                ("Jalankan Rekomendasi", "recommendations:run-create", ""),
                ("Peringkat dan Validasi", "recommendations:candidate-list", ""),
            ],
        ),
        ("Lainnya", [("Notifikasi", "notifications:notification-list", "Should")]),
    ],
    "SISWA": [
        ("", [("Dashboard", "home", "")]),
        (
            "Belajar",
            [
                ("Nilai dan Kompetensi", "grading:student-summary", ""),
                ("Kuesioner Minat", "profiles:interest-fill", ""),
                ("Prestasi Saya", "profiles:achievement-create", ""),
            ],
        ),
        ("Kompetisi", [("Rekomendasi Saya", "recommendations:result-view", "")]),
        ("Lainnya", [("Notifikasi", "notifications:notification-list", "Should")]),
    ],
}
