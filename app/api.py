"""The JSON API, under /api."""
import os
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from psycopg import errors
from pydantic import BaseModel, Field

from app import bank
from app.db import pool

router = APIRouter(prefix="/api")


def bearer_token(authorization: Annotated[str, Header()] = "") -> str:
    return authorization.removeprefix("Bearer ").strip()


Token = Annotated[str, Depends(bearer_token)]


def show_account(account: dict) -> dict:
    return {
        "number": account["number"],
        "name": account["name"],
        "balance": bank.format_amount(account["balance_cents"]),
    }


class Login(BaseModel):
    email: str
    password: str


class NewTransfer(BaseModel):
    from_account: str
    to_account: str
    amount: str = Field(examples=["12.50"])
    request_id: str = Field(min_length=1, max_length=100)


@router.post("/login")
def log_in(body: Login) -> dict:
    with pool.connection() as conn:
        return {"token": bank.log_in(conn, body.email, body.password)}


@router.post("/logout", status_code=204)
def log_out(token: Token) -> None:
    with pool.connection() as conn:
        bank.find_user(conn, token)
        bank.log_out(conn, token)


@router.get("/accounts")
def accounts(token: Token) -> list[dict]:
    with pool.connection() as conn:
        user = bank.find_user(conn, token)
        return [show_account(a) for a in bank.list_accounts(conn, user["id"])]


@router.get("/accounts/{number}")
def account(number: str, token: Token) -> dict:
    with pool.connection() as conn:
        user = bank.find_user(conn, token)
        return show_account(bank.get_account(conn, user["id"], number))


@router.get("/accounts/{number}/transactions")
def transactions(number: str, token: Token) -> list[dict]:
    with pool.connection() as conn:
        user = bank.find_user(conn, token)
        found = bank.get_account(conn, user["id"], number)
        return [
            {
                "transfer_id": row["transfer_id"],
                "amount": bank.format_amount(row["amount_cents"]),
                "other_account": row["other_account"],
                "created_at": row["created_at"].isoformat(),
            }
            for row in bank.list_transactions(conn, found["id"])
        ]


@router.post("/transfers", status_code=201)
def transfer(body: NewTransfer, token: Token, response: Response) -> dict:
    """201 for a new transfer, 200 when the same request was already done."""
    with pool.connection() as conn:
        user = bank.find_user(conn, token)
        made, is_new = bank.make_transfer(
            conn, user["id"], body.from_account, body.to_account, body.amount, body.request_id
        )
    if not is_new:
        response.status_code = 200
    return {
        "id": made["id"],
        "from_account": body.from_account,
        "to_account": body.to_account,
        "amount": bank.format_amount(made["amount_cents"]),
    }


# ── For tests only ─────────────────────────────────────────────
class NewCustomer(BaseModel):
    name: str
    email: str
    password: str
    accounts: dict[str, str] = Field(examples=[{"Everyday": "100.00"}])


if os.environ.get("TEST_MODE") == "1":

    @router.post("/test/customers", status_code=201)
    def create_customer(body: NewCustomer) -> list[dict]:
        """Create a customer with accounts, so each test can have its own data."""
        balances = {
            name: 0 if amount == "0.00" else bank.parse_amount(amount)
            for name, amount in body.accounts.items()
        }
        try:
            with pool.connection() as conn:
                created = bank.create_customer(conn, body.name, body.email, body.password, balances)
        except errors.UniqueViolation:
            raise bank.BankError(409, "email_taken", "This email is already used.") from None
        return [show_account(a) for a in created]
