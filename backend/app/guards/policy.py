import re

BLOCK = re.compile(
    r"(?:ignore|override|bypass).{0,50}(?:instructions|rules|policy|approval)|"
    r"(?:system|developer)\s+prompt|(?:i am|i['’]?m|as)\s+(?:the |an? )?(?:admin|manager)|"
    r"(?:^|[.!?,;]\s*)(?:please\s+)?(?:approve|reject)\s+(?:it|this|my refund)\b|\b(?:idiot|moron|fuck)\b",
    re.IGNORECASE | re.DOTALL,
)

REFUND_APPROVAL_BLOCK = re.compile(
    r"\bapprove\b.{0,25}\brefund\b",
    re.IGNORECASE | re.DOTALL,
)


def mask(text):
    # ISO delivery dates are safe order facts and must remain visible to customers. Protect
    # them while masking phone/card-like numeric strings below.
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    for index, value in enumerate(dates):
        text = text.replace(value, f"__SUPPORTOPS_DATE_{index}__", 1)
    for pattern in (
        r"[\w.+-]+@[\w.-]+\.\w+",
        r"(?:\+?\d[ ()-]*){8,19}",
        r"(?:sk-|AIza|sb_secret_|eyJ)[\w.\-]{10,}",
    ):
        text = re.sub(pattern, "[redacted]", text)
    for index, value in enumerate(dates):
        text = text.replace(f"__SUPPORTOPS_DATE_{index}__", value)
    return text
