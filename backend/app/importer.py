"""Turns a seller's CSV or Excel export into clean rows.

Nothing is dropped silently: every row left out is counted and reported with a reason.
"""

import csv
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook

FIELDS = ("sold_on", "product", "amount", "quantity", "order_id", "channel", "status")
REQUIRED = ("sold_on", "product", "amount")

# Header words in English and Malay, best match first.
KEYWORDS = {
    "sold_on": ["order date", "tarikh pesanan", "sale date", "date", "tarikh", "created", "order time", "paid time"],
    "product": ["product name", "nama produk", "item name", "product", "produk", "item", "barang"],
    "amount": ["total amount", "jumlah harga", "order total", "total", "amount", "jumlah", "revenue", "sales", "paid"],
    "quantity": ["quantity", "qty", "kuantiti", "units"],
    "order_id": ["order id", "order no", "order number", "no pesanan", "order sn", "invoice"],
    "channel": ["channel", "saluran", "platform", "marketplace"],
    "status": ["order status", "status pesanan", "status"],
}
LEFT_OUT = re.compile(r"cancel|refund|return|unpaid|fail|batal|pulang", re.I)
MAX_COLUMNS = 100
MAX_UNZIPPED = 150 * 1024 * 1024


class ImportFailed(Exception):
    """The file cannot be used. The message is safe to show to the user."""


@dataclass
class Report:
    imported: int = 0
    skipped: Counter = field(default_factory=Counter)  # reason -> rows
    excluded: Counter = field(default_factory=Counter)  # order status -> rows
    dates_assumed_day_first: bool = False

    def as_dict(self) -> dict:
        return {
            "imported": self.imported,
            "skipped": dict(self.skipped),
            "excluded": dict(self.excluded),
            "dates_assumed_day_first": self.dates_assumed_day_first,
        }


def read_table(data: bytes, max_rows: int) -> tuple[list[str], list[list]]:
    rows = _read_excel(data, max_rows) if data.startswith(b"PK") else _read_csv(data, max_rows)
    # Exports often start with a title line, so the header is the first row with several filled cells.
    start = next((i for i, row in enumerate(rows[:20]) if sum(_filled(cell) for cell in row) >= 3), None)
    if start is None:
        raise ImportFailed("No table was found. The file needs a header row with at least three columns.")
    headers = [str(cell).strip() if _filled(cell) else "" for cell in rows[start]][:MAX_COLUMNS]
    body = [row[:MAX_COLUMNS] for row in rows[start + 1 :] if any(_filled(cell) for cell in row)]
    if not body:
        raise ImportFailed("The file has a header but no rows.")
    if len(body) > max_rows:
        raise ImportFailed(f"The file has more than {max_rows:,} rows.")
    return headers, body


def _filled(cell) -> bool:
    return cell is not None and str(cell).strip() != ""


