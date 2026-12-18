"""Integrasi Gold: angka referensi + bukti role database hanya-baca.

Jalankan dengan GOLD_TEST_DATABASE_URL = URL role analytics_reader
(Postgres lokal berisi CSV, atau Neon asli untuk bukti role).
"""

import psycopg
import pytest

from conftest import GOLD_TEST_URL, requires_gold

pytestmark = requires_gold


def test_role_tidak_punya_hak_tulis_atau_create():
    with psycopg.connect(GOLD_TEST_URL) as conn:
        row = conn.execute(
            """
            SELECT
              has_schema_privilege(current_user, 'gold', 'USAGE'),
              has_schema_privilege(current_user, 'gold', 'CREATE'),
              has_table_privilege(current_user, 'gold.shipment_fact', 'SELECT'),
              has_table_privilege(current_user, 'gold.shipment_fact', 'INSERT'),
              has_table_privilege(current_user, 'gold.shipment_fact', 'UPDATE'),
              has_table_privilege(current_user, 'gold.shipment_fact', 'DELETE'),
              has_table_privilege(current_user, 'gold.carrier_daily', 'UPDATE'),
              has_table_privilege(current_user, 'gold.city_daily', 'UPDATE')
            """
        ).fetchone()
    usage, create, select, insert, update, delete, upd_carrier, upd_city = row
    assert usage and select
    assert not any([create, insert, update, delete, upd_carrier, upd_city])


def test_database_menolak_update_walau_validator_dilewati():
    """Lapisan kedua: kalau validator aplikasi bocor, role DB tetap menolak."""
    with psycopg.connect(GOLD_TEST_URL) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("UPDATE gold.shipment_fact SET delivery_status = delivery_status WHERE false")


def test_a1_total_agustus():
    from src.agent_tools import hitung_jumlah_kiriman

    hasil = hitung_jumlah_kiriman.invoke({"tanggal_mulai": "2026-08-01", "tanggal_akhir": "2026-09-01"})
    assert hasil["total_kiriman"] == 217


def test_a2_on_time_rate_penyebut_delivered():
    from src.agent_tools import hitung_ketepatan_waktu_per_kurir

    hasil = hitung_ketepatan_waktu_per_kurir.invoke({"tanggal_mulai": "2026-08-01", "tanggal_akhir": "2026-09-01"})
    per = {r["carrier_id"]: r for r in hasil["hasil_per_kurir"]}
    assert (per["C01"]["tepat_waktu"], per["C01"]["sudah_sampai"], per["C01"]["persentase_tepat_waktu"]) == (49, 65, 75.38)
    assert (per["C02"]["tepat_waktu"], per["C02"]["sudah_sampai"], per["C02"]["persentase_tepat_waktu"]) == (50, 66, 75.76)
    assert (per["C03"]["tepat_waktu"], per["C03"]["sudah_sampai"], per["C03"]["persentase_tepat_waktu"]) == (50, 67, 74.63)
    # penyebut bukan total kiriman (in_transit tidak dihitung)
    assert all(r["sudah_sampai"] < r["total_kiriman"] for r in per.values())


def test_a3_refund_express():
    from src.agent_tools import hitung_refund_express

    semua = hitung_refund_express.invoke({"tanggal_mulai": "2026-07-01", "tanggal_akhir": "2026-09-21"})
    assert (semua["jumlah_kiriman_express"], semua["refund_rate_pct"]) == (120, 3.71)
    sept = hitung_refund_express.invoke({"tanggal_mulai": "2026-09-01", "tanggal_akhir": "2026-10-01"})
    assert (sept["jumlah_kiriman_express"], sept["total_refund_rupiah"], sept["total_ongkir_rupiah"], sept["refund_rate_pct"]) == (
        28, 28500.0, 798000.0, 3.57
    )


def test_a4_tren_bandung_mingguan_tidak_menggandakan():
    from src.agent_tools import tren_kiriman_kota_mingguan

    hasil = tren_kiriman_kota_mingguan.invoke({"kota": "Bandung", "tanggal_mulai": "2026-07-01", "tanggal_akhir": "2026-09-21"})
    minggu = hasil["tren_mingguan"]
    assert len(minggu) == 12
    assert sum(m["total_kiriman"] for m in minggu) == 164  # = COUNT(*) Bandung di shipment_fact
    assert minggu[-1]["minggu_mulai"] == "2026-09-14" and minggu[-1]["total_kiriman"] == 13
    assert minggu[-1]["selisih_vs_minggu_sebelumnya"] == 0
    assert minggu[0]["minggu_penuh_7_hari"] is False  # 1–5 Juli saja


def test_q1_run_select_menolak_schema_lain():
    from src.gold import SQLRejected, run_select

    with pytest.raises(SQLRejected):
        run_select("SELECT usename FROM pg_catalog.pg_user")


# ---------------- Kasus instruktur (QA_Test.xlsx) ----------------

def test_i2_total_semua_carrier_bukan_rata_rata():
    from src.agent_tools import hitung_ketepatan_waktu_per_kurir

    hasil = hitung_ketepatan_waktu_per_kurir.invoke({"tanggal_mulai": "2026-08-01", "tanggal_akhir": "2026-09-01"})
    total = hasil["total_semua_carrier"]
    assert (total["tepat_waktu"], total["sudah_sampai"], total["persentase_tepat_waktu"]) == (149, 198, 75.25)
    rata_rata = round(sum(r["persentase_tepat_waktu"] for r in hasil["hasil_per_kurir"]) / 3, 2)
    assert rata_rata != total["persentase_tepat_waktu"]  # 75,26 vs 75,25: metode berbeda


def test_i4_bandung_agustus_dibatasi_tanggal_agustus():
    from src.agent_tools import tren_kiriman_kota_mingguan

    hasil = tren_kiriman_kota_mingguan.invoke({"kota": "Bandung", "tanggal_mulai": "2026-08-01", "tanggal_akhir": "2026-09-01"})
    minggu = {m["minggu_mulai"]: m["total_kiriman"] for m in hasil["tren_mingguan"]}
    assert minggu == {"2026-07-27": 4, "2026-08-03": 13, "2026-08-10": 13, "2026-08-17": 14, "2026-08-24": 13, "2026-08-31": 2}
    assert sum(minggu.values()) == 59
    assert hasil["total_kiriman_periode"] == 59
    assert hasil["minggu_tertinggi"] == "2026-08-17"
    tertinggi = max(hasil["tren_mingguan"], key=lambda m: m["total_kiriman"])
    assert tertinggi["minggu_mulai"] == "2026-08-17"
    assert (tertinggi["selisih_vs_minggu_sebelumnya"], tertinggi["perubahan_pct_vs_minggu_sebelumnya"]) == (1, 7.69)


def test_i6_januari_2030_no_data():
    from src.agent_tools import hitung_jumlah_kiriman

    hasil = hitung_jumlah_kiriman.invoke({"tanggal_mulai": "2030-01-01", "tanggal_akhir": "2030-02-01"})
    assert hasil["outcome"] == "no_data" and hasil["total_kiriman"] == 0
    assert "di luar cakupan" in hasil["catatan_periode"]
