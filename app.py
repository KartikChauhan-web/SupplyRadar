"""SupplyRadar web app. Vercel picks up the `app` object automatically."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

import loader
from logic import allocate
from routes import CITIES
from sample import sample_data, sample_workbook, starter_data

app = FastAPI(title="SupplyRadar")
PAGE = Path(__file__).parent / "static" / "index.html"
MAX_BYTES = 4_000_000  # Vercel caps request bodies at about 4.5 MB


def india_today() -> date:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


class Reservation(BaseModel):
    po_number: str
    customer_id: str
    part: str
    warehouse: str
    quantity: int = Field(gt=0)
    mode: str | None = None


class Request(BaseModel):
    data: dict
    reservations: list[Reservation] = []
    today: date | None = None
    speed: float = Field(0.5, ge=0, le=1)  # 0 = lowest cost, 1 = fastest


@app.get("/")
def home():
    return FileResponse(PAGE)


@app.get("/api/cities")
def cities():
    return CITIES


@app.get("/api/start")
def start():
    return starter_data(india_today())


@app.get("/api/sample")
def sample():
    return sample_data(india_today())


@app.get("/api/template")
def template():
    return Response(
        sample_workbook(india_today()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=supplyradar_template.xlsx"})


@app.post("/api/upload")
def upload(files: list[UploadFile] = File(...)):
    contents = [(f.filename or "", f.file.read(MAX_BYTES + 1)) for f in files]
    if sum(len(c) for _, c in contents) > MAX_BYTES:
        raise HTTPException(413, "Files are too large (limit 4 MB).")
    try:
        return loader.load(contents)
    except loader.DataError as e:
        raise HTTPException(400, str(e))


@app.post("/api/allocate")
def run(req: Request):
    try:
        # Re-check the data: it comes back from the browser.
        files = []
        for table, columns in loader.SCHEMA.items():
            rows = req.data[table]
            text = loader.io.StringIO()
            writer = loader.csv.writer(text)
            writer.writerow(columns)
            writer.writerows([[r[c] for c in columns] for r in rows])
            files.append((f"{table}.csv", text.getvalue().encode()))
        data = loader.load(files)
    except (KeyError, TypeError):
        raise HTTPException(400, "Data is incomplete. Upload the file again.")
    except loader.DataError as e:
        raise HTTPException(400, str(e))
    reservations = [r.model_dump() for r in req.reservations]
    return allocate(data, reservations, req.today or india_today(), req.speed)
