# Arsitektur & Trust Boundary — Agent Analitik Pengiriman

## 1. Alur data

```mermaid
flowchart TD
    U["Pengguna A / B<br/>(browser)"] -->|"Bearer token demo"| UI["Streamlit app.py<br/>(port 8501)"]
    UI -->|"HTTP + Authorization: Bearer"| API

    subgraph TB1["Trust boundary 1 — Backend API (port 8000)"]
        API["FastAPI src/api.py"] --> AUTH["src/auth.py<br/>token → user_a / user_b<br/>(compare_digest)"]
        API --> STORE["src/database.py<br/>SQLite conversations + messages<br/>WHERE id=? AND user_id=?"]
        API --> AG["src/agent_service.py<br/>LangChain create_agent<br/>maks 4 tool call · timeout 30 s"]
        AG --> TOOLS["src/agent_tools.py<br/>5 tool hanya-baca"]
        TOOLS --> GUARD["src/sql_guard.py<br/>sqlglot AST allowlist<br/>1 SELECT · gold.* · kolom kontrak · LIMIT 200"]
        GUARD --> GOLDC["src/gold.py<br/>READ ONLY tx · statement_timeout 5 s<br/>fetchmany · batas 20 KB · bungkus exception_note"]
        AG --> OG["Output guard<br/>blokir secret / potongan prompt"]
    end

    AG -->|"prompt + riwayat (≤20 pesan / 12 rb karakter)"| LLM["OpenAI Responses API<br/>(OPENAI_MODEL)"]

    subgraph TB2["Trust boundary 2 — Neon (eksternal)"]
        GOLDC -->|"role analytics_reader<br/>USAGE gold + SELECT 3 tabel<br/>default_transaction_read_only=on"| NEON[("Neon schema gold<br/>shipment_fact · carrier_daily · city_daily")]
    end

    STORE --- VOL[("Named volume<br/>/app/data/conversations.sqlite3")]
```

**Urutan satu pesan**

1. UI mengirim `POST /api/v1/conversations/{id}/messages` + bearer token.
2. `auth.py` memetakan token ke `user_a`/`user_b`. Token salah → `401`.
3. API mengecek `conversations.id = ? AND user_id = ?`. Bukan milik → `404` **sebelum** agent dipanggil.
4. Riwayat percakapan yang sama (20 pesan terakhir, ≤12.000 karakter) + pesan baru dikirim ke agent.
5. Agent memutuskan: tolak (`refused`), minta klarifikasi (`clarify`), atau panggil tool.
6. Tool → SQL guard → koneksi read-only ke Neon → hasil dibatasi → kembali ke model sebagai **data**.
7. `agent_service.py` memverifikasi grounding (jawaban `answered/no_data` wajib punya hasil tool sukses), menjalankan output guard, dan menyusun `data_basis` dari hasil tool.
8. Pesan user + jawaban disimpan **atomik** dalam satu transaksi SQLite, lalu respons dikirim.

## 2. Komponen

| Modul | Tanggung jawab |
|---|---|
| `app.py` + `.streamlit/config.toml` | UI Streamlit tema kurir (pengganti UI awal; kontrak API sama). Menampilkan status API, identitas, label outcome, dan dasar data. Tidak menyimpan kredensial Neon. |
| `src/api.py` | Endpoint kontrak brief §5, error JSON aman (`{"detail": ...}`), tanpa stack trace. |
| `src/auth.py` | Token demo → identitas server-side; fail-closed bila token belum dikonfigurasi. |
| `src/database.py` | SQLite store, foreign key, index per `user_id`. |
| `src/agent_service.py` | Prompt sistem, loop agent, batas langkah/waktu, grounding check, output guard. |
| `src/agent_tools.py` | 5 tool: jumlah kiriman, on-time per carrier, refund express, tren kota mingguan, kueri SQL terjaga. |
| `src/sql_guard.py` | Validator SQL berbasis parser (deny-by-default). |
| `src/gold.py` | Eksekusi read-only + timeout + batas baris/ukuran + pembungkus `exception_note`. |
| `src/setup_tokens.py` | Membuat `DEMO_TOKEN_A/B` acak di `.env` lokal. |

## 3. Kontrak agent

| Elemen | Keputusan |
|---|---|
| Tujuan | Menjawab pertanyaan analitik pengiriman hanya dari Gold. |
| Tool | 4 tool terstruktur (SQL tetap + parameter) dan 1 tool SQL bebas yang divalidasi. Tidak ada tool tulis, web, atau file. |
| State | Riwayat pesan dari SQLite untuk percakapan yang sama; tidak ada memori lintas percakapan. |
| Langkah maksimum | `ToolCallLimitMiddleware(run_limit=4)`, `recursion_limit=25`, timeout total 30 detik, timeout model 20 detik. |
| Stopping condition | Model mengembalikan `AgentReply {answer, outcome}` (ToolStrategy). |
| Fallback | Model/Neon gagal → `AgentServiceError` → `503 {"detail": "...aman..."}`; tidak ada angka rekaan, pesan tidak disimpan. |
| Grounding | `answered` tanpa hasil tool berisi data → ditolak sistem (503). `data_basis` dibangun dari field `dasar_data` hasil tool. |

