import json
import os
from datetime import datetime, timezone
from threading import Lock

from fastapi import FastAPI, Header
from pydantic import BaseModel, Field

app = FastAPI(title="notification")

DATA_FILE = "data/notifications.json"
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
    return {"status": "ok", "service": "notification"}


class Notification(BaseModel):
    username: str
    message: str = Field(max_length=300)


@app.post("/internal/notifications")
def add_notification(body: Notification):
    with lock:
        data = load_data()
        data.setdefault(body.username, []).append({
            "message": body.message,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        save_data(data)
    return {"message": "Saved"}


@app.get("/notifications")
def my_notifications(x_user: str = Header()):
    # Newest first
    return load_data().get(x_user, [])[::-1]
