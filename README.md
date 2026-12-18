# SupplyRadar

**Warehouse stock allocation and transport-mode selection for automobile components.**

SupplyRadar decides which warehouse should supply each customer order, whether to ship it by
Standard or Express transport, and how to split it when one warehouse cannot cover it alone.
It explains every decision in plain language, and it reserves stock when the planner approves.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![Tests](https://img.shields.io/badge/tests-13%20passing-15803d)
![Deploy](https://img.shields.io/badge/deploy-Vercel-000000?logo=vercel&logoColor=white)

> **Live demo:** https://supply-radar-pi.vercel.app/

<!-- Add a screenshot of the app at docs/screenshot.png -->
![SupplyRadar screenshot](docs/screenshot.png)


---

## The problem

An automobile-component distributor holds brake pads, oil filters, clutch plates and other parts
in several warehouses across India. Orders arrive from three kinds of customer:

| Priority | Customer type | Why it matters |
|---|---|---|
| 1 | **OEM** (vehicle makers) | A late part can stop an assembly line. Served first. |
| 2 | **Tier 1** suppliers | Build modules for OEMs. Served second. |
| 3 | **Tier 2** suppliers | Supply Tier 1. Served last. |

Every day a planner has to answer the same questions for each order:

- Which warehouse should ship it?
- By which transport mode, so it arrives before the due date at the lowest sensible cost?
- If no single warehouse has enough stock, how should the order be split?
- When stock is short, which customer gets it first?
- After all of this, which warehouse–part combinations have fallen below their reorder point?

Done by hand in a spreadsheet, this is slow and inconsistent, and it is easy to promise the same
stock to two customers. SupplyRadar makes these decisions with clear rules, shows the reasoning,
and keeps track of what has already been promised.

## What SupplyRadar does

- **Priority-based allocation.** Orders are served OEM first, then Tier 1, then Tier 2; within a
  priority, the earliest due date goes first.
- **Due-date feasibility.** A route that would arrive after the due date is never used.
- **Transport mode selection.** Each warehouse-to-customer lane has a Standard and an Express
  option with different cost and transit time.
- **Cost vs. speed slider.** The planner chooses how much to favour lower cost or faster
  delivery, from 100 % cost to 100 % speed.
- **Split shipments.** If the best warehouse runs out, the remainder comes from the next-best one.
- **Explanations.** Every order lists why each warehouse was chosen or rejected: the alternative
  mode and its cost, warehouses that are too far away, warehouses with no free stock.
- **Shortfall flags.** Quantities that cannot be delivered on time are marked "Short by N" with
  "Planner action needed".
- **Approve = reserve.** Approving an order reserves the stock, so later orders cannot use it.
- **Available-to-promise stock view** with an alert when available stock is below the reorder point.
  Available quantities can be corrected directly in the table.
- **Excel or CSV upload**, a downloadable Excel template, and hand entry of customers and orders.
- **Network map** of warehouses, customers and the suggested or reserved shipments.
- **Sample data** with due dates relative to today, so the demo always works.

## Supply-chain concepts in the code

| Concept | How SupplyRadar applies it | Where |
|---|---|---|
| Customer segmentation / service priority | Orders are sorted by priority (OEM → Tier 1 → Tier 2), then due date | [logic.py](logic.py) `allocate` |
| Available-to-promise (ATP) | Free stock = on hand − reserved; only free stock is allocated | [logic.py](logic.py) `free` |
| Soft allocation vs. hard reservation | Suggestions are recalculated freely; approved lines become reservations that hold stock | [logic.py](logic.py), [static/index.html](static/index.html) |
| Reorder point | Each warehouse–part has a reorder point; the stock table flags "Reorder now" | [logic.py](logic.py) stock view |
| Multi-sourcing / split fulfilment | One order may be supplied by several warehouses | [logic.py](logic.py) |
| Lead-time feasibility | Transit days are compared with days left to the due date | [logic.py](logic.py) |
| Cost vs. lead-time trade-off | Weighted score of normalised cost and normalised days | [logic.py](logic.py) `rank` |
| Transport mode selection | Standard (cheaper, slower) vs. Express (dearer, faster) | [routes.py](routes.py) `MODES` |
| Freight cost estimation | Base cost + per-km cost, per unit, from estimated road distance | [routes.py](routes.py) `options` |

## How allocation works

Orders are taken one at a time, in this order:

1. Customer priority (1 = OEM first)
2. Due date (earliest first)
3. PO number, then part (so ties always break the same way)

For each order the app:

1. Subtracts any quantity already reserved for that order.
2. Skips the order if the due date has passed, and reports it.
3. For every warehouse that has free stock of the part, estimates a **Standard** and an **Express**
   route to the customer's city.
4. **Drops every route that would arrive after the due date.**
5. Scores the remaining routes (lowest score is best):

   ```
   score = (1 − speed) × cost / cheapest_cost  +  speed × days / fastest_days
   ```

   `speed` comes from the slider: 0 = cost only, 1 = delivery days only, 0.5 by default.
   Rupees and days cannot be added directly, so each is divided by the best value among the
   candidates. The best route on each measure scores 1.0 on it, and a route twice as expensive
   scores 2.0. This makes the two measures comparable.
6. Takes stock in score order, splitting across warehouses until the order is covered. Each
   warehouse ships by one mode only: once its best mode has taken its stock, its other mode is skipped.
7. Reports any remaining quantity as a shortfall.

Ties are broken by lower cost, then fewer days, then warehouse name, so the same input always
gives the same plan.

```mermaid
flowchart TD
    A["Next order (priority, then due date)"] --> B{"Already fully reserved?"}
    B -- Yes --> R["Status: Reserved"]
    B -- No --> C{"Due date passed?"}
    C -- Yes --> S["Status: Short, reason given"]
    C -- No --> D["Standard and Express routes from every warehouse with free stock"]
    D --> E["Drop routes that arrive after the due date"]
    E --> F["Score: cost vs. days, weighted by the slider"]
    F --> G["Take stock from the best route; split to the next if needed"]
    G --> H{"Quantity left?"}
    H -- No --> I["Status: Ready, with an explanation"]
    H -- Yes --> J["Status: Short by N, planner action needed"]
```

**Design choice: greedy, not a global optimum.** Each order is solved in priority sequence, which
matches how planners think ("the OEM gets served first") and keeps each decision explainable.
It does not guarantee the lowest total cost across all orders together; that would need a linear
or mixed-integer programme (see [Roadmap](#roadmap)).

## Worked example

These figures come from running the built-in sample data with the slider at 50 %.

**PO-1047**: Tier 1 customer C005 in **Nashik** needs **150 clutch plates** within **3 days**.
Only Pune (120) and Sanand (80) hold clutch plates.

| Route | Distance | Rs / unit | Days | Score |
|---|---|---|---|---|
| **Pune, Standard** | 213 km | 7.19 | 1 | **1.000** |
| Pune, Express | 213 km | 12.10 | 1 | 1.341 |
| **Sanand, Standard** | 473 km | 11.10 | 2 | **1.772** |
| Sanand, Express | 473 km | 18.36 | 1 | 1.777 |

Result: **120 units from Pune by Standard, plus 30 from Sanand by Standard**. Sanand's Standard
route beats its Express route by a small margin: one extra day costs less in score than Rs 7.26
more per unit. Moving the slider towards "Faster delivery" flips Sanand to Express.

The app shows the reasoning like this:

> - Pune supplies 120 by Standard: Rs 7.19 per unit, 1 day(s), about 213 km; it had only 120 available.
> - Express from Pune would be Rs 12.1 per unit, 1 day(s).
> - Sanand supplies 30 by Standard: Rs 11.1 per unit, 2 day(s), about 473 km.
> - Express from Sanand would be Rs 18.36 per unit, 1 day(s).
> - No free stock of this part: Chennai, Gurugram.

**Priority in action.** The next order, **PO-1045** (Tier 1, Bengaluru, 100 clutch plates, due in
5 days), is served after PO-1047 because its due date is later. Only 50 clutch plates are left,
at Sanand, and Sanand's Standard route takes 4 days, which is too slow. The app ships those 50 by
Express (2 days) and marks the order **Short by 50 — planner action needed**.

## Transport cost and lead-time model

Distance is the great-circle (haversine) distance between the two cities, multiplied by a road
factor of **1.3** to approximate real road distance.

| Mode | Rs per unit | Days (minimum 1) |
|---|---|---|
| Standard | 4 + 0.015 × km | km / 450, rounded up |
| Express | 7 + 0.024 × km | km / 900, rounded up |

These rates are assumptions, not quotes. Change them at the top of [routes.py](routes.py).

The city list holds **29 Indian automotive and industrial hubs**, including Pune, Chennai,
Gurugram, Manesar, Sanand, Hosur, Pithampur, Pantnagar, Jamshedpur, Aurangabad and Halol.
Add a city by adding its latitude and longitude to `CITIES` in [routes.py](routes.py); it then
appears in every dropdown and on the map.

## Architecture

```mermaid
flowchart LR
    U["Browser: static/index.html<br/>tables, forms, slider, SVG map<br/>data saved in localStorage"]
    subgraph API["FastAPI (app.py)"]
        L["loader.py<br/>read and validate files"]
        G["logic.py<br/>allocation and reservations"]
        R["routes.py<br/>distance, cost, days"]
        S["sample.py<br/>sample data and template"]
    end
    U -- "upload .xlsx / .csv" --> L
    U -- "data + reservations + slider" --> G
    G --> R
    S --> U
```

| File | Role |
|---|---|
| [app.py](app.py) | FastAPI app and HTTP endpoints. Vercel picks up the `app` object automatically. |
| [loader.py](loader.py) | Reads Excel workbooks and CSV files, checks columns, values, duplicates and links between tables. |
| [logic.py](logic.py) | The allocation engine. Pure Python, no web code. |
| [routes.py](routes.py) | City coordinates, distance, and per-mode cost and transit days. Pure Python, no web code. |
| [sample.py](sample.py) | Sample data with due dates relative to today, and the downloadable Excel template. |
| [static/index.html](static/index.html) | Single-page front end in plain HTML, CSS and JavaScript, no framework or build step. |
| [tests/test_app.py](tests/test_app.py) | Unit and API tests. |

The allocation and routing logic has no web dependencies, so it can be tested on its own or
reused in a script, a scheduled job or another interface. The server keeps no state: the browser
sends the data with each request, which keeps deployment simple (a single serverless function).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | The web page |
| GET | `/api/cities` | Supported cities with latitude and longitude |
| GET | `/api/start` | Starter data: warehouses, parts and stock, no customers or orders |
| GET | `/api/sample` | Full sample data |
| GET | `/api/template` | Excel template (`supplyradar_template.xlsx`) |
| POST | `/api/upload` | Upload one `.xlsx` or several `.csv` files; returns validated data |
| POST | `/api/allocate` | Run allocation; returns orders, stock view and warnings |

Example `/api/allocate` request:

```json
{
  "data": { "warehouses": [...], "customers": [...], "parts": [...], "stock": [...], "orders": [...] },
  "reservations": [
    { "po_number": "PO-1041", "customer_id": "C001", "part": "Brake pad",
      "warehouse": "Pune", "quantity": 500, "mode": "Standard" }
  ],
  "today": "2026-12-18",
  "speed": 0.5
}
```

`today` is optional (defaults to the current date in India, IST). `speed` must be between 0 and 1.
Each order in the response carries `lines` (warehouse, mode, distance, cost per unit, days,
quantity, cost), `reserved`, `shortfall`, `status` (`ready`, `short` or `reserved`) and `reasons`.
Interactive API docs are available at `/docs` when the app is running.

## Data format

Download the Excel template from the app. It has five sheets; CSV upload works too, with five
files of the same names uploaded together. Column names are not case-sensitive.

| Sheet | Columns | Must be unique |
|---|---|---|
| `warehouses` | city | city |
| `customers` | customer_id, city, priority | customer_id |
| `parts` | part, unit_cost | part |
| `stock` | warehouse, part, quantity, reorder_point | warehouse + part |
| `orders` | po_number, customer_id, part, quantity, due_date | po_number + customer_id + part |

- `priority` is a number: 1 = OEM, 2 = Tier 1, 3 = Tier 2.
- `due_date` can be an Excel date, `YYYY-MM-DD`, `DD-MM-YYYY` or `DD/MM/YYYY`.
- At most 2,000 rows per sheet and 4 MB per upload.
- A `routes` sheet from an older template is ignored; routes are worked out automatically.

You can also add customers and orders by hand on the page. New warehouses, parts and stock rows
come from a file. Uploading a file or clicking "Load sample data" replaces everything you
entered; the page asks first.

## Data validation

Uploaded data is checked before any allocation runs, and errors name the sheet, row and column:

- Missing sheets or columns.
- Blank values, negative numbers, non-numbers, and fractional quantities or priorities.
- Duplicate keys (for example the same warehouse + part twice in `stock`).
- Broken links: stock for an unknown warehouse or part, orders for an unknown customer or part.
- Unsupported file types and unreadable files.

Because data is stored in the browser, the server **re-validates it on every allocation request**
rather than trusting it. Other safeguards:

- The slider value is bounded to 0–1 and reservation quantities must be positive (Pydantic).
- A warning appears when reservations exceed the stock on hand, for example after a stock correction.
- A city that is not in the city list is explained, never silently ignored.
- All user text is HTML-escaped on the page.
- When the planner changes inputs quickly, results from older requests are discarded.

## Testing

```
pip install pytest httpx
python -m pytest
```

The 13 tests in [tests/test_app.py](tests/test_app.py) cover:

- **Invariants**: no warehouse is ever allocated more than its stock; allocated quantity plus
  shortfall always equals the order quantity; a route that arrives late is never used, across
  many due dates and slider settings; each warehouse appears at most once per order.
- **Business rules**: reservations hold stock and trigger the reorder flag; the slider trades cost
  for speed; Express is used when Standard would be late; the nearest warehouse is used first and
  the order is split when needed.
- **Edge cases**: unknown customer or warehouse cities, city names with odd case and spaces.
- **API and files**: input validation (HTTP 422 for an out-of-range slider), Excel template round
  trip, CSV upload, missing-file errors, and the starter data.

## Run on your computer

Requires Python 3.12 or later.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt uvicorn
uvicorn app:app --reload
```

Open http://127.0.0.1:8000. The page starts with example warehouses, parts and stock, and no
customers or orders.

## Deploy on Vercel

**Option A (GitHub):**
1. Create a GitHub repository and push this folder to it.
2. At vercel.com/new, import the repository.
3. Keep the default settings and click Deploy.

**Option B (command line, needs Node.js):** `npm i -g vercel`, then run `vercel` in this folder,
and `vercel --prod` for the live address.

## Using the app

1. Click **Load sample data** (or upload your own workbook).
2. Read the **Orders** table: each order shows the suggested shipments, cost, transit days, status
   and the reasons behind them.
3. Move the **Route preference** slider between "Lower cost" and "Faster delivery" and watch the
   modes and warehouses change.
4. Click **Approve** on an order to reserve its stock. Later orders can no longer use that stock.
5. Check the **Stock** table for reserved and available quantities, and for "Reorder now" alerts.
6. Add customers and orders by hand, change a customer's city or priority, or correct an
   available quantity, and the plan updates immediately.
7. Change the **Planning date** to see how the plan looks on another day.

## Limits of this version

- Data and reservations live in one browser. Two planners do not see each other's reservations.
  A shared database and login are the next step for real use.
- There is no login, so do not upload confidential company data to a public deployment.
- There is no "dispatched" step. When you upload fresh stock, reservations are cleared.
- Route costs and delivery days are estimates. They ignore real roads, traffic, truck loads and holidays.
- `unit_cost` is stored but not used yet.

## Roadmap

- **Shared database and login**, so several planners work on the same stock and reservations.
- **Order lifecycle**: reserved → dispatched → delivered, with stock reduced on dispatch.
- **Real freight data**: lane-specific rates from transporters and road distances from a maps API.
- **Full-truckload vs. part-load** costing, and consolidation of shipments on the same lane.
- **Global optimisation** across all orders with linear programming (PuLP or OR-Tools), compared
  with the current priority-first plan.
- **Inventory value and holding cost** using `unit_cost`.
- **Safety stock and reorder quantities** from demand history, instead of fixed reorder points.
- **Export of the approved plan** to Excel for dispatch teams.
