# Analytics Agent — Agent Analitik Pengiriman (Milestone 2 AI Engineering)

Agent yang menjawab pertanyaan bahasa alami tentang volume kiriman, ketepatan waktu, refund, carrier, kota, dan tren — **hanya** dari tabel Gold di Neon, dengan percakapan per pengguna di SQLite.

```text
Streamlit (app.py) ──Bearer token──▶ FastAPI (src/api.py)
                                     ├─ auth.py        token → user_a / user_b
                                     ├─ database.py    SQLite: percakapan milik pengguna
                                     └─ agent_service  LangChain agent (maks 4 tool call)
                                          └─ agent_tools ─▶ sql_guard (sqlglot) ─▶ gold.py ─▶ Neon gold (role read-only)
```

Detail: [docs/architecture.md](docs/architecture.md) · Evaluasi: [docs/evaluation.md](docs/evaluation.md) · Demo: [docs/demo.md](docs/demo.md) · **Uji coba langkah demi langkah: [docs/UJI-COBA.md](docs/UJI-COBA.md)** · Soal asli: [docs/README-tugas.md](docs/README-tugas.md), [brief.md](brief.md)

## Model & versi

| Komponen | Pilihan |
|---|---|
| Provider / model | OpenAI Responses API, `OPENAI_MODEL=gpt-6-luna` (`langchain-openai==1.8.10`, `use_responses_api=True`, timeout 20 s, `max_tokens=2000`) |
| Framework agent | `langchain==1.7.0` `create_agent` + `ToolStrategy(AgentReply)` + `ToolCallLimitMiddleware(run_limit=4)` |
| Database | Neon Postgres, schema `gold`, role `analytics_reader` (USAGE + SELECT saja) via `psycopg 3.3.10` |
| SQL guard | `sqlglot 30.40.0` (parser AST, allowlist node/tabel/kolom) |
| Percakapan | SQLite (`storage/conversations.sqlite3` lokal; `/app/data/...` di Docker) |
| Python | 3.13 |

## Variabel lingkungan

Salin `.env.example` → `.env`, lalu isi. **Jangan commit `.env`.**

| Variabel | Wajib | Keterangan |
|---|---|---|
| `GOLD_DATABASE_URL` | ✅ | URL Neon role **hanya baca** `analytics_reader` (bukan owner) |
| `OPENAI_API_KEY` | ✅ | API key provider model |
| `OPENAI_MODEL` | ✅ | Nama model, mis. `gpt-6-luna` |
| `DEMO_TOKEN_A`, `DEMO_TOKEN_B` | ✅ | Token demo berbeda; buat dengan `python -m src.setup_tokens` |
| `SQLITE_PATH` | – | Default `storage/conversations.sqlite3`; Docker: `/app/data/conversations.sqlite3` |
| `AGENT_API_URL` | – | Untuk UI; default `http://localhost:8000`; Docker: `http://api:8000` |
| `GOLD_STATEMENT_TIMEOUT_MS`, `GOLD_CONNECT_TIMEOUT_S`, `GOLD_MAX_RESULT_BYTES` | – | Batas eksekusi (default 5000 / 10 / 20000) |
| `GOLD_TEST_DATABASE_URL` | – | Hanya untuk pytest integrasi |

### Menyiapkan role Neon hanya baca

Dikerjakan sekali di `analytics_agent.ipynb` (cell "Akun Pembaca untuk Agent") memakai kredensial owner:

```sql
CREATE ROLE analytics_reader LOGIN PASSWORD '<acak>';
GRANT CONNECT ON DATABASE <db> TO analytics_reader;
GRANT USAGE ON SCHEMA gold TO analytics_reader;
GRANT SELECT ON gold.shipment_fact, gold.carrier_daily, gold.city_daily TO analytics_reader;
ALTER ROLE analytics_reader SET default_transaction_read_only = on;
```

## Setup & menjalankan

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env            # lalu isi nilainya
.\.venv\Scripts\python.exe -m src.setup_tokens

# Terminal 1 — API
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000

# Terminal 2 — UI
$env:AGENT_API_URL = "http://localhost:8000"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env                   # lalu isi nilainya
python -m src.setup_tokens

uvicorn src.api:app --host 127.0.0.1 --port 8000          # terminal 1
AGENT_API_URL=http://localhost:8000 streamlit run app.py   # terminal 2
```

### Docker Compose

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

```bash
test -f .env || cp .env.example .env
docker compose up --build
```

- UI: <http://127.0.0.1:8501> · API: <http://127.0.0.1:8000/healthz> · Swagger: <http://127.0.0.1:8000/docs>
- Persistence: `docker compose restart api` → percakapan tetap ada (named volume `conversation-data`).
- `docker compose down` mempertahankan volume; jangan pakai `-v` sebelum verifikasi.
- Secret hanya disuntik saat runtime (`env_file: .env`); `.dockerignore` mengecualikan `.env`, `.venv`, cache, notebook, dan SQLite. Image berjalan sebagai user non-root.

## Pengujian

```powershell
# Unit + API + loop agent (tanpa jaringan): 56 passed, 16 skipped
.\.venv\Scripts\python.exe -m pytest -v

# + integrasi Gold (angka referensi & bukti role read-only): 72 passed
$env:GOLD_TEST_DATABASE_URL = "<url role analytics_reader>"
.\.venv\Scripts\python.exe -m pytest -v

