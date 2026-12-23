"""
Fixtures: what a test can ask for by naming it as an argument.

Every test that asks for `alice` or `ben` gets a brand-new customer, so tests
never share data and can run in any order.
"""
import uuid
from dataclasses import dataclass, field

import httpx
import pytest

BASE_URL = "http://localhost:8000"


@dataclass
class Customer:
    """A customer who is logged in to the API."""

    email: str
    password: str
    api: httpx.Client  # sends requests as this customer
    accounts: dict[str, str] = field(default_factory=dict)  # name -> number

    def balance(self, account_name: str) -> str:
        response = self.api.get(f"/api/accounts/{self.accounts[account_name]}")
        assert response.status_code == 200
        return response.json()["balance"]


@pytest.fixture
def new_customer():
    """A function that creates a customer with the accounts you choose."""
    clients = []

    def create(name: str, accounts: dict[str, str]) -> Customer:
        email = f"{name.lower()}-{uuid.uuid4().hex[:8]}@example.com"
        password = "test-password"
        api = httpx.Client(base_url=BASE_URL)
        clients.append(api)

        created = api.post(
            "/api/test/customers",
            json={"name": name, "email": email, "password": password, "accounts": accounts},
        )
        assert created.status_code == 201, created.text

        login = api.post("/api/login", json={"email": email, "password": password})
        assert login.status_code == 200, login.text
        api.headers["Authorization"] = f"Bearer {login.json()['token']}"

        numbers = {account["name"]: account["number"] for account in created.json()}
        return Customer(email, password, api, numbers)

    yield create
    for client in clients:
        client.close()


@pytest.fixture
def alice(new_customer) -> Customer:
    return new_customer("Alice", {"Everyday": "100.00", "Savings": "50.00"})


@pytest.fixture
def ben(new_customer) -> Customer:
    return new_customer("Ben", {"Everyday": "20.00"})


@pytest.fixture
def request_id() -> str:
    """A new id for one transfer request."""
    return str(uuid.uuid4())
