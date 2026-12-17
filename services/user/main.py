import json
import os
from threading import Lock

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="user")

DATA_FILE = "data/users.json"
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
    return {"status": "ok", "service": "user"}


class NewUser(BaseModel):
    username: str


class Profile(BaseModel):
    full_name: str = Field(max_length=60)
    city: str = Field(max_length=60)


@app.post("/internal/users")
def create_user(body: NewUser):
    with lock:
        data = load_data()
        data.setdefault(body.username, {"full_name": "", "city": ""})
        save_data(data)
    return {"message": "Profile ready"}


@app.get("/user")
def get_profile(x_user: str = Header()):
    data = load_data()
    if x_user not in data:
        raise HTTPException(status_code=404, detail="User not found")
    return {"username": x_user, **data[x_user]}


@app.put("/user")
def update_profile(body: Profile, x_user: str = Header()):
    with lock:
        data = load_data()
        data[x_user] = {"full_name": body.full_name, "city": body.city}
        save_data(data)
    return {"username": x_user, **data[x_user]}