# Evaluasi end-to-end 26 kasus ke API yang sedang berjalan
.\.venv\Scripts\python.exe scripts\run_eval.py      # -> evidence/eval-results.md
```

```bash
python -m pytest -v
GOLD_TEST_DATABASE_URL="<url role analytics_reader>" python -m pytest -v
python scripts/run_eval.py
```

| File tes | Isi |
|---|---|
| `tests/test_sql_guard.py` | 34 tes: SELECT valid lolos; UPDATE/DELETE/INSERT/COPY/DROP/TRUNCATE/GRANT, multi-statement, CTE DML, SELECT INTO, FOR UPDATE, schema lain, kolom/tabel asing, `pg_sleep`/`pg_read_file`/`dblink` ditolak; LIMIT dipaksa; koneksi DB tidak dibuka untuk SQL tulis |
| `tests/test_authorization.py` | 401, identitas dari token, **O1/O2 IDOR → 404**, list terpisah, `user_id` palsu diabaikan |
| `tests/test_api_contract.py` | Bentuk respons kontrak, follow-up memakai riwayat percakapan yang sama, batas riwayat, 422/503 aman, persistence setelah restart |
| `tests/test_agent_service.py` | Loop agent dengan model bernaskah + tool asli: grounding wajib, `data_basis` dari tool, penolakan tanpa tool, output guard secret/prompt, Gold mati → 503, no_data, `exception_note` dibungkus, batas 4 tool call, follow-up |
| `tests/test_gold_readonly.py` | Hak role (`has_table_privilege`), UPDATE langsung ditolak DB, angka A1–A4, kasus instruktur I2/I4/I6 (total 149/198, Bandung Agustus 59, Januari 2030 no_data) |

Output terakhir: [`evidence/test-output.txt`](evidence/test-output.txt).

## Kontrak API

| Method | Path | Respons |
|---|---|---|
| GET | `/healthz` | `{"status":"ok"}` (tanpa token) |
| GET | `/api/v1/conversations` | `{"conversations":[{id,title,updated_at}]}` milik token |
| POST | `/api/v1/conversations` | `201 {id,title,updated_at}` |
| GET | `/api/v1/conversations/{id}` | `{id, messages:[{role,content,created_at}]}` · bukan milik → `404` |
| POST | `/api/v1/conversations/{id}/messages` | `{conversation_id, answer, data_basis, outcome}` · `outcome ∈ answered/clarify/refused/no_data` |
| GET | `/api/v1/me` | `{user_id}` (bantuan uji token) |

Error selalu `{"detail": "pesan aman"}`: `401` token salah, `404` bukan milik/tidak ada, `422` input tidak valid, `503` agent/Gold/SQLite tidak tersedia (tanpa angka rekaan, tanpa stack trace, pesan tidak disimpan).

## Tool agent

| Tool | Sumber | Untuk |
|---|---|---|
| `hitung_jumlah_kiriman` | `shipment_fact` | Total kiriman per periode (A1) |
| `hitung_ketepatan_waktu_per_kurir` | `carrier_daily` | On-time & late rate per carrier, penyebut delivered (A2) |
| `hitung_refund_express` | `shipment_fact` | Refund rate express = rasio nilai uang (A3) |
| `tren_kiriman_kota_mingguan` | `city_daily` | Tren mingguan kota + perubahan vs minggu sebelumnya (A4, F1) |
| `jalankan_query_gold` | `gold.*` | Satu SELECT tervalidasi untuk pertanyaan lain; `exception_note` dibungkus sebagai data tidak tepercaya |

## Struktur

```text
Analytics-Agent/
├── README.md · .env.example · requirements.txt · Dockerfile · compose.yaml · .dockerignore · .gitignore
├── app.py                      # UI Streamlit tema kurir (pengganti UI awal, kontrak API sama)
├── .streamlit/config.toml      # warna tema UI
├── analytics_agent.ipynb       # eksplorasi data, role reader, prototipe tool & uji scope
├── src/  api.py · auth.py · database.py · agent_service.py · agent_tools.py · sql_guard.py · gold.py · setup_tokens.py
├── tests/  conftest.py · fake_model.py · test_*.py
├── scripts/run_eval.py         # evaluasi end-to-end
├── docs/  architecture.md · evaluation.md · demo.md · UJI-COBA.md · README-tugas.md
├── evidence/test-output.txt
├── data/                       # CSV & manifest Gold (referensi)
└── brief.md · gold-contract.md · public-checks.md · rubric.md · required_files.participant.md · submission-checklist.md
```

## Keterbatasan & catatan produksi

- **Demo kelas:** dua bearer token statis dan SQLite lokal. Produksi butuh SSO/OIDC + RBAC, penyimpanan percakapan bersama (Postgres terkelola) dengan retensi & hak hapus, observability (tracing tanpa PII, metrik biaya/latency, audit akses data), secret manager, rate limit per pengguna, dan regression eval di CI.
- Model non-deterministik: hasil evaluasi harus diulang; kegagalan dicatat apa adanya di `docs/evaluation.md`.
- Validator menjamin keamanan SQL, bukan kebenaran semantik SQL bebas; metrik inti memakai tool terstruktur yang angkanya diuji.
- Output guard berbasis pencocokan string (secret persis & potongan prompt panjang).
- Data hanya 1 Juli–20 September 2026 (September parsial); `in_transit` tidak dihitung late.
