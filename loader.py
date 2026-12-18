"""Read and check the uploaded Excel workbook or CSV files."""
import csv
import io
import math
from datetime import date, datetime

from openpyxl import load_workbook

SCHEMA = {
    "warehouses": ["city"],
    "customers": ["customer_id", "city", "priority"],
    "parts": ["part", "unit_cost"],
    "stock": ["warehouse", "part", "quantity", "reorder_point"],
    "orders": ["po_number", "customer_id", "part", "quantity", "due_date"],
}
WHOLE = {"priority", "quantity", "reorder_point"}
DECIMAL = {"unit_cost"}
UNIQUE = {
    "warehouses": ["city"], "customers": ["customer_id"], "parts": ["part"],
    "stock": ["warehouse", "part"], "orders": ["po_number", "customer_id", "part"],
}
MAX_ROWS = 2000


class DataError(ValueError):
    pass


def _name(text):
    return str(text or "").strip().lower().replace(" ", "_")


def _tables(files):
    """files: list of (filename, bytes) -> {table: rows including header}."""
    tables = {}
    for filename, content in files:
        stem, _, ext = filename.rpartition(".")
        ext = ext.lower()
        try:
            if ext == "xlsx":
                book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
                for sheet in book.worksheets:
                    tables[_name(sheet.title)] = [list(r) for r in sheet.iter_rows(values_only=True)]
            elif ext == "csv":
                tables[_name(stem)] = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
            else:
                raise DataError(f"{filename}: upload .xlsx or .csv files only.")
        except DataError:
            raise
        except Exception:
            raise DataError(f"{filename} could not be read. Save it again as .xlsx or UTF-8 CSV.")
    return tables


def _date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError


def _value(column, raw):
    if raw is None or str(raw).strip() == "":
        raise ValueError
    if column == "due_date":
        return _date(raw)
    if column in WHOLE or column in DECIMAL:
        number = float(raw)
        if not math.isfinite(number) or number < 0 or (column in WHOLE and number != int(number)):
            raise ValueError
        return int(number) if column in WHOLE else number
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    return str(raw).strip()


def load(files):
    tables = _tables(files)
    data = {}
    for table, columns in SCHEMA.items():
        if table not in tables or not tables[table]:
            raise DataError(f"Missing sheet or CSV file: {table}")
        header = [_name(h) for h in tables[table][0]]
        missing = [c for c in columns if c not in header]
        if missing:
            raise DataError(f"{table}: missing column(s) {', '.join(missing)}")
        rows = []
        for number, raw in enumerate(tables[table][1:], start=2):
            if all(v is None or str(v).strip() == "" for v in raw):
                continue
            row = {}
            for column in columns:
                i = header.index(column)
                try:
                    row[column] = _value(column, raw[i] if i < len(raw) else None)
                except (ValueError, OverflowError):
                    raise DataError(f"{table}, row {number}: invalid or blank '{column}'")
            rows.append(row)
        if len(rows) > MAX_ROWS:
            raise DataError(f"{table}: at most {MAX_ROWS} rows are supported.")
        keys = [tuple(r[c] for c in UNIQUE[table]) for r in rows]
        if len(keys) != len(set(keys)):
            raise DataError(f"{table}: duplicate rows for {' + '.join(UNIQUE[table])}")
        data[table] = rows
    check_links(data)
    return data


def check_links(data):
    cities = {w["city"] for w in data["warehouses"]}
    customers = {c["customer_id"] for c in data["customers"]}
    parts = {p["part"] for p in data["parts"]}
    checks = [("stock", "warehouse", cities), ("stock", "part", parts),
              ("orders", "customer_id", customers), ("orders", "part", parts)]
    for table, column, allowed in checks:
        for row in data[table]:
            if row[column] not in allowed:
                raise DataError(f"{table}: unknown {column} '{row[column]}'")
