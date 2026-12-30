"""Read-only tools for the SoSoValue v1 index directory and market data."""

import re

from fastmcp import FastMCP

from .client import READ_ONLY, MarketAPI, segment
from .v1 import OHLC, Interval, Limit, PublicRow, Timestamp, kline_params, parse_row, parse_rows


class IndexConstituent(PublicRow):
    currency_id: str | None = None
    symbol: str | None = None
    weight: str | None = None


class IndexSnapshot(PublicRow):
    price: str | None = None
    change_pct_24h: str | None = None
    roi_7d: str | None = None
    roi_1m: str | None = None
    roi_3m: str | None = None
    roi_1y: str | None = None
    ytd: str | None = None


def _ticker(value: str) -> str:
    ticker = segment(value)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", ticker):
        raise ValueError("Choose an index_ticker returned by list_indices.")
    return ticker


def register(server: FastMCP, api: MarketAPI) -> None:
    """Register the four public index queries."""

    @server.tool(annotations=READ_ONLY)
    async def list_indices() -> list[str]:
        """List SoSoValue index tickers. Choose an index_ticker here before requesting data."""
        raw = await api.get("/v1/indices")
        if raw is None:
            return []
        if not isinstance(raw, list) or not all(isinstance(t, str) for t in raw):
            raise ValueError("Expected a list of index tickers from the API.")
        return [_ticker(ticker) for ticker in raw]

    @server.tool(annotations=READ_ONLY)
    async def get_index_constituents(index_ticker: str) -> list[IndexConstituent]:
        """Get current constituents for a SoSoValue index. A weight of 0.25 means 25%."""
        raw = await api.get(f"/v1/indices/{_ticker(index_ticker)}/constituents")
        return parse_rows(IndexConstituent, raw)

    @server.tool(annotations=READ_ONLY)
    async def get_index_market_snapshot(index_ticker: str) -> IndexSnapshot:
        """Get a SoSoValue index price, 24-hour change and returns. A return of 0.03 means 3%."""
        raw = await api.get(f"/v1/indices/{_ticker(index_ticker)}/market-snapshot")
        return IndexSnapshot() if raw is None else parse_row(IndexSnapshot, raw)

    @server.tool(annotations=READ_ONLY)
    async def get_index_klines(
        index_ticker: str,
        interval: Interval,
        start_time: Timestamp | None = None,
        end_time: Timestamp | None = None,
        limit: Limit | None = None,
    ) -> list[OHLC]:
        """Get daily SoSoValue index OHLC bars. Use 1d and inclusive Unix millisecond bounds."""
        raw = await api.get(
            f"/v1/indices/{_ticker(index_ticker)}/klines",
            params=kline_params(interval, start_time, end_time, limit),
        )
        return parse_rows(OHLC, raw)
