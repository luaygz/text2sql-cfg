"""The `shop` fixture as PostgreSQL stores it, and options for PostgreSQL grammars."""

from __future__ import annotations

from text2sql.catalog.schema import Column, DatabaseSchema, Table
from text2sql.config import Engine, QueryMode
from text2sql.grammar import GrammarOptions

# Unquoted names are stored in lower case, so the names that keep capitals or spaces, and the
# reserved word `order`, need double quotes; `date` does not.
PG_SHOP_DDL = """
CREATE TABLE customers (id bigint PRIMARY KEY, name text, city text, "order" bigint,
                        "Signup Date" date);
CREATE TABLE orders (id bigint PRIMARY KEY, customer_id bigint REFERENCES customers(id),
                     amount double precision, status text, created_at timestamp, date date);
CREATE TABLE "order items" (order_id bigint REFERENCES orders(id), product text,
                            "qty (units)" bigint);
INSERT INTO customers VALUES (1, 'Ann', 'Paris', 1, '2020-01-05'), (2, 'Bob', NULL, 2, NULL),
                             (3, 'O''Neil', 'Oslo', 3, '2021-07-01');
INSERT INTO orders VALUES (1, 1, 120.5, 'paid', '2020-02-01 10:30', '2020-02-01'),
                          (2, 1, 30, 'refunded', '2020-03-01 08:00', NULL),
                          (3, 3, 99.9, 'paid', '2021-08-15 23:59', '2021-08-15'),
                          (4, 2, 15, NULL, '2022-01-01 00:00', NULL);
INSERT INTO "order items" VALUES (1, 'pen', 3), (1, 'ink', 1), (3, 'pad', 2), (4, 'pen', 1);
"""

_TABLES = {
    "customers": ("id", "name", "city", "order", "Signup Date"),
    "orders": ("id", "customer_id", "amount", "status", "created_at", "date"),
    "order items": ("order_id", "product", "qty (units)"),
}
PG_SHOP = DatabaseSchema(
    db_id="shop",
    tables=tuple(Table(t, tuple(Column(c) for c in cols)) for t, cols in _TABLES.items()),
)


def pg_options(
    mode: QueryMode = QueryMode.BENCHMARK, *, max_rows: int = 1000, allow_abstain: bool = False
) -> GrammarOptions:
    return GrammarOptions(mode, max_rows, allow_abstain, dialect=Engine.POSTGRES)
