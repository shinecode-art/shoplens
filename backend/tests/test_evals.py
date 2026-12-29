"""Checks the accuracy test itself: right answers must pass, and wrong ones must not."""

import pytest
from cases import CASES
from run import sample_shop
from score import passed

from app.ask import Answer
from app.sandbox import run_sql


@pytest.fixture(scope="module")
def path(tmp_path_factory):
    return sample_shop(tmp_path_factory.mktemp("shop"))[1]


def answer(sql, path):
    return Answer(answerable=sql is not None, sql=sql or "", explanation="", result=run_sql(path, sql) if sql else None)


def test_reference_answers_pass_and_empty_ones_fail(path):
    assert len({case.id for case in CASES}) == len(CASES) == 20
    for case in CASES:
        assert passed(case, answer(case.sql, path), path), case.id
        wrong = "SELECT 'nothing' FROM sales LIMIT 1" if case.sql is None else None
        assert not passed(case, answer(wrong, path), path), case.id
        if case.sql:
            assert not passed(case, answer("SELECT 1", path), path), case.id


def test_extra_columns_pass_but_wrong_order_or_missing_rows_fail(path):
    case = next(case for case in CASES if case.id == "top-three")
    query = "SELECT {} FROM sales GROUP BY product ORDER BY sum(amount) {} LIMIT {}"
    good = query.format("product, sum(quantity), round(sum(amount), 2)", "DESC", 3)
    assert passed(case, answer(good, path), path)
    assert not passed(case, answer(query.format("product, sum(amount)", "ASC", 3), path), path)
    assert not passed(case, answer(query.format("product, sum(amount)", "DESC", 2), path), path)
