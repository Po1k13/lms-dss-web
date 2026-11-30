# Panduan Deploy Online (Render)

Konfigurasinya ada di `render.yaml`: satu web service Python dan satu PostgreSQL 16, keduanya paket gratis, wilayah Singapore. Hanya untuk data sintetis.

## Langkah (dilakukan pemilik akun)

1. Buka https://render.com dan buat akun (bisa masuk dengan akun GitHub pemilik repositori).
2. Saat diminta akses GitHub, beri akses hanya ke repositori ini.
3. Di dasbor pilih **New → Blueprint**, lalu pilih repositori ini, branch `main`.
4. Render membaca `render.yaml` dan meminta nilai `DEMO_PASSWORD`. Isi dengan kata sandi baru: minimal 12 karakter, bukan nilai di `.env.example`, dan tidak dipakai di layanan lain. Aplikasi menolak menyala bila syarat ini tidak terpenuhi.
5. Pilih **Apply** dan tunggu build selesai. Alamatnya berbentuk `https://<nama-layanan>.onrender.com`.
6. Buka alamat itu, masuk dengan `admin_demo`, `guru_demo`, dan `siswa_demo`.

Setelah itu, setiap push ke `main` yang lulus CI dipasang otomatis.

Bila Render meminta kartu pembayaran atau paket berbayar, berhenti dan periksa pilihannya: semua sumber daya di `render.yaml` memakai `plan: free`.

## Batasan paket gratis

Menurut dokumentasi Render (https://render.com/docs/free, dibaca 30 November 2026):

| Batasan | Akibat |
|---|---|
| Layanan tidur setelah 15 menit tanpa pengunjung | halaman pertama sesudahnya menunggu sekitar satu menit; buka dulu sebelum demo |
| Berkas tidak disimpan permanen | **berkas bukti prestasi yang diunggah hilang** saat layanan dimulai ulang; datanya tetap ada |
| PostgreSQL gratis berakhir 30 hari setelah dibuat | catat tanggalnya; setelah masa tenggang 14 hari datanya dihapus |
| Tidak ada backup basis data | jangan simpan data yang penting |

## Pengamanan

Aktif otomatis di Render: pengalihan ke HTTPS, cookie aman, HSTS satu jam, `DEBUG=False`, `SECRET_KEY` acak.

Belum ada: pembatasan percobaan masuk. Karena alamatnya terbuka, pakai kata sandi demo yang panjang, bagikan hanya ke penguji, dan hapus layanan setelah penilaian selesai.

Kata sandi ketiga akun demo mengikuti `DEMO_PASSWORD`. Untuk menggantinya, ubah nilainya di dasbor Render (Environment) lalu deploy ulang.

## Bila gagal

Lihat tab **Logs** pada layanan, salin pesan galatnya, lalu laporkan.
