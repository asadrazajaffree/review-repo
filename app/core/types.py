from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import enum

from sqlalchemy import Enum, String
from sqlalchemy.types import TypeDecorator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UtcDateTime(TypeDecorator):
    """Persist timezone-aware UTC datetimes as ISO-8601 strings."""

    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError("UtcDateTime requires a datetime value.")
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)


class _ExactDecimal(TypeDecorator):
    """Store decimals as text so SQLite does not coerce them through binary floats.

    Compare these values in Python. SQL range filters on the stored text are not numeric.
    """

    impl = String(40)
    cache_ok = True
    quant: Decimal

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return format(self._quantize(value), "f")

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return self._quantize(value)

    def _quantize(self, value: object) -> Decimal:
        return Decimal(str(value)).quantize(self.quant, rounding=ROUND_HALF_UP)


class Money(_ExactDecimal):
    quant = Decimal("0.01")


class Quantity(_ExactDecimal):
    quant = Decimal("0.001")


def enum_type(enum_cls: type[enum.Enum]) -> Enum:
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=False,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )
