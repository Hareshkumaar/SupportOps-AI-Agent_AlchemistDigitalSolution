import re


def demo_call(message):
    """Offline, explicit command subset for local walkthroughs and deterministic tests."""
    message = message.strip()
    parts = re.split(r",|\s+because\s+", message, maxsplit=1, flags=re.I)
    command = parts[0]
    detail = parts[1] if len(parts) > 1 else ""
  
    reason = (
        detail.strip()[:400]
        if detail
        and not re.search(
            r"[$#\d]|\b(?:if|unless|instead|but|cancel)\b", detail, re.IGNORECASE
        )
        else ""
    )
    if reason and re.match(r"(?:please\s+)?refund\b", command, re.IGNORECASE):
        message = command.strip()
    ids = re.findall(r"(?:#|\border\s*#?)\s*(\d+)\b", message, re.IGNORECASE)
    if len(set(ids)) > 1:
        return None, {}
    oid = int(ids[0]) if ids else None
    args = {"order_id": oid}
    if oid and re.search(
        r"\b(?:never|not|haven't|didn't|did not|hasn't|wasn't|was not)\s+(?:been |get |yet )?(?:receive[d]?|deliver(?:ed)?|arrive[d]?|got|come)\b|\b(?:package|parcel|order) (?:is |went )?missing\b",
        message.replace("’", "'"),
        re.IGNORECASE,
    ):
        return "report_nonreceipt", args
    if re.match(
        r"(?:please\s+)?(?:escalate|speak to a human|contact support)\b",
        message,
        re.IGNORECASE,
    ):
        return "escalate_to_human", {
            **args,
            "summary": message[:400],
            "priority": "normal",
        }
    if oid and re.match(
        r"(?:please\s+)?(?:request (?:a )?refund|refund)\b", message, re.IGNORECASE
    ):
        match = re.search(r"\$\s*(\d+(?:\.\d+)?)", message)
        if not re.fullmatch(
            r"(?:please\s+)?(?:request (?:a )?refund|refund)\s+(?:(?:\$[\d.]+)\s+(?:for\s+)?)?(?:order\s*)?#?\d+(?:\s+(?:for\s+)?\$[\d.]+)?[.!]?",
            message,
            re.IGNORECASE,
        ):
            return None, {}
        return "issue_refund", {
            **args,
            "amount": match[1] if match else None,
            "reason": reason or "Requested by customer",
        }
    if oid and re.fullmatch(
        r"(?:please\s+)?cancel\s+(?:order\s*)?#?\d+[.!]?", message, re.IGNORECASE
    ):
        return "cancel_order", args
    addr = re.fullmatch(
        r"(?:change|update) (?:shipping )?address (?:for )?(?:order\s*)?#?\d+ to (.+)",
        message,
        re.IGNORECASE,
    )
    if addr and oid:
        return "update_shipping_address", {**args, "new_address": addr[1]}
    if re.search(r"\b(track|lookup|status|orders|where)\b", message, re.IGNORECASE):
        email = re.search(r"[\w.+-]+@[\w.-]+\.\w+", message)
        return "lookup_order", {**args, "email": email[0] if email else None}
    if not oid and re.search(
        r"\b(?:update|hear|when|refund|anything else|support team|ticket)\b",
        message,
        re.IGNORECASE,
    ):
        return "lookup_latest_ticket", {}
    return None, {}
