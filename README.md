# SupplyRadar

Recommends which warehouse should supply each order, explains why, and reserves stock on approval.

## Run on your computer (Python 3.12+)

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt uvicorn
    uvicorn app:app --reload

Open http://127.0.0.1:8000. The page starts with example
warehouses, parts and stock, and no customers or orders.

Tests: `pip install pytest httpx`, then `python -m pytest`.

## Deploy on Vercel

Option A (GitHub):
1. Create a GitHub repository and push this folder to it.
2. At vercel.com/new, import the repository.
3. Keep the default settings and click Deploy.

Option B (command line, needs Node.js): `npm i -g vercel`, then run `vercel` in this folder,
and `vercel --prod` for the live address.

## Your data

Download the Excel template from the app. It has five sheets: warehouses, customers, parts,
stock, orders. CSV upload works too: five files with those names, uploaded together.
A `routes` sheet from an older template is ignored. In the file, priority is a number:
1 = OEM, 2 = Tier 1, 3 = Tier 2. OEM is served first.

You can also enter customers and orders by hand on the page. Routes are worked out for you.
The city dropdown offers only the cities listed in `routes.py`; add others there. Orders to or
from an unlisted city cannot be allocated. New warehouses, parts and
stock rows come from a file. Uploading a file or clicking "Load sample data" replaces everything
you entered; the page asks first.

## How allocation works

Orders are taken by priority, then due date. For each one, the app:

1. Estimates a Standard and an Express route from every warehouse with free stock.
2. Drops routes that would miss the due date.
3. Scores the rest, lowest first:
   `(1 - speed) x cost / cheapest cost + speed x days / fastest days`.
   The slider on the page sets `speed`, from 0 (cost only) to 1 (days only). It starts at 0.5.
4. Takes stock in that order, splitting between warehouses if needed.

This handles one order at a time. It is not a global optimum across all orders.

Distance is the straight line between the two cities x 1.3.

| Mode | Rs per unit | Days (minimum 1) |
|---|---|---|
| Standard | 4 + 0.015 x km | km / 450, rounded up |
| Express | 7 + 0.024 x km | km / 900, rounded up |

These rates are assumptions, not quotes. Change them at the top of `routes.py`.

## Limits of this version

- Data and reservations live in one browser. Two planners do not see each other's reservations.
  A shared database and login are the next step for real use.
- There is no login, so do not upload confidential company data to a public deployment.
- There is no "dispatched" step. When you upload fresh stock, reservations are cleared.
- Route costs and delivery days are estimates. They ignore real roads, traffic, truck loads and holidays.
- `unit_cost` is stored but not used yet.
