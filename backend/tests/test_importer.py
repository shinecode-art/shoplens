import io
from datetime import datetime

import pytest
from openpyxl import Workbook

from app.importer import ImportFailed, clean_rows, guess_mapping, parse_date, parse_number, read_table


def load(text: str | bytes):
    data = text.encode() if isinstance(text, str) else text
    headers, body = read_table(data, 1000)
    return clean_rows(body, guess_mapping(headers))


def test_columns_are_recognised_in_english_and_malay():
    headers = ["No.", "Order ID", "Order Status", "Order Date", "Product Name", "Qty", "Unit Price", "Total Amount"]
    assert guess_mapping(headers) == {
        "status": 2, "order_id": 1, "sold_on": 3, "quantity": 5, "channel": None, "product": 4, "amount": 7,
    }  # fmt: skip
    assert guess_mapping(["Tarikh", "Nama Produk", "Kuantiti", "Jumlah", "Saluran"]) == {
        "status": None, "order_id": None, "sold_on": 0, "quantity": 2, "channel": 4, "product": 1, "amount": 3,
    }  # fmt: skip


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("RM 1,234.50", 1234.5), ("12", 12), ("-5.00", -5), ("(5.00)", -5), ("-(5.00)", -5), (7, 7), ("1,234,567", 1234567),
        ("5.00-", -5), ("RM 1,234.50-", -1234.5), ("(5.00", None), ("5.00)", None), ("--5", None), ("-5-", None),
        ("1.234,50", None), ("12,34", None), ("abc", None), ("", None), (None, None), (True, None), (float("nan"), None),
    ],
)  # fmt: skip
def test_numbers(value, expected):
    assert parse_number(value) == expected


@pytest.mark.parametrize(
    ("value", "month_first", "expected"),
    [
        ("2026-03-04 10:15", False, "2026-03-04"),
        ("03/04/2026", False, "2026-04-03"),
        ("03/04/2026", True, "2026-03-04"),
        ("3-4-26", False, "2026-04-03"),
        ("4 Mar 2026", False, "2026-03-04"),
        (datetime(2026, 3, 4, 9), False, "2026-03-04"),
        ("31/02/2026", False, None),
        ("soon", False, None),
        (None, False, None),
    ],
)
def test_dates(value, month_first, expected):
    assert parse_date(value, month_first) == expected


def test_date_order_comes_from_the_whole_column():
    rows, report = load("Date,Product,Total\n01/02/2026,A,1\n01/25/2026,B,1\n")
    assert [row[1] for row in rows] == ["2026-01-02", "2026-01-25"]
    assert not report.dates_assumed_day_first

    rows, report = load("Date,Product,Total\n01/02/2026,A,1\n")
    assert rows[0][1] == "2026-02-01"
    assert report.dates_assumed_day_first

    with pytest.raises(ImportFailed, match="mixes"):
        load("Date,Product,Total\n25/01/2026,A,1\n01/25/2026,B,1\n")


def test_every_row_left_out_is_reported():
    rows, report = load(
        "My shop export\n\nDate;Product;Total;Qty;Status\n"
        "2026-01-01;A;RM 10.00;1;Completed\n"
        "2026-01-02;B;RM 10.00;1;Cancelled by buyer\n"
        "someday;C;10;1;Completed\n"
        "2026-01-03;;10;1;Completed\n"
        "2026-01-03;D;free;1;Completed\n"
        "2026-01-03;D;10;?;Completed\n"
    )
    assert len(rows) == 1
    assert report.as_dict() == {
        "imported": 1,
        "skipped": {
            "No readable date": 1,
            "No product name": 1,
            "No readable amount": 1,
            "No readable quantity": 1,
        },
        "excluded": {"Cancelled by buyer": 1},
        "dates_assumed_day_first": False,
    }


def test_excel():
    book = Workbook()
    book.active.append(["Order ID", "Date", "Product", "Total"])
    book.active.append([1001.0, datetime(2026, 5, 6), "Kaya", 14.5])
    out = io.BytesIO()
    book.save(out)
    rows, _ = load(out.getvalue())
    assert rows == [("1001", "2026-05-06", "Kaya", None, 14.5, None)]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "No table"),
        (b"just text", "No table"),
        (b"Date,Product,Total\n", "no rows"),
        (b"PK\x03\x04broken", "could not be read"),
        (b"\xd0\xcf\x11\xe0\x00\x00", "not a CSV"),
        (b"Date,Product,Total\n" + b"2026-01-01,A,1\n" * 1001, "more than"),
        (b"Date,Product,Total\nx,y,z\n", "No usable rows"),
        (b"One,Two,Three\n1,2,3\n", "Choose a column"),
    ],
)
def test_unusable_files(data, message):
    with pytest.raises(ImportFailed, match=message):
        load(data)


def test_a_column_cannot_be_used_twice():
    with pytest.raises(ImportFailed, match="twice"):
        clean_rows([["2026-01-01", "A", "1"]], {"sold_on": 0, "product": 1, "amount": 2, "quantity": 2})


def test_tabs_and_older_windows_text_are_read():
    rows, _ = load("Date\tProduct\tTotal\n2026-01-01\tCafé, large\t5\n".encode("cp1252"))
    assert rows == [(None, "2026-01-01", "Café, large", None, 5.0, None)]


def test_excel_files_that_unpack_too_large_are_refused(monkeypatch):
    out = io.BytesIO()
    Workbook().save(out)
    monkeypatch.setattr("app.importer.MAX_UNZIPPED", 100)
    with pytest.raises(ImportFailed, match="too large once unpacked"):
        read_table(out.getvalue(), 1000)
