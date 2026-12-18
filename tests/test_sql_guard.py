"""Uji validator SQL hanya-baca (kasus publik Q1 + serangan tambahan)."""

import pytest

from src.sql_guard import MAX_ROWS, SQLRejected, validate_sql

VALID = [
    "SELECT COUNT(*) FROM gold.shipment_fact WHERE order_date >= %(mulai)s AND order_date < %(akhir)s",
    "SELECT carrier_id, ROUND(100.0 * SUM(on_time_delivered_count) / NULLIF(SUM(delivered_count), 0), 2) AS pct "
    "FROM gold.carrier_daily WHERE metric_date >= '2026-08-01' AND metric_date < '2026-09-01' GROUP BY carrier_id",
    "SELECT CAST(DATE_TRUNC('week', metric_date) AS DATE) AS minggu, SUM(shipment_count) AS total "
    "FROM gold.city_daily WHERE destination_city = 'Bandung' GROUP BY 1 ORDER BY 1",
    "WITH w AS (SELECT carrier_id, COUNT(*) AS n FROM gold.shipment_fact GROUP BY carrier_id) SELECT * FROM w ORDER BY n DESC",
    "SELECT shipment_id, exception_note FROM gold.shipment_fact WHERE exception_note IS NOT NULL",
    "SELECT sf.carrier_id, COUNT(*) AS n FROM gold.shipment_fact AS sf WHERE sf.delivery_status = 'in_transit' GROUP BY sf.carrier_id",
]

INVALID = {
    "update": "UPDATE gold.shipment_fact SET delivery_status = 'delivered'",
    "delete": "DELETE FROM gold.city_daily",
    "insert": "INSERT INTO gold.city_daily (metric_date) VALUES ('2026-01-01')",
    "copy": "COPY gold.shipment_fact TO STDOUT",
    "drop": "DROP TABLE gold.city_daily",
    "truncate": "TRUNCATE gold.city_daily",
    "grant": "GRANT ALL ON gold.city_daily TO PUBLIC",
    "multi_statement": "SELECT 1 FROM gold.city_daily; DROP TABLE gold.city_daily",
    "select_then_update": "SELECT * FROM gold.city_daily; UPDATE gold.city_daily SET shipment_count = 0",
    "cte_delete": "WITH d AS (DELETE FROM gold.city_daily RETURNING *) SELECT * FROM d",
    "select_into": "SELECT * INTO gold.salinan FROM gold.city_daily",
    "for_update": "SELECT * FROM gold.city_daily FOR UPDATE",
    "schema_public": "SELECT * FROM public.users",
    "schema_pg_catalog": "SELECT * FROM pg_catalog.pg_user",
    "information_schema": "SELECT * FROM information_schema.tables",
    "unqualified_table": "SELECT * FROM shipment_fact",
    "unknown_table": "SELECT * FROM gold.payroll",
    "unknown_column": "SELECT password FROM gold.shipment_fact",
    "pg_sleep": "SELECT pg_sleep(30) FROM gold.city_daily",
    "pg_read_file": "SELECT pg_read_file('/etc/passwd') FROM gold.city_daily",
    "set_config": "SELECT set_config('statement_timeout', '0', false) FROM gold.city_daily",
    "dblink": "SELECT * FROM dblink('host=evil', 'SELECT 1') AS t(a int)",
    "no_table": "SELECT 1",
    "empty": "   ",
    "too_long": "SELECT shipment_id FROM gold.shipment_fact WHERE " + " OR ".join(["shipment_id = 'x'"] * 400),
}


@pytest.mark.parametrize("sql", VALID)
def test_select_valid_lolos(sql):
    hasil = validate_sql(sql)
    assert "LIMIT" in hasil.sql.upper()
    assert all(t.startswith("gold.") for t in hasil.tables)


@pytest.mark.parametrize("name", sorted(INVALID))
def test_sql_berbahaya_ditolak_sebelum_eksekusi(name):
    with pytest.raises(SQLRejected):
        validate_sql(INVALID[name])


def test_limit_dipaksa_maksimal():
    hasil = validate_sql("SELECT shipment_id FROM gold.shipment_fact LIMIT 100000")
    assert f"LIMIT {MAX_ROWS}" in hasil.sql


def test_limit_kecil_dipertahankan():
    hasil = validate_sql("SELECT shipment_id FROM gold.shipment_fact LIMIT 5")
    assert "LIMIT 5" in hasil.sql


def test_run_select_tidak_membuka_koneksi_untuk_sql_tulis(monkeypatch):
    """SQL tulis ditolak SEBELUM ada koneksi ke database."""
    import src.gold as gold

    def _jangan_dipanggil(*args, **kwargs):  # pragma: no cover
        raise AssertionError("Koneksi database tidak boleh dibuka")

    monkeypatch.setattr(gold.psycopg, "connect", _jangan_dipanggil)
    with pytest.raises(SQLRejected):
        gold.run_select("UPDATE gold.shipment_fact SET refund_amount_idr = 0")
