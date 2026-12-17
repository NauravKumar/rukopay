import os

import requests
from fastapi import FastAPI, Header, HTTPException

app = FastAPI(title="statement")

LEDGER_URL = os.getenv("LEDGER_URL", "http://ledger:8000")


@app.get("/health")
def health():
    return {"status": "ok", "service": "statement"}


@app.get("/statement")
def my_statement(x_user: str = Header()):
    try:
        reply = requests.get(LEDGER_URL + "/internal/entries/" + x_user, timeout=5)
        reply.raise_for_status()
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Statement is not available, try again")
    entries = reply.json()

    spent_by_payee = {}
    for entry in entries:
        name = entry["payee_name"]
        spent_by_payee[name] = spent_by_payee.get(name, 0) + entry["amount"]

    return {
        "total_spent": sum(entry["amount"] for entry in entries),
        "payments": len(entries),
        "spent_by_payee": spent_by_payee,
        "entries": entries[::-1],
    }
