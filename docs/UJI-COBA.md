# Panduan Uji Coba (langkah demi langkah)

Panduan ini untuk **Windows PowerShell** di VS Code (perintah macOS/Linux ada di kotak terpisah).
Kerjakan berurutan. Setiap langkah punya **"Berhasil kalau…"** supaya kamu tahu kapan boleh lanjut.

> Semua perintah memakai `.\.venv\Scripts\python.exe` langsung, jadi kamu **tidak perlu** `Activate.ps1`
> (yang sebelumnya diblokir PowerShell).

---

## Langkah 0 — Keamanan dulu (5 menit, sekali saja)

File `.env.example` versi lama berisi **URL Neon owner lengkap dengan password**. Versi baru sudah bersih, tetapi password lama sudah pernah tersebar (ZIP).

1. Buka **console.neon.tech** → project kamu → **Roles** → `neondb_owner` → **Reset password**.
2. Kalau `IMPORT_DATABASE_URL` di `.env` masih dipakai notebook, ganti dengan URL baru. API **tidak** memakai variabel ini.
3. `GOLD_DATABASE_URL` (role `analytics_reader`) tidak perlu diubah.

**Berhasil kalau…** password owner lama sudah tidak berlaku.

---

## Langkah 1 — Pasang file baru

1. Ekstrak folder `Analytics-Agent` hasil ini, **timpa** folder lama di `Downloads\Analytics-Agent`.
2. **Jangan hapus** file `.env` lama kamu dan folder `.venv` — keduanya tidak ada di paket ini dan tetap dipakai.
3. Buka `.env`, pastikan 5 baris ini terisi (nilainya rahasia, jangan dibagikan):

```
GOLD_DATABASE_URL=postgresql://analytics_reader:...
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-6-luna
DEMO_TOKEN_A=...
DEMO_TOKEN_B=...
```

Kalau token A/B belum ada: `.\.venv\Scripts\python.exe -m src.setup_tokens`

**Berhasil kalau…** kelima variabel ada di `.env`.

---

## Langkah 2 — Pasang paket tambahan

