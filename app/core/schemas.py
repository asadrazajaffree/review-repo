from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


def strip_required(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


def strip_upper(value: object) -> object:
    if isinstance(value, str):
        return value.strip().upper()
    return value


def strip_lower(value: object) -> object:
    if isinstance(value, str):
        return value.strip().lower()
    return value


def blank_to_none(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value
