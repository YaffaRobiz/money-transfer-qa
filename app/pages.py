"""The web pages: login, accounts, new transfer and history."""
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Cookie, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import bank
from app.db import pool

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(Path(__file__).parent / "templates")
templates.env.filters["euros"] = lambda cents: f"{'-' if cents < 0 else ''}€{abs(cents) / 100:,.2f}"

Session = Annotated[str | None, Cookie(alias="session")]


@router.get("/login")
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "login.html", {"email": ""})


@router.post("/login")
def log_in(request: Request, email: Annotated[str, Form()], password: Annotated[str, Form()]):
    try:
        with pool.connection() as conn:
            token = bank.log_in(conn, email, password)
    except bank.BankError as error:
        return templates.TemplateResponse(
            request, "login.html", {"email": email, "error": error.message}, status_code=error.status
        )
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("session", token, httponly=True, samesite="lax")
    return response


@router.post("/logout")
def log_out(session: Session = None) -> RedirectResponse:
    with pool.connection() as conn:
        bank.log_out(conn, session or "")
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("session")
    return response


@router.get("/")
def accounts_page(request: Request, session: Session = None) -> HTMLResponse:
    with pool.connection() as conn:
        user = bank.find_user(conn, session)
        accounts = bank.list_accounts(conn, user["id"])
    return templates.TemplateResponse(request, "accounts.html", {"user": user, "accounts": accounts})


@router.get("/accounts/{number}")
def history_page(request: Request, number: str, sent: int | None = None, session: Session = None):
    with pool.connection() as conn:
        user = bank.find_user(conn, session)
        account = bank.get_account(conn, user["id"], number)
        transactions = bank.list_transactions(conn, account["id"])
    just_sent = next((t for t in transactions if t["transfer_id"] == sent), None)
    return templates.TemplateResponse(
        request,
        "history.html",
        {"user": user, "account": account, "transactions": transactions, "just_sent": just_sent},
    )


@router.get("/transfer")
def transfer_page(request: Request, session: Session = None) -> HTMLResponse:
    with pool.connection() as conn:
        user = bank.find_user(conn, session)
        accounts = bank.list_accounts(conn, user["id"])
    # The page carries its own request id, so clicking Send twice is one transfer
    form = {"request_id": str(uuid.uuid4())}
    return templates.TemplateResponse(
        request, "transfer.html", {"user": user, "accounts": accounts, "form": form}
    )


@router.post("/transfer")
def send_transfer(
    request: Request,
    from_account: Annotated[str, Form()],
    to_account: Annotated[str, Form()],
    amount: Annotated[str, Form()],
    request_id: Annotated[str, Form()],
    session: Session = None,
):
    with pool.connection() as conn:
        user = bank.find_user(conn, session)
        accounts = bank.list_accounts(conn, user["id"])
    to_account = to_account.strip().upper()
    try:
        with pool.connection() as conn:
            made, _ = bank.make_transfer(
                conn, user["id"], from_account, to_account, amount, request_id
            )
    except bank.BankError as error:
        form = {
            "request_id": str(uuid.uuid4()),
            "from_account": from_account,
            "to_account": to_account,
            "amount": amount,
        }
        return templates.TemplateResponse(
            request,
            "transfer.html",
            {"user": user, "accounts": accounts, "form": form, "error": error.message},
            status_code=error.status,
        )
    return RedirectResponse(f"/accounts/{from_account}?sent={made['id']}", status_code=303)
