import json
import os
from threading import Lock

from fastapi import FastAPI, Header
from pydantic import BaseModel, Field

app = FastAPI(title="scam-report")

DATA_FILE = "data/reports.json"
lock = Lock()  # lets only one request change the file at a time


def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE) as f:
        return json.load(f)


def save_data(data):
    os.makedirs("data", exist_ok=True)
    # Write a new file, then swap it in, so nobody reads a half-written file
    with open(DATA_FILE + ".tmp", "w") as f:
        json.dump(data, f, indent=2)
    os.replace(DATA_FILE + ".tmp", DATA_FILE)


@app.get("/health")
def health():
    return {"status": "ok", "service": "scam-report"}


class Report(BaseModel):
    upi_id: str = Field(min_length=3, max_length=100)
    reason: str = Field(min_length=3, max_length=200)


@app.post("/reports")
def add_report(body: Report, x_user: str = Header()):
    # Stored by username, so one person counts only once per UPI ID
    upi_id = body.upi_id.strip().lower()
    with lock:
        data = load_data()
        data.setdefault(upi_id, {})[x_user] = body.reason
        save_data(data)
    return {"upi_id": upi_id, "reports": len(data[upi_id])}


@app.get("/reports/check")  # used by the web page
@app.get("/internal/count")  # used by the risk service
def count_reports(upi_id: str):
    return {"reports": len(load_data().get(upi_id.strip().lower(), {}))}
