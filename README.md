# FinTrack Bot 🤖💰

Bot Telegram pencatat keuangan pribadi: multi-akun (cash, bank, e-wallet), utang piutang, laporan harian & bulanan otomatis. Interaksi cepat: tinggal ketik `-15rb kopi` atau `+2jt gaji`, tanpa command.

## Cara Deploy TANPA Laptop (dari HP/iPad)

### 1. Buat Bot di Telegram
1. Chat **@BotFather** di Telegram → `/newbot` → ikuti instruksi.
2. Simpan **token** yang diberikan (bentuknya seperti `123456:ABC-xxxxxxx`).

### 2. Upload Kode ke GitHub (lewat browser HP)
1. Buka github.com dari browser HP/iPad, login/daftar.
2. Buat repo baru (misal `fintrack-bot`), public/private bebas.
3. Klik **"Add file" → "Upload files"**, upload semua file dari folder ini
   (bot.py, db.py, config.py, reports.py, utils.py, requirements.txt, Procfile, .gitignore).
4. Commit langsung ke branch `main`.

### 3. Deploy ke Railway
1. Buka railway.app dari browser, login pakai akun GitHub.
2. **New Project → Deploy from GitHub repo** → pilih repo `fintrack-bot`.
3. Railway akan otomatis detect Python & install `requirements.txt`.
4. Buka tab **Variables**, tambahkan:
   - `BOT_TOKEN` = token dari BotFather
   - `TIMEZONE` = `Asia/Jakarta`
5. Tambah database: **New → Database → Add PostgreSQL** di project yang sama.
   Railway otomatis membuat variable `DATABASE_URL` dan menyambungkannya ke service bot
   (kalau tidak otomatis, copy value `DATABASE_URL` dari service Postgres ke Variables service bot).
6. Pastikan **Start Command** di Settings service bot berisi: `python bot.py`
   (biasanya otomatis kebaca dari Procfile).
7. Deploy. Cek tab **Logs**, harus muncul "Bot berjalan...".

### 4. Selesai
Buka bot kamu di Telegram, kirim `/start`.

## Fitur
- Catat transaksi cepat tanpa command: `-15rb kopi`, `+2jt gaji`, `50000 makan` (default pengeluaran)
- Multi-akun: cash, bank, e-wallet — bisa tambah sendiri lewat menu 🏦 Akun
- Transfer antar akun: `/transfer`
- Utang piutang: catat & bayar cicilan, otomatis status "lunas" saat sisa = 0
- Laporan harian otomatis tiap jam 21:00 (bisa diubah via env `DAILY_REPORT_HOUR`)
- Laporan bulanan lengkap tiap tanggal 1 (breakdown kategori, saldo per akun, utang piutang, estimasi kekayaan bersih)
- Laporan juga bisa dipanggil manual lewat menu 📊 Laporan
- Kategori custom + budget limit bulanan (menu 📁 Kategori) — teks transaksi cepat otomatis dicocokkan ke kategori
- Cek status budget kapan saja dengan `/budget`
- Laporan bulanan dilengkapi grafik: pie chart pengeluaran per kategori & bar chart arus kas harian

## Edit Kode dari HP
Kalau mau ubah sesuatu, buka file-nya langsung di github.com (ada tombol edit pensil ✏️),
commit perubahan → Railway otomatis re-deploy dalam beberapa menit.

## Catatan
- Database pakai PostgreSQL di Railway supaya data tidak hilang saat redeploy.
- Kalau mau coba lokal dulu (opsional, butuh terminal): copy `.env.example` jadi `.env`, isi token,
  lalu `pip install -r requirements.txt` dan `python bot.py`.
