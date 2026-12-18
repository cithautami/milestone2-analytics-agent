"""Validator SQL hanya-baca berbasis parser (sqlglot).

Prinsip: DENY BY DEFAULT.
- SQL di-parse menjadi pohon (AST), bukan dicek dengan awalan string "SELECT".
- Setiap jenis node pada pohon harus ada di ALLOWED_NODES. Node lain
  (DELETE, UPDATE, INSERT, COPY, DROP, SELECT INTO, FOR UPDATE, fungsi
  tak dikenal seperti pg_sleep / pg_read_file / dblink) otomatis ditolak.
- Hanya tabel gold.shipment_fact, gold.carrier_daily, gold.city_daily.
- Hanya kolom yang tercantum di gold-contract.md (atau alias buatan kueri).
- LIMIT selalu dipaksa maksimal MAX_ROWS.

Validasi ini adalah lapisan TAMBAHAN. Lapisan utama tetap role Neon
`analytics_reader` yang hanya punya USAGE schema gold + SELECT tabel.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

MAX_SQL_CHARS = 4000
MAX_ROWS = 200

ALLOWED_SCHEMA = "gold"

ALLOWED_TABLES: dict[str, set[str]] = {
    "shipment_fact": {
        "shipment_id",
        "order_date",
        "carrier_id",
        "origin_hub",
        "destination_city",
        "service_level",
        "promised_delivery_at_utc",
        "delivered_at_utc",
        "delivery_status",
        "shipping_fee_idr",
        "refund_amount_idr",
        "exception_note",
    },
    "carrier_daily": {
        "metric_date",
        "carrier_id",
        "shipment_count",
        "delivered_count",
        "on_time_delivered_count",
        "late_delivered_count",
        "in_transit_count",
        "shipping_fee_idr",
        "refund_amount_idr",
    },
    "city_daily": {
        "metric_date",
        "destination_city",
        "shipment_count",
        "delivered_count",
        "on_time_delivered_count",
        "late_delivered_count",
        "in_transit_count",
        "shipping_fee_idr",
        "refund_amount_idr",
    },
}

ALLOWED_COLUMNS: set[str] = set().union(*ALLOWED_TABLES.values())


def _node(name: str):
    """Ambil kelas node sqlglot bila ada di versi yang terpasang."""
    return getattr(exp, name, None)


_ALLOWED_NODE_NAMES = [
    # struktur kueri
    "Select", "From", "Where", "Group", "Having", "Order", "Ordered",
    "Limit", "Offset", "Join", "Subquery", "With", "CTE", "TableAlias",
    "Union", "Distinct", "Window", "PartitionedByProperty",
    # referensi
    "Table", "Column", "Identifier", "Alias", "Star", "Dot",
    # nilai
    "Literal", "Placeholder", "Parameter", "Null", "Boolean", "Tuple",
    "Interval", "Var", "DataType", "DataTypeParam", "Paren",
    # logika & perbandingan
    "And", "Or", "Not", "EQ", "NEQ", "GT", "GTE", "LT", "LTE", "Is",
    "In", "Between", "Like", "ILike", "Case", "If", "Filter",
    # aritmetika
    "Add", "Sub", "Mul", "Div", "Mod", "Neg", "IntDiv", "SafeDivide",
    # agregat & fungsi aman
    "Count", "Sum", "Avg", "Min", "Max", "Round", "Coalesce", "Nullif",
    "Cast", "TryCast", "Abs", "Floor", "Ceil", "Greatest", "Least",
    "Lower", "Upper", "Trim", "Length", "Concat", "DPipe",
    "TimestampTrunc", "DateTrunc", "Extract", "TimeToStr", "ToChar",
    "CurrentDate", "Date", "DateAdd", "DateSub", "DateDiff",
    "RowNumber", "Rank", "DenseRank", "Lag", "Lead",
    "WithinGroup", "PercentileCont", "Distinct",
]

ALLOWED_NODES: tuple[type, ...] = tuple(
    cls for cls in (_node(name) for name in _ALLOWED_NODE_NAMES) if cls is not None
)


class SQLRejected(ValueError):
    """SQL ditolak sebelum dikirim ke database."""


@dataclass(frozen=True)
class ValidatedSQL:
    sql: str
    tables: tuple[str, ...]


def validate_sql(
    sql: str, *, max_rows: int = MAX_ROWS, allow_placeholders: bool = True
) -> ValidatedSQL:
    """Validasi SQL dan kembalikan SQL yang sudah diberi LIMIT aman.

    Raise SQLRejected dengan pesan aman bila tidak lolos.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise SQLRejected("SQL kosong.")
    if len(sql) > MAX_SQL_CHARS:
        raise SQLRejected("SQL terlalu panjang.")

    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except ParseError:
        raise SQLRejected("SQL tidak dapat diparse.") from None

    if len(statements) != 1:
        raise SQLRejected("Hanya satu pernyataan SQL yang diizinkan.")

    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLRejected("Hanya pernyataan SELECT yang diizinkan.")

    # 1) Semua jenis node harus ada di allowlist
    for node in tree.walk():
        if not isinstance(node, ALLOWED_NODES):
            raise SQLRejected(
                f"Operasi atau fungsi tidak diizinkan: {type(node).__name__}."
            )

    if not allow_placeholders and any(
        isinstance(n, (exp.Placeholder, exp.Parameter)) for n in tree.walk()
    ):
        raise SQLRejected("Tulis nilai filter langsung; placeholder tidak didukung di sini.")

    # 2) Tabel: hanya gold.<allowlist> atau nama CTE yang didefinisikan
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    used_tables: list[str] = []
    for table in tree.find_all(exp.Table):
        name = (table.name or "").lower()
        schema = (table.db or "").lower()
        if table.catalog:
            raise SQLRejected("Referensi database lain tidak diizinkan.")
        if not schema and name in cte_names:
            continue
        if schema != ALLOWED_SCHEMA:
            raise SQLRejected("Hanya schema gold yang diizinkan.")
        if name not in ALLOWED_TABLES:
            raise SQLRejected(f"Tabel gold.{name} tidak ada di allowlist.")
        used_tables.append(f"{schema}.{name}")

    if not used_tables:
        raise SQLRejected("Kueri harus membaca minimal satu tabel Gold.")

    # 3) Kolom: harus kolom kontrak Gold atau alias buatan kueri
    aliases = {a.alias.lower() for a in tree.find_all(exp.Alias) if a.alias}
    aliases |= {
        col.name.lower()
        for ta in tree.find_all(exp.TableAlias)
        for col in ta.columns
    }
    table_aliases = {
        t.alias.lower() for t in tree.find_all(exp.Table) if t.alias
    } | {s.alias.lower() for s in tree.find_all(exp.Subquery) if s.alias}
    table_aliases |= set(ALLOWED_TABLES) | cte_names

    for column in tree.find_all(exp.Column):
        name = column.name.lower()
        qualifier = (column.table or "").lower()
        if qualifier and qualifier not in table_aliases:
            raise SQLRejected("Kualifikasi kolom tidak dikenal.")
        if name in ALLOWED_COLUMNS or name in aliases:
            continue
        raise SQLRejected(f"Kolom {name} tidak ada di kontrak Gold.")

    # 4) Paksa batas baris
    limit = tree.args.get("limit")
    limit_value = None
    if limit is not None:
        literal = limit.expression if hasattr(limit, "expression") else None
        if isinstance(literal, exp.Literal) and literal.is_int:
            limit_value = int(literal.this)
    if limit_value is None or limit_value > max_rows:
        tree = tree.limit(max_rows, copy=True)

    return ValidatedSQL(
        sql=tree.sql(dialect="postgres"),
        tables=tuple(sorted(set(used_tables))),
    )
