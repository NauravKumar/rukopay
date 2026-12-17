# How to explain RukoPay

**In one sentence:** RukoPay is a simulated digital wallet that pauses risky payments before the money leaves.

## What happens when a user sends money

1. The browser sends the request to `api-gateway`.
2. `api-gateway` asks `auth` who the user is, then passes the request to `payment`.
3. `payment` gets the payee's details from `payee` and checks `limit`.
4. `payment` asks `risk` for a score. `risk` asks `scam-report` if the UPI ID was reported.
5. Score below 60: `limit` is used, `wallet` takes the money, `ledger` records it.
6. Score 60 or more: `hold` pauses it until the user approves or cancels.
7. `notification` saves a message for the user.

## Risk score

| Rule | Points |
|---|---|
| Payee added in the last 7 days | 30 |
| Amount of Rs 10,000 or more | 30 |
| UPI ID reported for scams | 40 |

Rs 500 to a new payee scores 30, so it goes through.
Rs 50,000 to a new, reported payee scores 100, so it is held.

## The 14 services

| Service | What to say | Saves data |
|---|---|---|
| frontend | Nginx serving one web page | No |
| api-gateway | Nginx. The only public entry point. Checks login, then routes requests | No |
| auth | Sign-up, login and tokens. Passwords are hashed, never saved as typed | Yes |
| user | The user's name and city (API only, not shown on the page) | Yes |
| wallet | The current balance. Adds and deducts money | Yes |
| ledger | A permanent list of payments. Entries cannot be edited | Yes |
| payee | People who can be paid, and the date they were added | Yes |
| limit | Rs 75,000 per payment and Rs 1,00,000 per day | Yes |
| scam-report | Reports against UPI IDs. One person counts once | Yes |
| hold | Paused payments. They expire after 24 hours | Yes |
| notification | Messages for each user | Yes |
| payment | Coordinates every transfer by calling the other services | No |
| risk | Scores a payment with three simple rules | No |
| statement | Reads the ledger and adds up the spending | No |

## Questions your team may ask

**What if a step fails halfway?**
`payment` undoes the earlier steps. If `ledger` is down, the money goes back to the wallet and the limit is released.

**Can a held payment be approved twice?**
No. The hold is closed first, and a closed hold cannot be used again.

**Can a user call `wallet` directly and add money?**
No. Only `api-gateway` is public, and it has no route to addresses starting with `/internal`.

**How do the services find each other?**
By name, such as `http://wallet:8000`. Docker Compose and Kubernetes both turn the name into an address.

## Limitations to admit honestly

- Data is stored in JSON files. Production would use a database for each service.
- If `payment` itself crashes halfway through a transfer, the undo steps do not run.
- The payee list is shared by all users. A real app would keep one list per user.
- There is no HTTPS yet, so use demo passwords only.
- Services trust each other inside the network. Production would add service-to-service security.