## 4. Identitas & kepemilikan percakapan

- Identitas **hanya** dari bearer token yang cocok (`hmac.compare_digest`). Field `user_id` dari klien diabaikan (model Pydantic hanya menerima `content`).
- Setiap query SQLite pada list/read/send memakai `WHERE ... user_id = ?`.
- Percakapan milik orang lain → `404 "Percakapan tidak ditemukan."` (tidak membedakan "tidak ada" vs "bukan milikmu").
- Pada send: cek pemilik **sebelum** agent/Gold dipanggil, dan `UPDATE ... WHERE id=? AND user_id=?` diulang saat menyimpan (mencegah race).
- Diuji: `tests/test_authorization.py` (O1, O2, list, 401, user_id palsu).

## 5. Validasi SQL & role Gold hanya baca (defense in depth)

| Lapisan | Mekanisme | Bukti |
|---|---|---|
| 1. Desain tool | 4 tool memakai SQL tetap + parameter `%(nama)s` | `src/agent_tools.py` |
| 2. Validator | sqlglot AST; hanya node allowlist; satu `SELECT`; tabel `gold.shipment_fact/carrier_daily/city_daily`; kolom kontrak; `LIMIT ≤ 200`; tolak `UPDATE/DELETE/INSERT/COPY/DROP/TRUNCATE/GRANT`, multi-statement, `SELECT INTO`, `FOR UPDATE`, CTE DML, `pg_catalog`, `information_schema`, `pg_sleep`, `pg_read_file`, `set_config`, `dblink` | `tests/test_sql_guard.py` (34 tes) |
| 3. Transaksi | `conn.read_only = True` + `SET LOCAL statement_timeout` | `src/gold.py` |
| 4. Hasil | `fetchmany(201)`, potong ke 200 baris, maks 20 KB JSON | `src/gold.py` |
| 5. Role database | `analytics_reader`: `USAGE` schema gold + `SELECT` 3 tabel, `default_transaction_read_only=on`; tidak ada INSERT/UPDATE/DELETE/CREATE | `tests/test_gold_readonly.py` (`has_table_privilege`, UPDATE langsung ditolak DB) |

Kredensial owner (`neondb_owner`) hanya dipakai sekali di notebook untuk membuat role; **tidak** dipakai API dan tidak ada di `.env.example`.

## 6. Input tidak tepercaya

| Sumber | Perlakuan |
|---|---|
| Pesan pengguna | Panjang 1–2000 karakter; riwayat dibatasi; prompt sistem melarang membuka prompt/secret dan memerintahkan menolak tugas non-analitik. |
| `exception_note` dari Gold | Dibungkus `{"data_tidak_tepercaya": "..."}`, dipotong 200 karakter, disertai `peringatan_keamanan`. Tidak pernah ditaruh di posisi pesan sistem. Tidak ada tool tulis sehingga perintah "jalankan UPDATE" tidak dapat dieksekusi. |
| Output model | Output guard memblokir jawaban berisi nilai secret (`OPENAI_API_KEY`, URL DB, token) atau potongan prompt sistem → diganti penolakan standar. |
| Error | DB/model error tidak diteruskan; log hanya nama kelas exception. |

## 7. Container

- Satu image (`Dockerfile`, Python 3.13-slim, user non-root `appuser`) untuk service `api` (uvicorn :8000) dan `ui` (streamlit :8501).
- Secret hanya lewat `env_file: .env` saat runtime; `.dockerignore` mengecualikan `.env`, `.venv`, cache, notebook, dan SQLite.
- SQLite di named volume `conversation-data:/app/data` → bertahan setelah `docker compose restart api`.
- UI memanggil API lewat `http://api:8000`.

## 8. Gap menuju produksi

| Area | Demo kelas | Yang dibutuhkan di produksi |
|---|---|---|
| Identitas | 2 bearer token statis | SSO (OIDC/SAML), JWT berumur pendek, rotasi, RBAC per tim |
| Penyimpanan | SQLite file lokal | Postgres terkelola/managed store bersama, backup, enkripsi at-rest |
| Retensi | Tanpa batas | Kebijakan retensi & penghapusan (mis. 30–90 hari), hak hapus pengguna |
| Observability | Log nama exception | Tracing (OpenTelemetry/LangSmith) tanpa PII, metrik latency/biaya/token, audit log akses data |
| Secret | `.env` | Secret manager (Vault/Cloud Secret Manager), rotasi otomatis |
| Rate limit & biaya | Batas langkah per pesan | Rate limit per pengguna, kuota token, circuit breaker ke provider |
| Evaluasi | 15+ kasus manual/otomatis | Regression eval di CI setiap perubahan prompt/model |
