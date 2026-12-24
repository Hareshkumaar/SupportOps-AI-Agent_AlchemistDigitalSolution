from datetime import date, timedelta
from decimal import Decimal

import pytest
from app.services.rules import decide


@pytest.mark.parametrize(
    "days,amount,previous,expected",
    [
        (0, "49.99", "0", "allow"),
        (30, "50", "0", "needs_approval"),
        (31, "1", "0", "deny"),
        (-1, "1", "0", "deny"),
        (5, "10", "40", "needs_approval"),
        (5, "10", "39.99", "allow"),
        (5, "0", "0", "deny"),
        (5, "40.01", "40", "deny"),
        (5, "40", "40", "needs_approval"),
    ],
)
def test_refund_boundaries(days, amount, previous, expected):
    today = date(2026, 12, 22)
    order = {
        "amount": Decimal(80),
        "status": "delivered",
        "delivery_date": today - timedelta(days=days),
    }
    assert (
        decide("issue_refund", order, Decimal(amount), Decimal(previous), False, today)[
            0
        ]
        == expected
    )
