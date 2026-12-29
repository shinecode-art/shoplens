"""Grades an answer by comparing results, not SQL text, because many different queries are correct."""

from pathlib import Path

from cases import Case

from app.ask import Answer
from app.sandbox import run_sql


def _same(expected, actual) -> bool:
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return abs(expected - actual) <= max(0.051, 1e-6 * abs(expected))  # allows rounding to one decimal
    return expected == actual


def _covers(expected: list, actual: list) -> bool:
    """Every expected value is in the row. Extra columns are fine."""
    left = list(actual)
    for value in expected:
        match = next((i for i, cell in enumerate(left) if _same(value, cell)), None)
        if match is None:
            return False
        left.pop(match)
    return True


def passed(case: Case, answer: Answer, path: Path) -> bool:
    if case.sql is None:
        return not answer.answerable
    if not answer.answerable or answer.result is None:
        return False
    expected, actual = run_sql(path, case.sql).rows, [list(row) for row in answer.result.rows]
    if len(expected) != len(actual):
        return False
    if case.ordered:
        return all(_covers(want, got) for want, got in zip(expected, actual, strict=True))
    for want in expected:
        match = next((i for i, got in enumerate(actual) if _covers(want, got)), None)
        if match is None:
            return False
        actual.pop(match)
    return True
