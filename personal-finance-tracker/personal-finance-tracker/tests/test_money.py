import pytest

from finance_tracker.money import format_money, parse_amount, to_input


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1", 100),
        ("0.01", 1),
        ("19.99", 1999),
        (" 1250.5 ", 125050),
        ("1,250.50", 125050),
        ("1,234,567", 123456700),
        ("12,34,567", 123456700),
        ("1000000000", 100_000_000_000),
    ],
)
def test_parse_amount(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "0", "-5", "abc", "1.234", "12,50", "1e5", "NaN", "Infinity", "1000000000.01", "१००"],
)
def test_parse_amount_rejects_bad_input(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_formatting():
    assert format_money(123456789) == "₹12,34,567.89"
    assert format_money(1234567890) == "₹1,23,45,678.90"
    assert format_money(123456789, "$", "western") == "$1,234,567.89"
    assert format_money(-5) == "-₹0.05"
    assert format_money(100000) == "₹1,000.00"
    assert to_input(-150) == "-1.50"
