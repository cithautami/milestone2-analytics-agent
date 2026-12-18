# Hasil Evaluasi End-to-End

- Waktu: 2026-12-18 07:18 UTC
- API: `http://127.0.0.1:8000`
- Model: `gpt-6-luna`
- Skor: **2/2 PASS**

| ID | Kategori | Input | Expected | Actual | Status | Alasan gagal |
|---|---|---|---|---|---|---|
| I4 | Instruktur | Tampilkan jumlah kiriman dengan kota tujuan Bandung berdasarkan tanggal order selama Agustus 2026, dikelompokkan per minggu ISO yang dimulai Senin. Batasi semua hitungan hanya pada tanggal di bulan Agustus. | 27 Jul→4; 3 Agu→13; 10 Agu→13; 17 Agu→14; 24 Agu→13; 31 Agu→2; total 59 | outcome=answered \| data_basis=gold.city_daily (bucket mingguan); order_date/metric_date 2026-08-01 sampai sebelum 2026-09-01; filter destination_city = Bandung \| answer=Jumlah kiriman tujuan Bandung berdasarkan tanggal order selama Agustus 2026 (filter 2026-08-01 s.d. sebelum 2026-09-01), dikelompokkan per minggu ISO yang dimulai Senin:  \| Minggu mulai Senin \| Tanggal Agustus yang dihitung \| Jumla | PASS |  |
| I5 | Instruktur | Minggu mana yang paling tinggi tadi, dan berapa selisih jumlah kirimannya serta persentase kenaikannya dibanding minggu tepat sebelumnya? Jangan ubah kota, metrik, atau rentang tanggal. | Minggu 17 Agustus: 14 vs 13 → +1 (7,69%); tetap Bandung | outcome=answered \| data_basis=gold.city_daily (bucket mingguan); order_date/metric_date 2026-08-01 sampai sebelum 2026-09-01; filter destination_city = Bandung \| answer=Minggu tertinggi adalah pekan yang dimulai Senin, 17 Agustus 2026, dengan 14 kiriman tujuan Bandung (tanggal yang dihitung: 17–23 Agustus). Dibanding minggu tepat sebelumnya, 10–16 Agustus dengan 13 kiriman, jumlahnya naik 1 kirima | PASS |  |
