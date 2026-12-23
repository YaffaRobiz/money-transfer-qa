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
