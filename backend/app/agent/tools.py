from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Lookup(Arguments):
    """Read this customer's orders by number or their own email. Omit both to list orders."""

    order_id: PositiveInt | None = Field(default=None, le=2147483647)
    email: str | None = Field(default=None, max_length=254)


class LatestTicket(Arguments):
    """Read the customer's latest support ticket or escalation status, optionally for a specific order."""

    order_id: PositiveInt | None = Field(default=None, le=2147483647)


class OrderAction(Arguments):
    order_id: PositiveInt = Field(le=2147483647)
    reason: str = Field(default="Requested by customer", max_length=400)


class DeliveryClaim(Arguments):
    """Record an explicit customer report that an order marked delivered never arrived."""

    order_id: PositiveInt = Field(le=2147483647)


class Address(OrderAction):
    """Change the shipping address to the exact address supplied by the customer."""

    new_address: str = Field(min_length=5, max_length=300)


class Refund(OrderAction):
    """Request a refund. Omit amount for a full remaining-balance refund."""

    amount: Decimal | None = Field(default=None, gt=0, decimal_places=2, max_digits=12)


class Escalate(Arguments):
    """Refer a support issue to a human."""

    ticket_id: UUID | None = None
    order_id: PositiveInt | None = Field(default=None, le=2147483647)
    summary: str = Field(min_length=1, max_length=400)
    priority: Literal["normal", "high"] = "normal"


SCHEMAS = {
    "lookup_order": Lookup,
    "lookup_latest_ticket": LatestTicket,
    "report_nonreceipt": DeliveryClaim,
    "cancel_order": OrderAction,
    "update_shipping_address": Address,
    "issue_refund": Refund,
    "escalate_to_human": Escalate,
}
