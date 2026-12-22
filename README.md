# RinganTube

Klien YouTube super ringan untuk Windows. Aplikasi ini hanya satu file Python kecil yang memakai **Microsoft Edge WebView2** (sudah terpasang di Windows 10/11) lewat [pywebview](https://pywebview.flowrl.com/), jadi tidak membawa mesin browser sendiri seperti Electron.

## Fitur

- Menu **Navigasi**: Beranda, Kembali, Maju, Muat ulang, Buka link dari clipboard
- Menu **Tampilan**:
  - Layar penuh (`F11`)
  - Mini player (`Ctrl+M`): jendela kecil yang selalu di atas, tekan lagi untuk kembali
  - Selalu di atas (nyala/mati)
  - Sembunyikan Shorts (nyala/mati)
  - Batas kualitas video: Otomatis, 144p, 240p, 360p, 480p, 720p
- Menu **Performa**: mode hemat RAM (nyala secara default, perlu restart saat diubah)
- Ukuran, posisi jendela, dan semua pengaturan diingat di `%APPDATA%\RinganTube\config.json`
- Login/cookie tersimpan di `%APPDATA%\RinganTube\profile`
- Bisa dibuka dengan link: `RinganTube.exe https://www.youtube.com/watch?v=...`

## Fitur tambahan (v2.4.0)

- Unduh video/audio (butuh Deno; ffmpeg untuk kualitas tinggi), buka folder unduhan
- Paksa H.264 dan Mode PC Kentang di menu Performa
- Kecepatan putar: `]` lebih cepat, `[` lebih lambat, `\` kembali 1x
- Lanjutkan video terakhir, cek pembaruan, hanya satu jendela aplikasi

## Soal RAM

Mode hemat RAM mengirim flag Chromium ke WebView2 (batas proses renderer, batas heap JavaScript, tanpa ekstensi/sinkronisasi/update komponen di latar belakang). Menurunkan batas kualitas video juga mengurangi beban. Hasilnya tergantung PC dan video yang diputar, dan YouTube sendiri tetap halaman web yang berat, jadi pemakaian memori tidak akan sekecil aplikasi native biasa. Cek di Task Manager (proses `msedgewebview2.exe`). Jika video terasa patah-patah, matikan mode hemat RAM dari menu Performa lalu buka ulang aplikasi.

Batas kualitas dan sembunyikan Shorts bekerja dengan menyuntikkan skrip ke halaman YouTube, jadi bisa berhenti bekerja kalau YouTube mengubah tampilannya.

## Menjalankan dari source

Butuh Python 3.9+ di Windows.

```bat
pip install -r requirements.txt
python app.py
```

## Membuat file .exe

Jalankan `build.bat`. Hasilnya ada di `dist\RinganTube.exe`.

## Unggah ke GitHub

```bash
git init
git add .
git commit -m "RinganTube"
git branch -M main
git remote add origin https://github.com/USERNAME/ringantube.git
git push -u origin main
```

Untuk merilis `.exe` otomatis, buat tag lalu push:

```bash
git tag v1.1.0
git push origin v1.1.0
```

Workflow di `.github/workflows/build.yml` akan membangun `RinganTube.exe` dan melampirkannya ke halaman Releases.

## Catatan

Aplikasi ini hanya membuka situs resmi YouTube di dalam jendela sendiri. Iklan dan syarat layanan YouTube tetap berlaku seperti di browser biasa.

## Lisensi

MIT. Lihat `LICENSE`.
