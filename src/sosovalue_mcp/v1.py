"""Shared v1 response models and time filters for read-only tools."""

from typing import Annotated, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Interval = Literal["1d"]
Timestamp = Annotated[int, Field(ge=0, description="Unix time in milliseconds")]
Limit = Annotated[int, Field(ge=1)]


class PublicRow(BaseModel):
    """Keep the declared fields and preserve numeric text supplied by the API."""

    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True, hide_input_in_errors=True)


class OHLC(PublicRow):
    timestamp: int | None = None
    open: str | None = None
    high: str | None = None
    low: str | None = None
    close: str | None = None


Row = TypeVar("Row", bound=PublicRow)


def parse_row(model: type[Row], raw: object) -> Row:
    try:
        return model.model_validate(raw)
    except ValidationError:
        raise ValueError("The API returned an unexpected record format.") from None


def parse_rows(model: type[Row], raw: object) -> list[Row]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("Expected a list of records from the API.")
    return [parse_row(model, record) for record in raw]


def time_range(start: int | None, end: int | None) -> dict[str, int | None]:
    if start is not None and end is not None and start > end:
        raise ValueError("start_time must be on or before end_time.")
    return {"start_time": start, "end_time": end}


def kline_params(
    interval: Interval, start: int | None, end: int | None, limit: int | None
) -> dict[str, str | int | None]:
    return {
        "interval": interval,
        **time_range(start, end),
        "limit": min(limit, 500) if limit is not None else None,
    }
