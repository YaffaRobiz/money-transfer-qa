"""The bank's rules. The web pages and the API both use these functions."""
import hashlib
import hmac
import re
import secrets
from decimal import Decimal

from psycopg import Connection

MAX_AMOUNT = Decimal("1000000.00")
SESSION_HOURS = 12


class BankError(Exception):
    """A request the bank refuses, with a code that tests can rely on."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


# ── Money ──────────────────────────────────────────────────────
def parse_amount(text: str) -> int:
    """Turn "12.50" into 1250 cents, or refuse it."""
    text = text.strip()
    if not re.fullmatch(r"-?[0-9]{1,12}(\.[0-9]+)?", text):
        raise BankError(422, "invalid_amount", "Enter an amount such as 12.50.")
    amount = Decimal(text)
    if amount <= 0:
        raise BankError(422, "amount_not_positive", "The amount must be more than zero.")
    if amount != amount.quantize(Decimal("0.01")) or len(text.partition(".")[2]) > 2:
        raise BankError(422, "too_many_decimals", "Use at most two decimals.")
    if amount > MAX_AMOUNT:
        raise BankError(422, "amount_too_large", "The most you can send at once is €1,000,000.00.")
    return int(amount * 100)


def format_amount(cents: int) -> str:
    """Turn 1250 cents into "12.50"."""
    return str((Decimal(cents) / 100).quantize(Decimal("0.01")))


# ── Customers and login ────────────────────────────────────────
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=2**14, r=8, p=1)
    return f"{salt}${digest.hex()}"


# Checked when the email is unknown, so both kinds of failed login take as long
UNKNOWN_USER_HASH = hash_password(secrets.token_hex(16))


def create_customer(
    conn: Connection, name: str, email: str, password: str, accounts: dict[str, int]
) -> list[dict]:
    user = conn.execute(
        "insert into users (name, email, password_hash) values (%s, %s, %s) returning id",
        (name, email.lower(), hash_password(password)),
    ).fetchone()
    return [
        conn.execute(
            """insert into accounts (user_id, name, opening_balance_cents, balance_cents)
               values (%s, %s, %s, %s) returning *""",
            (user["id"], account_name, cents, cents),
        ).fetchone()
        for account_name, cents in accounts.items()
    ]


def log_in(conn: Connection, email: str, password: str) -> str:
    """Check the password and return a new session token."""
    user = conn.execute(
        "select id, password_hash from users where email = %s", (email.strip().lower(),)
    ).fetchone()
    stored = user["password_hash"] if user else UNKNOWN_USER_HASH
    matches = hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)
    if not user or not matches:
        raise BankError(401, "wrong_credentials", "Wrong email or password.")

    token = secrets.token_urlsafe(32)
    conn.execute(
        """insert into sessions (token, user_id, expires_at)
           values (%s, %s, now() + make_interval(hours => %s))""",
        (token, user["id"], SESSION_HOURS),
    )
    return token


def log_out(conn: Connection, token: str) -> None:
    conn.execute("delete from sessions where token = %s", (token,))


def find_user(conn: Connection, token: str | None) -> dict:
    user = conn.execute(
        """select users.id, users.name from sessions
           join users on users.id = sessions.user_id
           where token = %s and expires_at > now()""",
        (token,),
    ).fetchone()
    if user is None:
        raise BankError(401, "not_logged_in", "Log in first.")
    return user


# ── Accounts ───────────────────────────────────────────────────
def list_accounts(conn: Connection, user_id: int) -> list[dict]:
    return conn.execute(
        "select * from accounts where user_id = %s order by id", (user_id,)
    ).fetchall()


def get_account(conn: Connection, user_id: int, number: str) -> dict:
    """
    Return one of the user's own accounts. Someone else's account gets the same
    answer as one that does not exist, so nobody can find out which ones do.
    """
    account = conn.execute(
        "select * from accounts where number = %s and user_id = %s", (number, user_id)
    ).fetchone()
    if account is None:
        raise BankError(404, "account_not_found", "Account not found.")
    return account


def list_transactions(conn: Connection, account_id: int) -> list[dict]:
    """Money in and out of one account, newest first."""
    return conn.execute(
        """select transfers.id as transfer_id, transfers.created_at, entries.amount_cents,
                  other.number as other_account
           from entries
           join transfers on transfers.id = entries.transfer_id
           join accounts other on other.id = case
             when transfers.from_account_id = entries.account_id then transfers.to_account_id
             else transfers.from_account_id end
           where entries.account_id = %s
           order by entries.id desc""",
        (account_id,),
    ).fetchall()


# ── Transfers ──────────────────────────────────────────────────
def make_transfer(
    conn: Connection, user_id: int, from_number: str, to_number: str, amount: str, request_id: str
) -> tuple[dict, bool]:
    """
    Move money between two accounts. Returns the transfer, and whether it is new:
    a repeated request returns the first transfer and moves nothing.
    """
    cents = parse_amount(amount)
    get_account(conn, user_id, from_number)
    if from_number == to_number:
        raise BankError(422, "same_account", "Choose two different accounts.")

    # Lock both accounts, always in the same order, so that transfers made at
    # the same moment wait for each other instead of using an old balance.
    accounts = {
        row["number"]: row
        for row in conn.execute(
            "select * from accounts where number = any(%s) order by id for update",
            ([from_number, to_number],),
        )
    }
    if to_number not in accounts:
        raise BankError(422, "unknown_recipient", "There is no account with that number.")
    sender, receiver = accounts[from_number], accounts[to_number]

    earlier = conn.execute(
        "select * from transfers where user_id = %s and request_id = %s", (user_id, request_id)
    ).fetchone()
    if earlier:
        same = (earlier["from_account_id"], earlier["to_account_id"], earlier["amount_cents"]) == (
            sender["id"], receiver["id"], cents)
        if not same:
            raise BankError(409, "request_id_reused", "This request was already used for another transfer.")
        return earlier, False

    if sender["balance_cents"] < cents:
        raise BankError(422, "insufficient_funds", "There is not enough money in this account.")

    transfer = conn.execute(
        """insert into transfers (user_id, request_id, from_account_id, to_account_id, amount_cents)
           values (%s, %s, %s, %s, %s) returning *""",
        (user_id, request_id, sender["id"], receiver["id"], cents),
    ).fetchone()
    for account_id, change in ((sender["id"], -cents), (receiver["id"], cents)):
        conn.execute(
            "insert into entries (transfer_id, account_id, amount_cents) values (%s, %s, %s)",
            (transfer["id"], account_id, change),
        )
        conn.execute(
            "update accounts set balance_cents = balance_cents + %s where id = %s",
            (change, account_id),
        )
    return transfer, True
