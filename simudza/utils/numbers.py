"""Plain number formatting shared by variant labels and admin inputs."""

from decimal import Decimal, InvalidOperation


def plain_decimal(value):
    """Render a decimal without trailing zeros: Decimal("1.00") -> "1"."""
    if value is None or value == "":
        return ""
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"
