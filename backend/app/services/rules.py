from datetime import date
from decimal import Decimal


def decide(tool, order, amount, refunded, repeated, today=None):
    status = order["status"]
    if tool in ("update_shipping_address", "cancel_order") and status != "pending":
        return "deny", "Only pending orders can be changed or cancelled."
    if tool == "update_shipping_address":
        return "allow", "Pending order."
    if tool == "issue_refund":
        if status not in ("delivered", "disputed"):
            return "deny", "Refunds require a delivered or disputed order."
        if (
            status == "delivered"
            and not 0 <= ((today or date.today()) - order["delivery_date"]).days <= 30
        ):
            return "deny", "The delivery is outside the 30-day refund window."
        if amount <= 0 or amount > order["amount"] - refunded:
            return (
                "deny",
                "The refund must be positive and cannot exceed the unrefunded payment."
                if refunded
                else "The refund must be positive and cannot exceed the payment received.",
            )
        if status == "disputed":
            return "needs_approval", "The order is disputed."
        if repeated:
            return "needs_approval", "Another refund was requested within 30 days."
    exposure = amount + refunded if tool == "issue_refund" else order["amount"]
    if exposure >= Decimal(50):
        return "needs_approval", "The amount including earlier refunds reaches $50."
    return "allow", "Eligible and below the approval threshold."
