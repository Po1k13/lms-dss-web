# Panduan Deploy Online (PythonAnywhere, paket gratis)

Alamat hasilnya `https://<username>.pythonanywhere.com`, basis data SQLite, data sintetis. Akun dibuat dan kata sandi diisi oleh pemilik; jangan dikirim ke siapa pun.


## Langkah

1. **Daftar** di https://www.pythonanywhere.com/registration/register/beginner/ (paket Beginner, gratis). Username menjadi bagian alamat.
2. Buka tab **Consoles → Bash**.
3. **Ambil kode:**

   ```bash
   git clone https://github.com/Po1k13/lms-dss-web.git ~/lms-dss
   ```

4. **Buat web app.** Tab **Web → Add a new web app → Manual configuration** (bukan pilihan "Django") → **Python 3.13**.
5. **Pasang.** Kembali ke konsol Bash:

   ```bash
   cd ~/lms-dss && python3.13 tools/pasang_pythonanywhere.py
   ```

   Skrip menanyakan kata sandi baru untuk akun demo (minimal 12 karakter; huruf, angka, dan tanda `-`; tidak tampil saat diketik). Proses memasang paket dan data bisa beberapa menit.

   Bila `python3.13` tidak ada, pakai `python3.12`, `python3.11`, atau `python3.10`, dan pilih versi yang sama pada langkah 4.
6. **Atur di tab Web:**
   - *Virtualenv*: `/home/<username>/lms-dss/.venv`
   - *Force HTTPS*: aktifkan
   - klik **Reload**
7. Buka alamatnya dan masuk dengan `admin_demo`, `guru_demo`, `siswa_demo`.

## Batasan paket gratis

| Batasan | Akibat |
|---|---|
| Web app berhenti setelah satu bulan | login dan perpanjang di tab Web sebelum jatuh tempo |
| Satu web app, satu pekerja | hanya untuk demo dan pengujian, bukan banyak pengguna serentak |
| Disk 512 MB | cukup untuk aplikasi; jangan unggah berkas besar |
| 100 detik CPU per hari untuk konsol | bila pemasangan terasa sangat lambat, tunggu atau lanjutkan besok |

Sumber: https://www.pythonanywhere.com/pricing/ (dibaca 30 November 2026) untuk batas disk, web app, dan CPU.

## Pengamanan

`DEBUG=False`, `SECRET_KEY` acak, cookie aman, dan penolakan kata sandi demo yang lemah. Belum ada pembatasan percobaan masuk; bagikan alamat hanya ke penguji.

## Memperbarui atau mengganti kata sandi

- Versi baru: `cd ~/lms-dss && git pull`, jalankan skrip lagi, lalu **Reload**. `.env`, basis data, dan unggahan tidak tertimpa.
- Tampilan tanpa penanda data sintetis: jalankan skrip dengan `--bersih` (`DEMO_MODE=False`), lalu **Reload**. Data tetap sintetis; sebutkan di tempat lain, misalnya halaman proyek.
- Ganti kata sandi demo: ubah `DEMO_PASSWORD` di `~/lms-dss/.env`, jalankan skrip lagi, lalu **Reload**.

## Bila gagal

Buka **Error log** di tab Web, salin pesan terakhirnya, lalu laporkan. Jangan salin isi `.env`.