def _read_excel(data: bytes, max_rows: int) -> list[list]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
                raise ImportFailed("The file is too large once unpacked.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            sheet = book.worksheets[0]
            return [list(row) for row in sheet.iter_rows(max_row=max_rows + 30, max_col=MAX_COLUMNS, values_only=True)]
        finally:
            book.close()
    except ImportFailed:
        raise
    except Exception as error:  # openpyxl raises many types on damaged files
        raise ImportFailed("This Excel file could not be read. Try saving it as CSV.") from error


def _read_csv(data: bytes, max_rows: int) -> list[list]:
    if b"\x00" in data[:4096]:
        raise ImportFailed("This is not a CSV or .xlsx file. Older .xls files must be saved as .xlsx first.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    first_lines = "\n".join(text.splitlines()[:10])
    delimiter = max(",;\t", key=first_lines.count)
    rows = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            rows.append(row)
            if len(rows) > max_rows + 30:
                break
    except csv.Error as error:
        raise ImportFailed("This CSV file could not be read.") from error
    return rows


def guess_mapping(headers: list[str]) -> dict[str, int | None]:
    names = [re.sub(r"[^a-z0-9]+", " ", header.lower()).strip() for header in headers]
    mapping: dict[str, int | None] = dict.fromkeys(FIELDS)
    used: set[int] = set()
    # Specific fields go first, so that "Order Status" is not taken for something else.
    for name in ("status", "order_id", "sold_on", "quantity", "channel", "product", "amount"):
        found = None
        for word in KEYWORDS[name]:
            free = [i for i in range(len(names)) if i not in used]
            found = next((i for i in free if names[i] == word), None)
            if found is None:
                found = next((i for i in free if re.search(rf"\b{word}\b", names[i])), None)
            if found is not None:
                used.add(found)
                break
        mapping[name] = found
    return mapping


# Some programs write the minus sign last, as in 5.00-, and others use brackets.
_NUMBER = re.compile(r"(-?)(\(?)((?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d+)?)(\)?)(-?)")


def parse_number(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value) if abs(value) < 1e12 else None
    match = _NUMBER.fullmatch(re.sub(r"(?i)rm|myr|\s", "", str(value)))
    if not match:
        return None
    minus, opened, digits, closed, last_minus = match.groups()
    if bool(opened) != bool(closed) or (minus and last_minus):
        return None
    number = float(digits.replace(",", ""))
    return -number if minus or opened or last_minus else number


_NUMERIC_DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)")
_ISO_DATE = re.compile(r"(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})(?!\d)")


def month_comes_first(values: list) -> bool | None:
    """Looks at the whole column. Returns None when every date could be read both ways."""
    day_first = month_first = False
    for value in values:
        match = _NUMERIC_DATE.match(str(value).strip()) if isinstance(value, str) else None
        if match:
            day_first |= int(match[1]) > 12
            month_first |= int(match[2]) > 12
    if day_first and month_first:
        raise ImportFailed("The date column mixes day/month and month/day. Use one format for all rows.")
    return True if month_first else False if day_first else None


def parse_date(value, month_first: bool) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value or "").strip()
    try:
        if match := _ISO_DATE.match(text):
            return date(int(match[1]), int(match[2]), int(match[3])).isoformat()
        if match := _NUMERIC_DATE.match(text):
            first, second, year = int(match[1]), int(match[2]), int(match[3])
            day, month = (second, first) if month_first else (first, second)
            return date(year + 2000 if year < 100 else year, month, day).isoformat()
    except ValueError:
        return None
    for pattern in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return None


def clean_rows(body: list[list], mapping: dict[str, int | None]) -> tuple[list[tuple], Report]:
    """Returns rows in the order: order_id, sold_on, product, quantity, amount, channel."""
    chosen = [index for index in mapping.values() if index is not None]
    if any(mapping.get(name) is None for name in REQUIRED):
        raise ImportFailed("Choose a column for the date, the product and the amount.")
    if len(set(chosen)) != len(chosen):
        raise ImportFailed("The same column was chosen twice.")

    def cell(row: list, name: str):
        index = mapping.get(name)
        return row[index] if index is not None and 0 <= index < len(row) else None

    def text(row: list, name: str) -> str | None:
        value = cell(row, name)
        if isinstance(value, float) and value.is_integer():
            value = int(value)  # Excel stores order numbers as 1001.0
        return str(value).strip()[:300] if _filled(value) else None

    numeric_dates = [cell(row, "sold_on") for row in body]
    order = month_comes_first(numeric_dates)
    report = Report(
        dates_assumed_day_first=order is None
        and any(isinstance(value, str) and _NUMERIC_DATE.match(value.strip()) for value in numeric_dates)
    )

    rows = []
    for row in body:
        status = text(row, "status")
        if status and LEFT_OUT.search(status):
            report.excluded[status[:60]] += 1
            continue
        sold_on = parse_date(cell(row, "sold_on"), month_first=bool(order))
        product = text(row, "product")
        amount = parse_number(cell(row, "amount"))
        quantity = parse_number(cell(row, "quantity"))
        if sold_on is None:
            report.skipped["No readable date"] += 1
        elif product is None:
            report.skipped["No product name"] += 1
        elif amount is None:
            report.skipped["No readable amount"] += 1
        elif mapping.get("quantity") is not None and quantity is None:
            report.skipped["No readable quantity"] += 1
        else:
            rows.append((text(row, "order_id"), sold_on, product, quantity, amount, text(row, "channel")))
    if not rows:
        raise ImportFailed("No usable rows were found. Check that the right columns were chosen.")
    report.imported = len(rows)
    return rows, report
