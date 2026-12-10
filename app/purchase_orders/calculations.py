from collections.abc import Iterable
from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANT = Decimal("0.01")
QUANTITY_QUANT = Decimal("0.001")


def quantize_money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def quantize_quantity(value: Decimal) -> Decimal:
    return Decimal(value).quantize(QUANTITY_QUANT, rounding=ROUND_HALF_UP)


def sum_money(amounts: Iterable[Decimal]) -> Decimal:
    return quantize_money(sum(amounts, start=Decimal("0.00")))


def line_amounts(
    quantity: Decimal,
    unit_price: Decimal,
    tax_rate: Decimal,
) -> tuple[Decimal, Decimal, Decimal]:
    quantity = quantize_quantity(quantity)
    unit_price = quantize_money(unit_price)
    tax_rate = quantize_money(tax_rate)
    subtotal = quantize_money(quantity * unit_price)
    tax = quantize_money(subtotal * tax_rate / Decimal("100"))
    total = quantize_money(subtotal + tax)
    return subtotal, tax, total
