"""Made-up sample data, with due dates relative to today."""
import io
from datetime import date, timedelta

from openpyxl import Workbook

from loader import SCHEMA


def sample_data(today: date):
    def due(n):
        return (today + timedelta(days=n)).isoformat()

    def rows(table, values):
        return [dict(zip(SCHEMA[table], v)) for v in values]

    return {
        "warehouses": rows("warehouses", [["Pune"], ["Chennai"], ["Gurugram"], ["Sanand"]]),
        "customers": rows("customers", [
            ["C001", "Pune", 1], ["C002", "Chennai", 1], ["C003", "Manesar", 1],
            ["C004", "Bengaluru", 2], ["C005", "Nashik", 2], ["C006", "Jaipur", 3],
            ["C007", "Indore", 3]]),
        "parts": rows("parts", [["Brake pad", 450], ["Oil filter", 120], ["Clutch plate", 900]]),
        "stock": rows("stock", [
            ["Pune", "Brake pad", 600, 200], ["Chennai", "Brake pad", 350, 150],
            ["Gurugram", "Brake pad", 500, 150], ["Sanand", "Brake pad", 400, 150],
            ["Pune", "Oil filter", 900, 300], ["Chennai", "Oil filter", 200, 300],
            ["Gurugram", "Oil filter", 700, 300], ["Pune", "Clutch plate", 120, 50],
            ["Sanand", "Clutch plate", 80, 50]]),
        "orders": rows("orders", [
            ["PO-1041", "C001", "Brake pad", 500, due(1)],
            ["PO-1042", "C007", "Brake pad", 300, due(3)],
            ["PO-1043", "C002", "Oil filter", 350, due(4)],
            ["PO-1044", "C003", "Brake pad", 200, due(2)],
            ["PO-1045", "C004", "Clutch plate", 100, due(5)],
            ["PO-1046", "C006", "Oil filter", 250, due(4)],
            ["PO-1047", "C005", "Clutch plate", 150, due(3)]]),
    }


def starter_data(today: date):
    """What a new visitor sees: warehouses, parts and stock, but no customers."""
    return {**sample_data(today), "customers": [], "orders": []}


def sample_workbook(today: date) -> bytes:
    data = sample_data(today)
    book = Workbook()
    book.remove(book.active)
    for table, columns in SCHEMA.items():
        sheet = book.create_sheet(table)
        sheet.append(columns)
        for row in data[table]:
            sheet.append([date.fromisoformat(row[c]) if c == "due_date" else row[c] for c in columns])
        for letter in "ABCDE":
            sheet.column_dimensions[letter].width = 18
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
