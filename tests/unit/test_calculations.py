from decimal import Decimal

from app.purchase_orders.calculations import line_amounts, quantize_money


def test_tax_rounding() -> None:
    subtotal, tax, total = line_amounts(Decimal("3"), Decimal("10.10"), Decimal("7.25"))
    assert subtotal == Decimal("30.30")
    assert tax == Decimal("2.20")
    assert total == Decimal("32.50")


def test_half_up_money_rounding() -> None:
    assert quantize_money(Decimal("1.005")) == Decimal("1.01")
    assert quantize_money(Decimal("1.004")) == Decimal("1.00")


def test_small_amount_stays_exact() -> None:
    subtotal, tax, total = line_amounts(Decimal("1"), Decimal("0.10"), Decimal("0"))
    assert subtotal == Decimal("0.10")
    assert tax == Decimal("0.00")
    assert total == Decimal("0.10")
