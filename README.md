# Nimbang (LMS-DSS)

**Kenapa dia yang terpilih?** Nimbang adalah aplikasi web yang membantu guru pembina memilih kandidat kompetisi siswa. Data akademik, kompetensi, minat, dan prestasi siswa dicatat di satu tempat, lalu sistem menyusun peringkat kandidat beserta alasannya. **Keputusan tetap di guru.**

Metodenya SPK berbasis aturan dan pembobotan kriteria (Simple Additive Weighting) yang dapat dijelaskan, bukan machine learning. Semua data yang disertakan bersifat **sintetis**.

Demo: https://lmss.pythonanywhere.com (kata sandi diberikan tim).

![Halaman depan](docs/tampilan/halaman-depan.png)

![Dashboard siswa](docs/tampilan/dashboard-siswa.png)

![Dashboard guru](docs/tampilan/dashboard-guru.png)

| Peringkat kandidat | Hasil untuk siswa |
|---|---|
| ![Peringkat](docs/tampilan/peringkat.png) | ![Hasil siswa](docs/tampilan/hasil-siswa.png) |

## Fitur

| Peran | Yang bisa dilakukan |
|---|---|
| Admin | kelola pengguna, data akademik, kompetisi, syarat dan bobot; dashboard; audit log |
| Guru | komponen dan input nilai, penilaian kompetensi, verifikasi prestasi |
| Guru pembina | jalankan rekomendasi, tinjau alasan, setujui atau tolak kandidat |
| Siswa | lihat nilai dan kompetensi, isi minat, ajukan prestasi, lihat lomba yang dibuka, agenda, dan hasil rekomendasi |

Cara kerja rekomendasi: (1) filter syarat wajib, (2) skor SAW dari nilai mapel, kompetensi, minat, dan prestasi terverifikasi. Data kosong tidak dianggap nol; kandidat dengan kelengkapan di bawah 70% tidak diperingkat.

## Menjalankan

Perlu Python 3.12 (3.10–3.13 telah dicoba) dan Git.

```bash
git clone https://github.com/Po1k13/lms-dss-web.git
cd lms-dss-web
python tools/bootstrap_local.py
```

Buka http://localhost:8000. Skrip membuat venv, memasang paket, menyalin `.env.example` menjadi `.env`, lalu menyiapkan SQLite dan data demo.

Dengan Docker (PostgreSQL 16; belum diuji di komputer pengembang):

```bash
cp .env.example .env
docker compose up --build
```

### Akun demo

`admin_demo`, `guru_demo`, dan `siswa_demo`. Kata sandi lokal adalah nilai `DEMO_PASSWORD` di `.env`. Mengulang dari data awal: `python manage.py seed_demo --seed 42 --reset`.

Tidak bisa masuk? Pakai alamat `http://localhost:8000`, pastikan username memakai garis bawah, lalu jalankan `python manage.py seed_demo --seed 42`.

## Deploy

- [PythonAnywhere](docs/Panduan-Deploy-PythonAnywhere.md) (gratis)
- [Render](docs/Panduan-Deploy.md) (Blueprint meminta kartu kredit)

Saat online, aplikasi menolak kata sandi demo yang lemah atau sama dengan `.env.example`. Belum ada pembatasan percobaan masuk, jadi pakai untuk demo, bukan produksi.

## Teknologi

Django 5.2, Bootstrap 5, Chart.js, WhiteNoise, SQLite atau PostgreSQL 16, pytest, Ruff, GitHub Actions.

## Struktur

| Jalur | Isi |
|---|---|
| `config/` | pengaturan, rute, menu, hak akses |
| `accounts/`, `academics/`, `grading/`, `profiles/`, `competitions/`, `recommendations/`, `dashboard/`, `notifications/`, `audit/` | sembilan app Django |
| `recommendations/engine.py` | mesin SPK (fungsi murni, tanpa basis data) |
| `templates/`, `static/` | tampilan |
| `tests/` | tes otomatis |
| `tools/`, `scripts/` | skrip pasang, backup, pemeriksaan, deploy |
| `docs/traceability.csv`, `docs/oracle-saw.xlsx` | dipakai oleh tes: keterlacakan kebutuhan dan perhitungan acuan |

## Pengembangan

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest --cov
python tools/trace_check.py
```

Yang belum dibangun: ubah profil sendiri, impor CSV akun, bandingkan kandidat, ekspor Excel, dan notifikasi.

Tugas mata kuliah Rekayasa Perangkat Lunak, S2 Ilmu Komputer, FILKOM Universitas Brawijaya.
