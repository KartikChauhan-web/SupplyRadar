"""Order allocation and stock reservation. Pure Python, no web code."""
from datetime import date

from routes import options, position


def key(row):
    return (row["po_number"], row["customer_id"], row["part"])


def rank(candidates, speed):
    """Best first. Cost and days are each compared with the best candidate, so they can be added."""
    if not candidates:
        return []
    cheapest = min(c["cost_per_unit"] for c in candidates)
    fastest = min(c["delivery_days"] for c in candidates)
    return sorted(candidates, key=lambda c: (
        round((1 - speed) * c["cost_per_unit"] / cheapest + speed * c["delivery_days"] / fastest, 9),
        c["cost_per_unit"], c["delivery_days"], c["warehouse"]))


def describe(option):
    return f"Rs {option['cost_per_unit']:g} per unit, {option['delivery_days']} day(s)"


def allocate(data, reservations, today, speed=0.5):
    """Recommend a source warehouse for every order quantity not yet reserved.

    Orders are served by customer priority (1 = highest), then due date.
    Routes are estimated from distance. Those that arrive in time are ranked on cost and
    delivery days (speed: 0 = cost only, 1 = days only), splitting if needed.
    """
    stock = {(s["warehouse"], s["part"]): s for s in data["stock"]}
    on_hand = {k: s["quantity"] for k, s in stock.items()}

    reserved, held = {}, {}
    for r in reservations:
        sk = (r["warehouse"], r["part"])
        reserved[sk] = reserved.get(sk, 0) + r["quantity"]
        held.setdefault(key(r), []).append(r)

    free = {k: max(q - reserved.get(k, 0), 0) for k, q in on_hand.items()}
    customers = {c["customer_id"]: c for c in data["customers"]}
    cities = [w["city"] for w in data["warehouses"]]

    ordered = sorted(data["orders"], key=lambda o: (
        customers[o["customer_id"]]["priority"], o["due_date"], o["po_number"], o["part"]))

    results = []
    for o in ordered:
        mine = held.get(key(o), [])
        held_qty = sum(r["quantity"] for r in mine)
        need = max(o["quantity"] - held_qty, 0)
        days = (date.fromisoformat(o["due_date"]) - today).days
        lines, reasons = [], []

        if need:
            city = customers[o["customer_id"]]["city"]
            candidates, late, empty, unknown = [], [], [], []
            if days < 0:
                reasons.append("The due date has passed.")
            elif not position(city):
                reasons.append(f"No route can be estimated: the customer's city '{city}' is not in the city list.")
            else:
                for w in cities:
                    if not position(w):
                        unknown.append(w)
                        continue
                    if not free.get((w, o["part"]), 0):
                        empty.append(w)
                        continue
                    choices = options(w, city)
                    on_time = [{"warehouse": w, **c} for c in choices if c["delivery_days"] <= days]
                    candidates += on_time
                    if not on_time:
                        late.append(f"{w} ({min(c['delivery_days'] for c in choices)} day(s) at best)")
            left = need
            used = set()
            for c in rank(candidates, speed):
                if not left:
                    break
                w = c["warehouse"]
                if w in used:  # its better mode already took the stock
                    continue
                used.add(w)
                have = free[(w, o["part"])]
                take = min(have, left)
                free[(w, o["part"])] -= take
                left -= take
                lines.append({**c, "quantity": take, "cost": round(take * c["cost_per_unit"], 2)})
                reasons.append(f"{w} supplies {take} by {c['mode']}: {describe(c)}, about {c['distance_km']} km"
                               + (f"; it had only {have} available." if left else "."))
                for other in options(w, city):
                    if other["mode"] != c["mode"]:
                        reasons.append(f"{other['mode']} from {w} would be {describe(other)}"
                                       + (", too late." if other["delivery_days"] > days else "."))
            if late:
                reasons.append(f"Too late for the due date ({days} day(s) left): {', '.join(late)}.")
            if empty:
                reasons.append(f"No free stock of this part: {', '.join(empty)}.")
            if unknown:
                reasons.append(f"Not in the city list, so no route can be estimated: {', '.join(unknown)}.")
            if left:
                reasons.append(f"{left} units cannot be supplied on time. Planner action needed.")

        short = need - sum(x["quantity"] for x in lines)
        status = "reserved" if not need else "short" if short else "ready"
        results.append({**o, "priority": customers[o["customer_id"]]["priority"],
                        "reserved": mine, "reserved_qty": held_qty, "lines": lines,
                        "shortfall": short, "status": status, "reasons": reasons})

    view = []
    for (w, p), s in sorted(stock.items()):
        available = s["quantity"] - reserved.get((w, p), 0)
        view.append({"warehouse": w, "part": p, "on_hand": s["quantity"],
                     "reserved": reserved.get((w, p), 0), "available": available,
                     "reorder_point": s["reorder_point"],
                     "reorder": available < s["reorder_point"]})

    warnings = [f"Reservations for {p} at {w} exceed the stock on hand."
                for (w, p), q in reserved.items() if q > on_hand.get((w, p), 0)]
    return {"orders": results, "stock": view, "warnings": warnings}
