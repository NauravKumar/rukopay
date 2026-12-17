import json
import os
from datetime import datetime, timezone
from threading import Lock

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="ledger")

DATA_FILE = "data/ledger.json"
lock = Lock()  # lets only one request change the file at a time


def load_data():
    if not os.path.exists(DATA_FILE):
        return []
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
    return {"status": "ok", "service": "ledger"}


class Entry(BaseModel):
    username: str
    payee_name: str
    upi_id: str
    amount: int = Field(gt=0)


@app.post("/internal/entries")
def add_entry(body: Entry):
    # Entries are only ever added. There is no edit or delete on purpose.
    with lock:
        data = load_data()
        entry = {
            "id": "t" + str(len(data) + 1),
            **body.model_dump(),
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        data.append(entry)
        save_data(data)
    return entry


@app.get("/internal/entries/{username}")
def list_entries(username: str):
    return [entry for entry in load_data() if entry["username"] == username]
