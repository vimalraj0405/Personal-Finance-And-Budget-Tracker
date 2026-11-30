"""Money helpers.

Amounts are stored as integers in the smallest unit (paise, cents) so that
totals never suffer from floating-point rounding errors.
"""

import re
from decimal import Decimal

MAX_MINOR = 100_000_000_000  # 1,000,000,000.00

_AMOUNT = re.compile(
    r"(?:[0-9]+"  # 1234567
    r"|[0-9]{1,3}(?:,[0-9]{3})+"  # 1,234,567
    r"|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}"  # 12,34,567
    r")(?:\.[0-9]{1,2})?"
)


def parse_amount(text: str) -> int:
    """Turn user input such as '1,250.50' into 125050."""
    text = (text or "").strip()
    if not _AMOUNT.fullmatch(text):
        raise ValueError(
            "Amount must be a positive number with at most 2 decimals, e.g. 1250.50"
        )
    minor = int(Decimal(text.replace(",", "")) * 100)
    if minor <= 0:
        raise ValueError("Amount must be greater than zero")
    if minor > MAX_MINOR:
        raise ValueError("Amount is too large")
    return minor


def to_input(minor: int) -> str:
    """Plain decimal text for form fields and CSV files: 125050 -> '1250.50'."""
    sign = "-" if minor < 0 else ""
    whole, fraction = divmod(abs(minor), 100)
    return f"{sign}{whole}.{fraction:02d}"


def format_money(minor: int, symbol: str = "₹", style: str = "indian") -> str:
    """Format for display with Indian (12,34,567) or western (1,234,567) commas."""
    sign = "-" if minor < 0 else ""
    whole, fraction = divmod(abs(minor), 100)
    if style == "indian":
        digits = str(whole)
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        grouped = ",".join(groups + [tail])
    else:
        grouped = f"{whole:,}"
    return f"{sign}{symbol}{grouped}.{fraction:02d}"
