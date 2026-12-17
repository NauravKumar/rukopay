"""Tests the whole application through the API gateway.
Run:  python3 test_rukopay.py
Or:   python3 test_rukopay.py http://YOUR-LOAD-BALANCER-ADDRESS
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost").rstrip("/")
token = ""
failed = 0


def api(method, path, body=None):
    request = urllib.request.Request(
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            status, text = reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        status, text = error.code, error.read().decode()
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def check(name, passed):
    global failed
    print("PASS" if passed else "FAIL", "-", name)
    if not passed:
        failed += 1


number = str(int(time.time()))
me = {"username": "test" + number, "password": "demo-pass-1"}

check("gateway is healthy", api("GET", "/health")[0] == 200)
check("frontend page loads", "RukoPay" in api("GET", "/")[1])
check("no login, no balance", api("GET", "/api/wallet")[0] == 401)
check("sign up", api("POST", "/api/auth/signup", me)[0] == 200)
token = api("POST", "/api/auth/login", me)[1].get("token", "")
check("log in", token != "")
check("profile exists", api("GET", "/api/user")[1].get("username") == me["username"])
check("opening balance is 100000", api("GET", "/api/wallet")[1].get("balance") == 100000)

friend = api("POST", "/api/payees", {"name": "Friend", "upi_id": "friend" + number + "@demo"})[1]["id"]
scammer_upi = "lottery" + number + "@demo"
scammer = api("POST", "/api/payees", {"name": "Lottery Agent", "upi_id": scammer_upi})[1]["id"]
check("report a scam", api("POST", "/api/reports", {"upi_id": scammer_upi, "reason": "Fake prize"})[0] == 200)

check("safety check finds the report", api("GET", "/api/reports/check?upi_id=" + scammer_upi)[1].get("reports") == 1)

result = api("POST", "/api/payments", {"payee_id": friend, "amount": 500})[1]
check("safe payment of 500 goes through", result.get("status") == "completed")
check("balance is now 99500", api("GET", "/api/wallet")[1].get("balance") == 99500)

result = api("POST", "/api/payments", {"payee_id": scammer, "amount": 50000})[1]
check("risky payment of 50000 is held", result.get("status") == "held")
check("three reasons are given", len(result.get("reasons", [])) == 3)
check("money has not moved", api("GET", "/api/wallet")[1].get("balance") == 99500)
hold = "/api/payments/" + result.get("hold_id", "none")
check("cancel the held payment", api("POST", hold + "/cancel")[0] == 200)
check("a cancelled payment cannot be approved", api("POST", hold + "/approve")[0] == 409)

result = api("POST", "/api/payments", {"payee_id": friend, "amount": 20000})[1]
hold = "/api/payments/" + result.get("hold_id", "none")
check("large payment to a new payee is held", result.get("status") == "held")
check("approve it", api("POST", hold + "/approve")[1].get("status") == "completed")
check("it cannot be approved twice", api("POST", hold + "/approve")[0] == 409)
check("balance is now 79500", api("GET", "/api/wallet")[1].get("balance") == 79500)
check("payment over the limit is refused", api("POST", "/api/payments", {"payee_id": friend, "amount": 75001})[0] == 400)

statement = api("GET", "/api/statement")[1]
check("statement shows 2 payments, 20500 total", (statement.get("payments"), statement.get("total_spent")) == (2, 20500))
check("notifications were saved", len(api("GET", "/api/notifications")[1]) == 5)
check("add 5000 demo money", api("POST", "/api/wallet/add", {"amount": 5000})[1].get("balance") == 84500)
check("ledger is not public", api("GET", "/api/ledger")[0] == 404)

print("\nALL TESTS PASSED" if failed == 0 else f"\n{failed} TEST(S) FAILED")
sys.exit(1 if failed else 0)
