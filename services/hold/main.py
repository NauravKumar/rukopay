import json
import os
import time
from threading import Lock

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="hold")

DATA_FILE = "data/holds.json"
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
    return {"status": "ok", "service": "hold"}


HOLD_SECONDS = 24 * 60 * 60  # a held payment expires after 24 hours


class NewHold(BaseModel):
    username: str
    payee_name: str
    upi_id: str
    amount: int = Field(gt=0)
    reasons: list[str]


class Close(BaseModel):
    username: str
    status: str = Field(pattern="^(approved|cancelled)$")


def is_waiting(hold):
    return hold["status"] == "waiting" and time.time() - hold["created"] < HOLD_SECONDS


@app.post("/internal/holds")
def create_hold(body: NewHold):
    with lock:
        data = load_data()
        hold_id = "h" + str(len(data) + 1)
        data[hold_id] = {**body.model_dump(), "status": "waiting", "created": time.time()}
        save_data(data)
    return {"id": hold_id, **data[hold_id]}


@app.get("/holds")
def my_holds(x_user: str = Header()):
    return [
        {"id": hold_id, **hold}
        for hold_id, hold in load_data().items()
        if hold["username"] == x_user and is_waiting(hold)
    ]


@app.post("/internal/holds/{hold_id}/close")
def close_hold(hold_id: str, body: Close):
    with lock:
        data = load_data()
        hold = data.get(hold_id)
        if not hold or hold["username"] != body.username:
            raise HTTPException(status_code=404, detail="Held payment not found")
        if not is_waiting(hold):
            raise HTTPException(status_code=409, detail="This payment is already closed or expired")
        hold["status"] = body.status
        save_data(data)
    return {"id": hold_id, **hold}
