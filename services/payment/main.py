import os

import requests
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="payment")

PAYEE_URL = os.getenv("PAYEE_URL", "http://payee:8000")
LIMIT_URL = os.getenv("LIMIT_URL", "http://limit:8000")
RISK_URL = os.getenv("RISK_URL", "http://risk:8000")
HOLD_URL = os.getenv("HOLD_URL", "http://hold:8000")
WALLET_URL = os.getenv("WALLET_URL", "http://wallet:8000")
LEDGER_URL = os.getenv("LEDGER_URL", "http://ledger:8000")
NOTIFICATION_URL = os.getenv("NOTIFICATION_URL", "http://notification:8000")


class NewPayment(BaseModel):
    payee_id: str = Field(pattern="^p[0-9]+$")
    amount: int = Field(gt=0)


def call(method, url, body=None):
    """Call another service and return its JSON reply."""
    try:
        reply = requests.request(method, url, json=body, timeout=10)
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="A service is not available, try again")
    if reply.status_code >= 500:
        raise HTTPException(status_code=503, detail="A service is not available, try again")
    if reply.status_code >= 400:
        raise HTTPException(status_code=reply.status_code, detail=reply.json()["detail"])
    return reply.json()


def notify(username, message):
    # A missed alert should never stop a payment
    try:
        call("POST", NOTIFICATION_URL + "/internal/notifications", {"username": username, "message": message})
    except HTTPException:
        print("Could not save notification for", username)


def move_money(username, payee_name, upi_id, amount):
    """Use the limit, take the money, then record it. Undo if a step fails."""
    money = {"username": username, "amount": amount}
    call("POST", LIMIT_URL + "/internal/use", money)
    try:
        call("POST", WALLET_URL + "/internal/debit", money)
    except HTTPException:
        call("POST", LIMIT_URL + "/internal/release", money)
        raise
    try:
        entry = call("POST", LEDGER_URL + "/internal/entries",
                     {**money, "payee_name": payee_name, "upi_id": upi_id})
    except HTTPException:
        call("POST", WALLET_URL + "/internal/credit", money)
        call("POST", LIMIT_URL + "/internal/release", money)
        raise
    notify(username, f"Rs {amount} sent to {payee_name}")
    return {"status": "completed", "transaction_id": entry["id"], "amount": amount, "payee": payee_name}


@app.get("/health")
def health():
    return {"status": "ok", "service": "payment"}


@app.post("/payments")
def send_money(body: NewPayment, x_user: str = Header()):
    payee = call("GET", PAYEE_URL + "/payees/" + body.payee_id)
    call("POST", LIMIT_URL + "/internal/check", {"username": x_user, "amount": body.amount})
    risk = call("POST", RISK_URL + "/internal/score", {
        "upi_id": payee["upi_id"],
        "amount": body.amount,
        "payee_added_on": payee["added_on"],
    })

    if risk["hold"]:
        hold = call("POST", HOLD_URL + "/internal/holds", {
            "username": x_user,
            "payee_name": payee["name"],
            "upi_id": payee["upi_id"],
            "amount": body.amount,
            "reasons": risk["reasons"],
        })
        notify(x_user, f"Rs {body.amount} to {payee['name']} is on hold. Please review it")
        return {"status": "held", "hold_id": hold["id"], "score": risk["score"], "reasons": risk["reasons"]}

    return move_money(x_user, payee["name"], payee["upi_id"], body.amount)


@app.post("/payments/{hold_id}/approve")
def approve(hold_id: str, x_user: str = Header()):
    # Closing the hold first means it can never be paid twice
    hold = call("POST", HOLD_URL + f"/internal/holds/{hold_id}/close", {"username": x_user, "status": "approved"})
    return move_money(x_user, hold["payee_name"], hold["upi_id"], hold["amount"])


@app.post("/payments/{hold_id}/cancel")
def cancel(hold_id: str, x_user: str = Header()):
    hold = call("POST", HOLD_URL + f"/internal/holds/{hold_id}/close", {"username": x_user, "status": "cancelled"})
    notify(x_user, f"You cancelled Rs {hold['amount']} to {hold['payee_name']}")
    return {"status": "cancelled", "hold_id": hold_id}
