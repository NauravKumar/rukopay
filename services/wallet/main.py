import json
import os
from threading import Lock

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="wallet")

DATA_FILE = "data/wallets.json"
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
    return {"status": "ok", "service": "wallet"}


OPENING_BALANCE = 100000  # simulated rupees given to every new user


class NewWallet(BaseModel):
    username: str


class TopUp(BaseModel):
    amount: int = Field(gt=0, le=50000)


class Money(BaseModel):
    username: str
    amount: int = Field(gt=0)


@app.post("/internal/wallets")
def create_wallet(body: NewWallet):
    with lock:
        data = load_data()
        data.setdefault(body.username, OPENING_BALANCE)
        save_data(data)
    return {"message": "Wallet ready"}


@app.get("/wallet")
def get_balance(x_user: str = Header()):
    data = load_data()
    if x_user not in data:
        raise HTTPException(status_code=404, detail="Wallet not found")
    return {"username": x_user, "balance": data[x_user]}


@app.post("/wallet/add")
def add_money(body: TopUp, x_user: str = Header()):
    # Demo money only. A real app would collect it from a bank first.
    with lock:
        data = load_data()
        if x_user not in data:
            raise HTTPException(status_code=404, detail="Wallet not found")
        data[x_user] += body.amount
        save_data(data)
    return {"username": x_user, "balance": data[x_user]}


@app.post("/internal/debit")
def debit(body: Money):
    with lock:
        data = load_data()
        if data.get(body.username, 0) < body.amount:
            raise HTTPException(status_code=400, detail="Not enough balance")
        data[body.username] -= body.amount
        save_data(data)
    return {"balance": data[body.username]}


@app.post("/internal/credit")
def credit(body: Money):
    # Used to give money back if a later step fails
    with lock:
        data = load_data()
        if body.username not in data:
            raise HTTPException(status_code=404, detail="Wallet not found")
        data[body.username] += body.amount
        save_data(data)
    return {"balance": data[body.username]}
