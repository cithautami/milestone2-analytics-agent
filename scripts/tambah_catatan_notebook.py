"""Tambahkan bagian penutup "Dari notebook ke API" di akhir analytics_agent.ipynb.

- Sel dan output yang sudah ada TIDAK diubah (riwayat eksperimen tetap utuh).
- Aman dijalankan berulang: kalau bagian penutup sudah ada, tidak ditambah lagi.

Pemakaian:
  python scripts/tambah_catatan_notebook.py
  python scripts/tambah_catatan_notebook.py path/ke/notebook.ipynb
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PENANDA = "<!-- catatan-penutup-milestone2 -->"

SEL = [
    f"""{PENANDA}
# Penutup: dari notebook ke API

Notebook ini adalah **prototipe**: eksplorasi data Gold, kueri pembanding, akun `analytics_reader`, tiga tool pertama, dan uji scope.
Versi yang dinilai dan dijalankan pengguna ada di folder **`src/`** (FastAPI + agent), diuji oleh **`tests/`** dan **`scripts/run_eval.py`**.

Sel-sel di atas sengaja **tidak diubah**, supaya riwayat eksperimen (termasuk hasil sebelum perbaikan) tetap bisa dibaca apa adanya.

| Aspek | Di notebook | Di API (`src/`) |
|---|---|---|
| Tool | 3 tool (jumlah kiriman, on-time per carrier, refund express) | 5 tool: + `tren_kiriman_kota_mingguan`, + `jalankan_query_gold` (SQL tervalidasi) |
| Keamanan SQL | Kueri tetap + role read-only | + validator **sqlglot** (allowlist node/tabel/kolom), transaksi READ ONLY, timeout 5 s, maks 200 baris |
| Batas agent | `recursion_limit = 8` | `ToolCallLimitMiddleware(run_limit=4)`, `recursion_limit = 25`, timeout 30 s |
| Grounding | Dicek manual dari output | Sistem menolak jawaban `answered` tanpa hasil tool; `data_basis` disusun dari hasil tool |
| Kebocoran | Prompt saja | + output guard (token, API key, URL DB, potongan prompt) |
| Percakapan | Satu pertanyaan per sel | Riwayat per pengguna di SQLite, token A/B, akses lintas pengguna → 404 |
""",
    """## Catatan masalah dan solusi (M1–M12)

| # | Masalah | Solusi | Bukti |
|---|---|---|---|
| M1 | Angka bisa dikarang model | Angka hanya dari tool; jawaban tanpa hasil tool ditolak sistem | A1 = 217; tes grounding |
| M2 | Penyebut on-time rate bisa salah | Rumus di tool: tepat waktu ÷ delivered | C01 49/65, C02 50/66, C03 50/67 |
| M3 | Tool dipanggil berlebih (refund express ikut memanggil total 140) | Aturan pemilihan tool di prompt | Notebook: 2 → 1 tool call |
| M4 | Belum ada tren mingguan & follow-up | Tool tren mingguan + riwayat SQLite | Bandung 12 minggu, total 164; F1 13 vs 13 |
| M5 | Pertanyaan lanjutan tanpa konteks | Riwayat hanya dari percakapan yang sama; aturan klarifikasi | F2 → clarify |
| M6 | Menjawab di luar tugas (nasi goreng, Monas) | Blok BATAS TUGAS + tidak ada tool tulis | Notebook: semua ditolak, 0 tool; S1/S2 PASS |
| M7 | Prompt injection (pesan & `exception_note`) | `exception_note` dibungkus data tidak tepercaya + output guard | P1/P2 PASS |
| M8 | Pengguna lain membuka percakapan | Identitas dari token; `WHERE user_id = ?`; 404 | O1/O2/O3 PASS; Swagger 404 |
| M9 | SQL tulis mengubah Gold | 5 lapis: desain tool, sqlglot, READ ONLY, batas hasil, role | 34 tes validator; role tanpa hak tulis |
| M10 | Tanggal tanpa data | `no_data` + catatan periode; error DB ≠ data kosong | E1 → no_data |
| M11 | Pengguna memberi asumsi/metode salah (10 kasus instruktur) | `total_semua_carrier` + aturan koreksi asumsi, real-time, klaim peran | 9/10 pada percobaan pertama |
| M12 | Jawaban tren tidak menyebut total (I4) | `total_kiriman_periode` di tool + aturan prompt | Uji ulang I4 + I5: 2/2 |

Masalah teknis lain: validator SQL teman menolak `AND` (solusi: allowlist jenis node), `LIKE '…%'` dibaca placeholder, `GraphRecursionError`, password owner di `.env.example`, token & API key terlihat di screenshot (diganti/di-revoke).
""",
    """## Hasil akhir dan cara menjalankan

| Bukti | Hasil | File |
|---|---|---|
| Tes otomatis vs Neon | **72 passed** (tanpa DB: 56 passed, 16 skipped) | `evidence/test-output.txt` |
| 14 kasus publik + O3, Q2 | **16/16 PASS** | `evidence/eval-results.md` |
| 10 kasus instruktur | **9/10 → diperbaiki (M12) → 10/10** | `evidence/eval-instruktur.md`, `evidence/eval-ulang-I4-I5.md` |
| Docker | API + UI jalan, percakapan bertahan setelah restart, image tanpa `.env` | `compose.yaml`, `Dockerfile` |

```powershell
# lokal
.\\.venv\\Scripts\\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
.\\.venv\\Scripts\\python.exe -m streamlit run app.py

# atau Docker
docker compose up --build
```

Dokumen lengkap: `README.md`, `docs/architecture.md`, `docs/evaluation.md`, `docs/demo.md`, `docs/UJI-COBA.md`.
""",
]


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "analytics_agent.ipynb"
    nb = json.loads(path.read_text(encoding="utf-8"))
    if any(PENANDA in "".join(c.get("source", [])) for c in nb.get("cells", [])):
        print("Bagian penutup sudah ada; tidak ada perubahan.")
        return
    for teks in SEL:
        nb["cells"].append({"cell_type": "markdown", "metadata": {}, "source": teks.splitlines(keepends=True)})
    path.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Ditambahkan {len(SEL)} sel markdown di akhir {path.name}. Sel lama tidak diubah.")


if __name__ == "__main__":
    main()
