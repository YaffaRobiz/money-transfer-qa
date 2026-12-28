import pytest

"""Transfer rules, checked through the API."""

def test_transfer_moves_money_between_customers(alice, ben, request_id):
    response = alice.api.post(
        "/api/transfers",
        json={
            "from_account": alice.accounts["Everyday"],
            "to_account": ben.accounts["Everyday"],
            "amount": "30.00",
            "request_id": request_id,
        },
    )

    assert response.status_code == 201
    assert response.json()["amount"] == "30.00"
    # The answer alone proves nothing: check that the money really moved
    assert alice.balance("Everyday") == "70.00"
    assert ben.balance("Everyday") == "50.00"


def test_transfer_money_insufficient_funds(alice, ben, request_id):
    response = alice.api.post(
        "/api/transfers",
        json={
            "from_account": alice.accounts["Everyday"],
            "to_account": ben.accounts["Everyday"],
            "amount": "100.01",
            "request_id": request_id,
        },
    )

    assert response.status_code == 422 , response.text
    assert response.json()["code"] == "insufficient_funds"
    # The answer alone proves nothing: check that the money didn't move
    assert alice.balance("Everyday") == "100.00"
    assert ben.balance("Everyday") == "20.00"


def test_transfer_full_balance(alice, ben, request_id):
    response = alice.api.post(
        "/api/transfers",
        json={
            "from_account": alice.accounts["Everyday"],
            "to_account": ben.accounts["Everyday"],
            "amount": "100.00",
            "request_id": request_id,
        },
    )

    assert response.status_code == 201 , response.text
    assert response.json()["amount"] == "100.00"
    # The answer alone proves nothing: check that the money really move
    assert alice.balance("Everyday") == "0.00"
    assert ben.balance("Everyday") == "120.00"

@pytest.mark.parametrize("amount, expected", [
    ("0", "amount_not_positive"),
    ("-10", "amount_not_positive"),
    ("60.555","too_many_decimals")
    ])
def test_transfer_refuses_invalid_amount(alice, ben, request_id, amount, expected):
    response = alice.api.post(
        "/api/transfers",
        json={
            "from_account": alice.accounts["Everyday"],
            "to_account": ben.accounts["Everyday"],
            "amount": amount,
            "request_id": request_id,
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["code"] == expected
    # The answer alone proves nothing: check that the money didn't move
    assert alice.balance("Everyday") == "100.00"
    assert ben.balance("Everyday") == "20.00"


    

    
    
