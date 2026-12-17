import json
import os
from datetime import date
from threading import Lock

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="limit")

DATA_FILE = "data/usage.json"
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
    return {"status": "ok", "service": "limit"}


PER_PAYMENT = 75000
PER_DAY = 100000


class Usage(BaseModel):
    username: str
    amount: int = Field(gt=0)


def key(username):
    # A new key each day, so the daily total starts again at zero
    return username + ":" + str(date.today())


def check_limits(used, amount):
    if amount > PER_PAYMENT:
        raise HTTPException(status_code=400, detail=f"Limit is Rs {PER_PAYMENT} per payment")
    if used + amount > PER_DAY:
        raise HTTPException(status_code=400, detail=f"Daily limit of Rs {PER_DAY} reached")


@app.get("/limits")
def get_limits(x_user: str = Header()):
    used = load_data().get(key(x_user), 0)
    return {"per_payment": PER_PAYMENT, "per_day": PER_DAY, "used_today": used}


@app.post("/internal/check")
def check(body: Usage):
    check_limits(load_data().get(key(body.username), 0), body.amount)
    return {"allowed": True}


@app.post("/internal/use")
def use(body: Usage):
    with lock:
        data = load_data()
        used = data.get(key(body.username), 0)
        check_limits(used, body.amount)
        data[key(body.username)] = used + body.amount
        save_data(data)
    return {"used_today": used + body.amount}


@app.post("/internal/release")
def release(body: Usage):
    # Gives the limit back if the payment fails
    with lock:
        data = load_data()
        data[key(body.username)] = max(0, data.get(key(body.username), 0) - body.amount)
        save_data(data)
    return {"used_today": data[key(body.username)]}
