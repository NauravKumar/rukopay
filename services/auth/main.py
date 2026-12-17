import json
import os
import hashlib
import secrets
import time
from threading import Lock

import requests
from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

app = FastAPI(title="auth")

DATA_FILE = "data/auth.json"
lock = Lock()  # lets only one request change the file at a time


def load_data():
    if not os.path.exists(DATA_FILE):
        return {"users": {}, "tokens": {}}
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
    return {"status": "ok", "service": "auth"}


USER_URL = os.getenv("USER_URL", "http://user:8000")
WALLET_URL = os.getenv("WALLET_URL", "http://wallet:8000")
TOKEN_SECONDS = 8 * 60 * 60  # a login lasts 8 hours


class Login(BaseModel):
    username: str = Field(pattern="^[a-z0-9]{3,20}$")
    password: str = Field(min_length=6, max_length=100)


def hash_password(password, salt):
    # The real password is never saved, only this scrambled version
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()


@app.post("/auth/signup")
def signup(body: Login):
    if body.username in load_data()["users"]:
        raise HTTPException(status_code=409, detail="Username already taken")

    # Both calls are safe to repeat, so a failed sign-up can be tried again
    try:
        for url in (USER_URL + "/internal/users", WALLET_URL + "/internal/wallets"):
            requests.post(url, json={"username": body.username}, timeout=5).raise_for_status()
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Could not create the account, try again")

    salt = secrets.token_hex(16)
    password_hash = hash_password(body.password, salt)
    with lock:
        data = load_data()
        if body.username in data["users"]:
            raise HTTPException(status_code=409, detail="Username already taken")
        data["users"][body.username] = {"salt": salt, "hash": password_hash}
        save_data(data)
    return {"message": "Account created"}


@app.post("/auth/login")
def login(body: Login):
    user = load_data()["users"].get(body.username)
    if not user or not secrets.compare_digest(hash_password(body.password, user["salt"]), user["hash"]):
        raise HTTPException(status_code=401, detail="Wrong username or password")
    token = secrets.token_hex(32)
    with lock:
        data = load_data()
        data["tokens"][token] = {"username": body.username, "expires": time.time() + TOKEN_SECONDS}
        save_data(data)
    return {"token": token}


@app.get("/internal/verify")
def verify(response: Response, authorization: str = Header(default="")):
    # Nginx calls this before every protected request
    token = load_data()["tokens"].get(authorization.removeprefix("Bearer "))
    if not token or token["expires"] < time.time():
        raise HTTPException(status_code=401, detail="Please log in")
    response.headers["X-User"] = token["username"]
    return {"username": token["username"]}
