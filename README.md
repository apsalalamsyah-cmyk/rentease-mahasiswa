# RentEase Mahasiswa 🏠

Platform sewa barang antar mahasiswa — laptop, kamera, kalkulator, buku, motor, dll.
Fitur: browse & search, kategori, rating & review, chat real-time (polling), dashboard "barang saya".

## Jalankan di VS Code (lokal)

1. Buka folder ini di VS Code.
2. Buka terminal, buat virtual environment (opsional tapi disarankan):
   ```
   python -m venv venv
   venv\Scripts\activate      # Windows
   source venv/bin/activate   # Mac/Linux
   ```
3. Install dependency:
   ```
   pip install -r requirements.txt
   ```
4. Jalankan:
   ```
   python app.py
   ```
5. Buka `http://127.0.0.1:5000` di browser. Database `rentease.db` (SQLite) otomatis dibuat + terisi 3 akun demo dan 8 barang contoh.

   Akun demo untuk login cepat: `rani@kampus.ac.id` / `password123`

## Supaya link-nya bisa diakses banyak orang

Ada 2 opsi tergantung kebutuhan:

### Opsi A — Share cepat/sementara (buat demo ke teman/dosen, gratis, 2 menit)
Pakai **ngrok**, bikin server lokalmu punya link publik sementara:
1. Download ngrok di https://ngrok.com/download, daftar akun gratis, `ngrok config add-authtoken <token-mu>`.
2. Jalankan app-mu seperti biasa: `python app.py`
3. Di terminal lain: `ngrok http 5000`
4. Ngrok kasih link seperti `https://xxxx.ngrok-free.app` — ini yang dishare. Link ini aktif selama laptopmu & ngrok jalan.

### Opsi B — Deploy permanen & gratis (biar bisa diakses kapan aja)
Rekomendasi: **Render.com** (gratis, gampang buat Flask):
1. Push folder ini ke GitHub repo.
2. Di Render.com → New → Web Service → connect repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app` (tambahkan `gunicorn` ke requirements.txt dulu: `pip install gunicorn` lalu `pip freeze > requirements.txt`, atau tambahkan manual baris `gunicorn==23.0.0`).
5. Deploy → dapat link permanen `https://rentease-xxxx.onrender.com`.

Alternatif lain: Railway.app, PythonAnywhere (khusus Flask, gratis untuk trial), atau Fly.io.

⚠️ Catatan: `app.config["SECRET_KEY"]` di `app.py` sebaiknya diganti jadi random string sendiri sebelum deploy publik (jangan pakai yang default).

## Struktur Project

```
rentease/
├── app.py                 # Semua route, model database, logic
├── requirements.txt
├── rentease.db             # Otomatis dibuat saat run pertama (SQLite)
├── static/
│   ├── css/style.css      # Tema dark "meja belajar tengah malam"
│   └── js/
└── templates/
    ├── base.html           # Layout + navbar
    ├── index.html          # Beranda
    ├── browse.html         # Jelajahi + filter kategori/harga
    ├── item_detail.html    # Detail barang + rating + review
    ├── add_item.html       # Form sewakan/edit barang
    ├── dashboard.html      # Barang milik user
    ├── login.html / register.html
    ├── chat_inbox.html     # Daftar percakapan
    └── chat.html           # Ruang chat (polling tiap 2.5 detik)
```

## Kalau mau kembangin lagi
- Ganti chat polling jadi WebSocket (Flask-SocketIO) biar lebih real-time.
- Tambah upload foto barang langsung (sekarang pakai link URL foto).
- Tambah sistem booking tanggal (bukan cuma status tersedia/disewa).
- Tambah notifikasi email/WA kalau ada chat baru.
