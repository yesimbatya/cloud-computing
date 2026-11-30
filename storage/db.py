"""Small PostgreSQL helpers. No ORM: plain SQL and COPY."""
from __future__ import annotations

import os

import pandas as pd
import psycopg
from psycopg import sql

DEFAULT_URL = "postgresql://impact:impact@localhost:5432/impact"

SCHEMA = """
CREATE TABLE IF NOT EXISTS car_results (
    accession_no TEXT, item_code TEXT, ticker TEXT, day0 DATE, window_days INT,
    car DOUBLE PRECISION, status TEXT, drop_reason TEXT
);
CREATE INDEX IF NOT EXISTS car_results_item_window ON car_results (item_code, window_days);

CREATE TABLE IF NOT EXISTS item_stats (
    item_code TEXT, window_days INT, n INT, mean_car DOUBLE PRECISION, median_car DOUBLE PRECISION,
    mean_abs_car DOUBLE PRECISION, pct_positive DOUBLE PRECISION, t_stat DOUBLE PRECISION,
    small_sample BOOLEAN, PRIMARY KEY (item_code, window_days)
);

ALTER TABLE item_stats ADD COLUMN IF NOT EXISTS std_error DOUBLE PRECISION;
ALTER TABLE item_stats ADD COLUMN IF NOT EXISTS ci95_low DOUBLE PRECISION;
ALTER TABLE item_stats ADD COLUMN IF NOT EXISTS ci95_high DOUBLE PRECISION;

CREATE TABLE IF NOT EXISTS alerts (
    accession_no TEXT, item_code TEXT, ticker TEXT, accepted_at TIMESTAMPTZ, sent_at TIMESTAMPTZ,
    processed_at TIMESTAMPTZ, latency_ms DOUBLE PRECISION, n INT, mean_car DOUBLE PRECISION,
    mean_abs_car DOUBLE PRECISION, t_stat DOUBLE PRECISION, small_sample BOOLEAN
);
-- Upgrade old demo databases, preserving one alert per accession/item.
DELETE FROM alerts a USING alerts b
WHERE a.accession_no = b.accession_no AND a.item_code = b.item_code AND a.ctid > b.ctid;
CREATE UNIQUE INDEX IF NOT EXISTS alerts_identity ON alerts (accession_no, item_code);
CREATE INDEX IF NOT EXISTS alerts_processed_at ON alerts (processed_at DESC);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect(url: str | None = None):
    return psycopg.connect(url or os.environ.get("DATABASE_URL", DEFAULT_URL))


def init_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(SCHEMA)
    conn.commit()


def _python_rows(df: pd.DataFrame):
    clean = df.astype(object).where(df.notna(), None)
    return clean.itertuples(index=False, name=None)


def append_rows(conn, table: str, df: pd.DataFrame) -> None:
    if df.empty:
        return
    cols = sql.SQL(", ").join(map(sql.Identifier, df.columns))
    with conn.transaction(), conn.cursor() as cur:
        if table == "alerts":
            if df[["accession_no", "item_code"]].isna().any().any():
                raise ValueError("null alert identity")
            placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in df.columns)
            cur.executemany(sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (accession_no, item_code) DO NOTHING").format(
                sql.Identifier(table), cols, placeholders), _python_rows(df))
        else:
            with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(table), cols)) as copy:
                for row in _python_rows(df):
                    copy.write_row(row)


def replace_table(conn, table: str, df: pd.DataFrame) -> None:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier(table)))
        append_rows(conn, table, df)


def read_sql(conn, query: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
        cols = [d.name for d in cur.description]
    return pd.DataFrame(rows, columns=cols)


def set_meta(conn, key: str, value: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO meta (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
            (key, value),
        )


def get_meta(conn) -> dict:
    return dict(read_sql(conn, "SELECT key, value FROM meta").itertuples(index=False, name=None))
