import json
import os
from datetime import date
from threading import Lock

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="payee")

DATA_FILE = "data/payees.json"
lock = Lock()  # lets only one request change the file at a time


class Payee(BaseModel):
    name: str
    upi_id: str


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
    return {"status": "ok", "service": "payee"}


@app.post("/payees")
def add_payee(payee: Payee):
    with lock:
        data = load_data()
        payee_id = "p" + str(len(data) + 1)
        data[payee_id] = {
            "name": payee.name,
            "upi_id": payee.upi_id,
            "added_on": str(date.today()),
        }
        save_data(data)
    return {"id": payee_id, **data[payee_id]}


@app.get("/payees")
def list_payees():
    return load_data()


@app.get("/payees/{payee_id}")
def get_payee(payee_id: str):
    data = load_data()
    if payee_id not in data:
        raise HTTPException(status_code=404, detail="Payee not found")
    return data[payee_id]
