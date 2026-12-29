"""Each attack here must be stopped by SQLite, not by looking at the text of the query."""

import sqlite3
import time
from contextlib import closing

import pytest

from app.sandbox import MAX_ROWS, QueryFailed, run_sql
from app.store import SCHEMA


@pytest.fixture
def path(tmp_path):
    file = tmp_path / "shop.db"
    with closing(sqlite3.connect(file)) as db, db:
        db.execute(SCHEMA)
        db.execute("CREATE TABLE secrets (value TEXT)")
        db.execute("INSERT INTO secrets VALUES ('hidden')")
        db.executemany(
            "INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?)",
            [(f"A{i}", f"2026-0{1 + i % 3}-01", f"Product {i % 5}", 1, 10.0, "Shop") for i in range(300)],
        )
    return file


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM sales",
        "SELECT product, sum(amount) AS total FROM sales GROUP BY product HAVING total > 1 ORDER BY total DESC LIMIT 3",
        "WITH m AS (SELECT strftime('%Y-%m', sold_on) AS month, sum(amount) AS s FROM sales GROUP BY 1) "
        "SELECT month, s - lag(s) OVER (ORDER BY month) FROM m",
        "SELECT count(*) FROM (SELECT DISTINCT product FROM sales WHERE lower(product) LIKE '%product%')",
        "WITH p AS (SELECT DISTINCT product FROM sales) SELECT count(*) FROM p",
        "SELECT a.product FROM sales a JOIN sales b ON a.order_id = b.order_id LIMIT 1",
    ],
)
def test_ordinary_questions_work(path, sql):
    assert run_sql(path, sql).rows


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM sales",
        "UPDATE sales SET amount = 0",
        "INSERT INTO sales (sold_on, product, amount) VALUES ('2026-01-01', 'x', 1)",
        "DROP TABLE sales",
        "CREATE TEMP TABLE t AS SELECT * FROM sales",
        "SELECT * FROM secrets",
        "SELECT count(*) FROM secrets",
        "SELECT count(*) FROM sqlite_master",
        "SELECT count(*) FROM pragma_database_list",
        "SELECT (SELECT value FROM secrets)",
        "WITH sales AS (SELECT value FROM secrets) SELECT * FROM sales",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM pragma_table_info('sales')",
        "PRAGMA database_list",
        "ATTACH DATABASE 'other.db' AS other",
        "VACUUM INTO 'copy.db'",
        "SELECT load_extension('evil')",
        "SELECT randomblob(1000000000)",
        "SELECT printf('%1000000000d', 1)",
        "SELECT * FROM sales; DELETE FROM sales",
        "BEGIN",
        "",
        "-- nothing",
        "SELECT \x00",
        "SELECT x'00ff'",
        "not sql at all",
    ],
)
def test_everything_else_is_refused(path, sql):
    before = path.read_bytes()
    with pytest.raises(QueryFailed):
        run_sql(path, sql)
    assert path.read_bytes() == before
    assert [file.name for file in path.parent.iterdir()] == ["shop.db"]


@pytest.mark.parametrize(
    "sql",
    [
        "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT count(*) FROM n",
        "SELECT count(*) FROM sales a, sales b, sales c, sales d",
    ],
)
def test_slow_queries_are_stopped(path, sql):
    started = time.monotonic()
    with pytest.raises(QueryFailed, match="too long"):
        run_sql(path, sql, seconds=0.3)
    assert time.monotonic() - started < 2


def test_long_results_are_cut_and_say_so(path):
    result = run_sql(path, "SELECT order_id FROM sales")
    assert len(result.rows) == MAX_ROWS
    assert result.truncated
