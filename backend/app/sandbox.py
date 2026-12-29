"""Runs SQL that nobody has reviewed, whether it was written by the AI or typed by a visitor.

Text filters on SQL are easy to get around, so the limits are enforced by SQLite itself:
- the file is opened read-only
- an authorizer refuses everything except reading the sales table and calling listed functions
- a deadline stops slow queries, and size limits stop queries that use too much memory
Each upload has its own database file, so there is no other seller's data to reach.
"""

import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

MAX_SQL = 4000
MAX_ROWS = 200
SECONDS = 2.0

FUNCTIONS = {
    "abs", "avg", "coalesce", "count", "date", "dense_rank", "first_value", "group_concat", "ifnull", "iif",
    "instr", "julianday", "lag", "last_value", "lead", "length", "like", "lower", "ltrim", "max", "min", "ntile",
    "nullif", "rank", "replace", "round", "row_number", "rtrim", "strftime", "substr", "substring", "sum", "total",
    "trim", "upper",
}  # fmt: skip


class QueryFailed(Exception):
    """The query was refused or failed. The message is safe to show, and useful to the AI for a second try."""


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[list]
    truncated: bool


def _authorizer(tables: set[str]):
    def authorize(action, first, second, _database, _source) -> int:
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ and first == "sales":
            return sqlite3.SQLITE_OK
        # count(*) on a WITH block is reported as reading its name with no column.
        if action == sqlite3.SQLITE_READ and not second and first not in tables:
            if not (first or "").lower().startswith(("sqlite_", "pragma_")):
                return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and (second or "").lower() in FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    return authorize


def run_sql(path: Path, sql: str, seconds: float = SECONDS) -> Result:
    if len(sql) > MAX_SQL:
        raise QueryFailed("The query is too long.")
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 20_000)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 12)
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        db.set_authorizer(_authorizer(tables))
        deadline = time.monotonic() + seconds
        db.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
        try:
            cursor = db.execute(sql)
            if cursor.description is None:
                raise QueryFailed("Only SELECT queries are allowed.")
            rows = cursor.fetchmany(MAX_ROWS + 1)
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error):
                raise QueryFailed("The query took too long and was stopped.") from error
            raise QueryFailed(f"The query failed: {error}") from error
        except sqlite3.DatabaseError as error:
            if "not authorized" in str(error) or "prohibited" in str(error):
                raise QueryFailed("Only reading the sales table with common functions is allowed.") from error
            raise QueryFailed(f"The query failed: {error}") from error
        except (sqlite3.Warning, ValueError, UnicodeError) as error:
            raise QueryFailed("The query failed: it must be a single SELECT statement.") from error
        columns = [column[0] for column in cursor.description]
    shown = [[round(cell, 2) if isinstance(cell, float) else cell for cell in row] for row in rows[:MAX_ROWS]]
    if any(isinstance(cell, bytes) for row in shown for cell in row):
        raise QueryFailed("The query returned binary data, which cannot be shown.")
    return Result(columns, shown, truncated=len(rows) > MAX_ROWS)
