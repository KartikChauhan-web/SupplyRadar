from datetime import date

from fastapi.testclient import TestClient

from app import app
from logic import allocate
from routes import options
from sample import sample_data

TODAY = date(2026, 12, 17)
client = TestClient(app)


def by_po(result):
    return {o["po_number"]: o for o in result["orders"]}


def test_split_and_priority():
    o = by_po(allocate(sample_data(TODAY), [], TODAY))
    assert o["PO-1041"]["status"] == "ready"
    for order in o.values():
        assert sum(l["quantity"] for l in order["lines"]) + order["shortfall"] == order["quantity"]


def test_never_allocates_more_than_stock():
    data = sample_data(TODAY)
    used = {}
    for o in allocate(data, [], TODAY)["orders"]:
        for l in o["lines"]:
            k = (l["warehouse"], o["part"])
            used[k] = used.get(k, 0) + l["quantity"]
    stock = {(s["warehouse"], s["part"]): s["quantity"] for s in data["stock"]}
    assert all(q <= stock[k] for k, q in used.items())


def test_reservation_holds_stock():
    res = [{"po_number": "PO-1041", "customer_id": "C001", "part": "Brake pad",
            "warehouse": "Pune", "quantity": 500}]
    result = allocate(sample_data(TODAY), res, TODAY)
    assert by_po(result)["PO-1041"]["status"] == "reserved"
    pune = next(s for s in result["stock"] if (s["warehouse"], s["part"]) == ("Pune", "Brake pad"))
    assert pune["available"] == 100 and pune["reorder"]


def test_start_has_no_customers():
    data = client.get("/api/start").json()
    assert data["customers"] == data["orders"] == []
    run = client.post("/api/allocate", json={"data": data})
    assert run.status_code == 200, run.text
    assert run.json()["orders"] == [] and len(run.json()["stock"]) == 9


def test_hand_entered_order_is_allocated():
    data = client.get("/api/start").json()
    data["customers"].append({"customer_id": "Acme", "city": "Mumbai", "priority": 1})
    data["orders"].append({"po_number": "PO-1", "customer_id": "Acme", "part": "Brake pad",
                           "quantity": 100, "due_date": "2026-12-20"})
    run = client.post("/api/allocate", json={"data": data, "today": TODAY.isoformat()})
    assert run.status_code == 200, run.text
    order = run.json()["orders"][0]
    line = order["lines"][0]
    assert order["status"] == "ready" and (line["warehouse"], line["mode"]) == ("Pune", "Standard")
    assert line["cost"] == round(100 * options("Pune", "Mumbai")[0]["cost_per_unit"], 2)


def one_order(days, speed=0.5, customer_city="Pune", warehouses=("Sanand",), quantity=10):
    """Allocate a single order; every warehouse has 10 units."""
    data = {"warehouses": [{"city": w} for w in warehouses],
            "customers": [{"customer_id": "C", "city": customer_city, "priority": 1}],
            "parts": [{"part": "P", "unit_cost": 1}],
            "stock": [{"warehouse": w, "part": "P", "quantity": 10, "reorder_point": 0} for w in warehouses],
            "orders": [{"po_number": "1", "customer_id": "C", "part": "P", "quantity": quantity,
                        "due_date": date.fromordinal(TODAY.toordinal() + days).isoformat()}]}
    return allocate(data, [], TODAY, speed)["orders"][0]


def test_speed_trades_cost_for_days():
    cheap, fast = one_order(9, speed=0)["lines"][0], one_order(9, speed=1)["lines"][0]
    assert (cheap["mode"], cheap["delivery_days"]) == ("Standard", 2)
    assert (fast["mode"], fast["delivery_days"]) == ("Express", 1)
    assert cheap["cost"] < fast["cost"]


def test_express_used_when_standard_is_late():
    assert one_order(1, speed=0)["lines"][0]["mode"] == "Express"


def test_late_routes_are_never_used():
    for days in range(-1, 7):
        for speed in (0, 0.5, 1):
            order = one_order(days, speed, "Chennai", ("Gurugram", "Pune", "Chennai"), 30)
            assert all(l["delivery_days"] <= days for l in order["lines"])
            assert sum(l["quantity"] for l in order["lines"]) + order["shortfall"] == 30
            assert len({l["warehouse"] for l in order["lines"]}) == len(order["lines"])


def test_nearest_warehouse_first_then_split():
    order = one_order(9, 0.5, "Nashik", ("Chennai", "Sanand", "Pune"), 15)
    assert [(l["warehouse"], l["quantity"]) for l in order["lines"]] == [("Pune", 10), ("Sanand", 5)]


def test_unknown_city_is_explained():
    order = one_order(9, customer_city="Atlantis")
    assert order["status"] == "short" and "Atlantis" in order["reasons"][0]
    order = one_order(9, warehouses=("Atlantis", "Sanand"))
    assert order["status"] == "ready" and any("Atlantis" in r for r in order["reasons"])
    assert one_order(9, customer_city=" PUNE ")["status"] == "ready"


def test_speed_is_validated_and_cities_served():
    data = sample_data(TODAY)
    for speed, code in ((0, 200), (1, 200), (-0.1, 422), (1.1, 422)):
        assert client.post("/api/allocate", json={"data": data, "speed": speed}).status_code == code
    assert "Pune" in client.get("/api/cities").json()


def test_template_round_trip():
    book = client.get("/api/template").content
    up = client.post("/api/upload", files=[("files", ("t.xlsx", book))])
    assert up.status_code == 200, up.text
    run = client.post("/api/allocate", json={"data": up.json()})
    assert run.status_code == 200 and len(run.json()["orders"]) == 7


def test_csv_upload_and_errors():
    data = sample_data(TODAY)
    files = []
    for table, rows in data.items():
        text = ",".join(rows[0]) + "\n" + "".join(",".join(map(str, r.values())) + "\n" for r in rows)
        files.append(("files", (f"{table}.csv", text.encode())))
    assert client.post("/api/upload", files=files).json() == data
    old = files + [("files", ("routes.csv", b"warehouse,customer_id,cost_per_unit,delivery_days\nPune,C001,4,1\n"))]
    assert client.post("/api/upload", files=old).json() == data
    bad = client.post("/api/upload", files=files[:-1])
    assert bad.status_code == 400 and "orders" in bad.json()["detail"]
    assert client.get("/").status_code == 200
