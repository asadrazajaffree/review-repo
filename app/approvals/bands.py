from decimal import Decimal


def bands_overlap(
    left_min: Decimal,
    left_max: Decimal | None,
    right_min: Decimal,
    right_max: Decimal | None,
) -> bool:
    left_hi = left_max if left_max is not None else Decimal("Infinity")
    right_hi = right_max if right_max is not None else Decimal("Infinity")
    return left_min < right_hi and right_min < left_hi


def band_contains(min_amount: Decimal, max_amount: Decimal | None, total: Decimal) -> bool:
    if total < min_amount:
        return False
    if max_amount is None:
        return True
    return total < max_amount
