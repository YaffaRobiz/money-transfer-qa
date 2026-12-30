# Money Transfer: a test automation project

A small money-transfer web app, and automated tests that check it. The app exists only to be tested. No real money or bank data is involved.

**Status: in progress.**

- **Done:** API tests for a normal transfer, sending the full balance, not having enough money, and amounts that are zero, negative or have too many decimals. They run on GitHub after every push.
- **Next:** API tests for the other rules, a written test plan, database checks and browser tests.

**Who built what:** the app and the first example test were built with Claude, an AI assistant. The other tests are written by Yaffa Robinov.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Python 3.13.

```
docker compose up --build --wait
```

Open http://localhost:8000 and log in as one of the demo customers:

| Customer | Email | Password | Accounts |
| --- | --- | --- | --- |
| Alice | alice@example.com | alice-password | ACC-1001, ACC-1002 |
| Ben | ben@example.com | ben-password | ACC-1003, ACC-1004 |

To stop the app, run `docker compose down`. Add `-v` to also delete its data.

## Run the tests

With the app running, in Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r tests/requirements.txt
.venv\Scripts\python -m pytest
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python`.

## The rules

1. An amount is more than zero, has at most two decimals, and is at most €1,000,000.00.
2. A transfer needs enough money in the sending account. Sending the full balance is allowed.
3. The two accounts must be different, and the receiving account must exist.
4. Both balances change together, or neither does.
5. Sending the same request twice moves the money once.
6. Customers see and use only their own accounts, but can send money to anyone's account.

## The API

An interactive version is at http://localhost:8000/docs. Every request except login needs the header `Authorization: Bearer <token>`.

| Request | What it does |
| --- | --- |
| `POST /api/login` | Takes `email` and `password`, returns a `token` |
| `POST /api/logout` | Ends the session |
| `GET /api/accounts` | Lists your accounts |
| `GET /api/accounts/{number}` | Shows one account and its balance |
| `GET /api/accounts/{number}/transactions` | Lists money in and out, newest first |
| `POST /api/transfers` | Takes `from_account`, `to_account`, `amount` and `request_id` |

Amounts are text, such as `"12.50"`. The `request_id` is any text you choose, and it is how the app recognises a repeated request.

A new transfer answers 201, and a repeated one answers 200. A refused request answers with a `code` and a `message`:

| Status | Code | When |
| --- | --- | --- |
| 401 | `wrong_credentials`, `not_logged_in` | Login failed, or there is no valid token |
| 404 | `account_not_found` | The account is not yours or does not exist |
| 409 | `request_id_reused` | The `request_id` belongs to a different transfer |
| 422 | `amount_not_positive`, `too_many_decimals`, `amount_too_large`, `invalid_amount` | The amount breaks rule 1 |
| 422 | `insufficient_funds` | Rule 2 |
| 422 | `same_account`, `unknown_recipient` | Rule 3 |
| 422 | `invalid_request` | A field is missing or has the wrong type |

## The database

PostgreSQL, at `postgresql://bank:bank@localhost:5433/bank`. The tables are described in [`app/schema.sql`](app/schema.sql). Amounts are stored in whole cents.