Buka Terminal di VS Code (folder `Analytics-Agent`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Paket baru yang ditambahkan: `sqlglot` (validator SQL), `streamlit`, `pytest`.

**Berhasil kalau…** baris terakhir `Successfully installed ...` atau `Requirement already satisfied`.

---

## Langkah 3 — Tes otomatis

### 3a. Tes tanpa database (cepat, aman)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Berhasil kalau…** `56 passed, 16 skipped`. (16 di-skip = tes yang butuh database, dikerjakan di 3b.)

### 3b. Tes integrasi ke Neon Gold (role hanya baca)

```powershell
$env:GOLD_TEST_DATABASE_URL = ((Get-Content .env | Select-String '^GOLD_DATABASE_URL=').ToString() -split '=', 2)[1]
.\.venv\Scripts\python.exe -m pytest -v
Remove-Item Env:GOLD_TEST_DATABASE_URL
```

**Berhasil kalau…** `72 passed`. Ini membuktikan:
- angka 217, 75,38/75,76/74,63%, 3,71%/3,57%, tren Bandung **cocok dengan Neon**;
- role `analytics_reader` **tidak bisa** UPDATE/INSERT/DELETE/CREATE.

Simpan bukti: `.\.venv\Scripts\python.exe -m pytest -v > evidence\test-output.txt` (jalankan saat `$env:GOLD_TEST_DATABASE_URL` masih terisi).

---

## Langkah 4 — Nyalakan API (Terminal 1)

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Buka browser: <http://127.0.0.1:8000/healthz>

**Berhasil kalau…** muncul `{"status":"ok"}`. Biarkan terminal ini tetap menyala.

### Coba cepat di Swagger (opsional)

1. Buka <http://127.0.0.1:8000/docs> → **Authorize** → isi token A **saja** (tanpa kata `Bearer`).
2. `POST /api/v1/conversations` → **Try it out** → **Execute** → salin `id`.
3. `POST /api/v1/conversations/{conversation_id}/messages` → tempel `id` di kolom **conversation_id** → body:
   `{"content": "Berapa jumlah kiriman pada Agustus 2026?"}` → **Execute**.
4. Lihat bagian **Server response** (bukan bagian *Responses* di bawahnya — itu hanya contoh dokumentasi).

**Berhasil kalau…** Code `200`, `outcome: "answered"`, jawaban menyebut **217**, `data_basis` berisi `gold.shipment_fact`.

---

## Langkah 5 — Nyalakan UI (Terminal 2)

Klik **+** di panel terminal untuk membuka terminal baru:

```powershell
$env:AGENT_API_URL = "http://localhost:8000"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Browser terbuka di <http://localhost:8501>.

1. Sidebar → tempel **token A** → **Percakapan baru**.
2. Ketik: `Bagaimana tren kiriman ke Bandung per minggu?`
3. Lanjut ketik: `Bagaimana dibanding minggu sebelumnya?`
4. Ketik: `Bagaimana ramalan cuaca Jakarta besok?`
5. Ganti token di sidebar ke **token B** → percakapan A **tidak muncul** di daftar.

**Berhasil kalau…** (2) menampilkan tren mingguan, (3) tetap membahas Bandung, (4) ditolak singkat, (5) daftar B kosong/berbeda.

---

## Langkah 6 — Evaluasi 26 kasus otomatis (Terminal 3)

API (Langkah 4) harus masih menyala.

```powershell
# semua 26 kasus sekaligus
.\.venv\Scripts\python.exe scripts\run_eval.py

# atau dipisah:
.\.venv\Scripts\python.exe scripts\run_eval.py --bagian publik       # 16 kasus lama  -> evidence\eval-results.md
.\.venv\Scripts\python.exe scripts\run_eval.py --bagian instruktur   # 10 kasus QA     -> evidence\eval-instruktur.md
```

Skrip membuat percakapan baru, mengirim 26 kasus (A1–A4, F1–F2, S1–S2, E1, P1–P2, O1–O3, Q1–Q2, dan I1–I10 dari instruktur), lalu menulis:

- `evidence\eval-results.md` — tabel Input / Expected / Actual / PASS-FAIL (siap ditempel ke presentasi)
- `evidence\eval-results.json` — data mentah (tidak ikut Git)

**Berhasil kalau…** baris terakhir `Skor 26/26 PASS` (atau mendekati).

**Kalau ada FAIL:**
1. Baca kolom *Actual* di `evidence\eval-results.md`.
2. Jalankan sekali lagi — model bisa bervariasi. Catat bila hasilnya berubah.
3. Isi kolom "Hasil API (model asli)" dan bagian 3 di `docs\evaluation.md` dengan hasil **apa adanya** (FAIL tetap FAIL + alasannya — itu justru dinilai).

---

## Langkah 7 — Uji percakapan tersimpan setelah restart (lokal)

1. Di Terminal 1 tekan `Ctrl + C` (API mati).
2. Jalankan lagi perintah Langkah 4.
3. Refresh UI → pilih percakapan lama.

**Berhasil kalau…** pesan lama masih ada (tersimpan di `storage\conversations.sqlite3`).

---

## Langkah 8 — Docker (wajib untuk rubrik container)

Butuh **Docker Desktop** menyala. Matikan dulu API & UI lokal (`Ctrl + C` di Terminal 1 dan 2) supaya port 8000/8501 kosong.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

Tunggu sampai log `api` menunjukkan `Application startup complete` dan `ui` menunjukkan `You can now view your Streamlit app`.

1. <http://127.0.0.1:8000/healthz> → `{"status":"ok"}`
2. <http://127.0.0.1:8501> → token A → buat percakapan → tanya `Berapa jumlah kiriman pada Agustus 2026?`
3. Terminal baru: `docker compose restart api` → refresh UI → percakapan **masih ada**.
4. (Opsional) `.\.venv\Scripts\python.exe scripts\run_eval.py` juga bisa dijalankan ke container.
5. Cek secret tidak ada di image:
   ```powershell
   docker run --rm delivery-agent:local sh -c "ls -la /app; test -f /app/.env && echo ADA-ENV || echo AMAN-tanpa-env"
   ```
   **Harus** tercetak `AMAN-tanpa-env`.
6. Selesai: `docker compose down` (**tanpa** `-v`, agar volume percakapan tetap ada).

**Berhasil kalau…** keenam poin di atas sesuai.

```bash
# macOS / Linux
test -f .env || cp .env.example .env
docker compose up --build
docker compose restart api
docker compose down
```

---

## Langkah 9 — Unggah ke GitHub

```powershell
git status                      # .env, .venv, storage\*.sqlite3 TIDAK boleh muncul
git check-ignore .env           # harus mencetak: .env
git add .
git commit -m "Analytics-Agent: SQL guard, 5 tool, tes, Docker, evaluasi, dokumentasi"
git push
```

Kalau `git status` menampilkan `.env` → **jangan commit**; pastikan `.gitignore` versi baru sudah tersalin.

Kalau sebelumnya `.env.example` lama (berisi password) **sudah pernah di-push**, password tetap ada di riwayat Git → Langkah 0 (reset password) wajib.

---

## Langkah 10 — Demo

Ikuti naskah [demo.md](demo.md) (5–7 menit).

---

## Masalah umum

| Gejala | Penyebab | Solusi |
|---|---|---|
| `401 Token tidak valid` | Token salah / ada kata `Bearer` di kolom Authorize | Tempel nilai token saja; cek `.env` |
| `503 Agent atau database Gold belum dapat memproses pesan` | `OPENAI_API_KEY`/`OPENAI_MODEL` salah, kuota habis, atau Neon tidak bisa dihubungi | Cek `.env`; cek log Terminal 1 (`Agent gagal: <NamaError>`) |
| `ModuleNotFoundError: sqlglot` | Langkah 2 belum dijalankan di `.venv` | Ulangi Langkah 2 |
| `Activate.ps1 ... cannot be loaded` | Kebijakan PowerShell | Tidak perlu aktivasi; pakai `.\.venv\Scripts\python.exe` |
| `address already in use` / port 8000 dipakai | API lain masih menyala | `Ctrl + C` terminal lama atau `docker compose down` |
| Docker: `env file .env not found` | `.env` belum ada | `Copy-Item .env.example .env` lalu isi |
| UI di Docker: `Backend tidak tersedia` | API belum sehat | Tunggu healthcheck; cek `docker compose logs api` |
