import os
from datetime import date

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="risk")

SCAM_REPORT_URL = os.getenv("SCAM_REPORT_URL", "http://scam-report:8000")

NEW_PAYEE_DAYS = 7
LARGE_AMOUNT = 10000
HOLD_SCORE = 60  # a score of 60 or more pauses the payment


class Payment(BaseModel):
    upi_id: str
    amount: int
    payee_added_on: date


@app.get("/health")
def health():
    return {"status": "ok", "service": "risk"}


@app.post("/internal/score")
def score_payment(payment: Payment):
    try:
        reply = requests.get(
            SCAM_REPORT_URL + "/internal/count", params={"upi_id": payment.upi_id}, timeout=5
        )
        reply.raise_for_status()
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Scam check is not available, try again")
    reports = reply.json()["reports"]

    score = 0
    reasons = []

    if (date.today() - payment.payee_added_on).days < NEW_PAYEE_DAYS:
        score += 30
        reasons.append("This payee was added recently")
    if payment.amount >= LARGE_AMOUNT:
        score += 30
        reasons.append("This is a large amount")
    if reports > 0:
        score += 40
        reasons.append(f"Reported for scams by {reports} user(s)")

    return {"score": score, "hold": score >= HOLD_SCORE, "reasons": reasons}
