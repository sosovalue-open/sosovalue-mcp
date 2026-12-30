"""GET requests to the public SoSoValue API. Credentials stay out of MCP arguments."""

import json
import math
import os
import re
from typing import Any, NoReturn
from urllib.parse import quote

import httpx
from fastmcp.exceptions import ToolError

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
_BASE = "https://openapi.sosovalue.com/openapi"
_ROUTES = re.compile(
    r"/(?:v1/(?:currencies(?:/[^/]+/(?:market-snapshot|klines))?"
    r"|indices(?:/[^/]+/(?:constituents|market-snapshot|klines))?"
    r"|etfs(?:/summary-history|/[^/]+/history)?|news(?:/hot|/search)?)"
    r"|v3/(?:resolve|(?:instruments|listings)/[^/]+/(?:quote|candles)"
    r"|parties/[^/]+/(?:profile|earnings|financials)))"
)
_MONEY_FIELDS = frozenset("""
    price change_pct_24h turnover_24h turnover_rate high_24h low_24h marketcap fdv
    max_supply total_supply circulating_supply ath atl down_from_ath cycle_low up_from_cycle_low
    total_net_inflow total_value_traded total_net_assets cum_net_inflow net_inflow cum_inflow
    net_assets currency_share prem_dsc value_traded volume sponsor_fee mkt_price
    last prev_close change change_pct day_volume day_turnover native_day_turnover avg_price
    vol_ratio market_cap float_market_cap native_market_cap native_float_market_cap day_high day_low
    pe_ttm pb high_52w low_52w chg_5m chg_1h chg_24h roi_1w roi_1mo roi_1y roi_ytd
    pre_price pre_change_pct after_price after_change_pct pre_open pre_close reg_open reg_close
    after_open after_close funding_rate funding_rate_apr vol_24h plus_depth_usd minus_depth_usd
    weight roi_7d roi_1m roi_3m ytd
    open high low close turnover eps_actual eps_estimate surprise_pct line_items
""".split())


def segment(value: str) -> str:
    """Escape a single reference. Reject path operators and pre-encoded values."""
    if any(ch in "/\\?#%" or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("Invalid reference characters")
    value = value.strip()
    if value in {"", ".", ".."} or len(value) > 256:
        raise ValueError("Expected a non-empty identifier of at most 256 characters")
    return quote(value, safe="")


class _DecimalToken(str):
    """A JSON decimal before conversion to a binary float."""


def _normalize(value: Any, api_key: str, field: str = "") -> Any:
    # Check decoded JSON so even an escaped key cannot reach MCP output.
    if isinstance(value, str) and api_key in value:
        raise ToolError("Unexpected credential in the API response.")
    if isinstance(value, dict):
        if any(api_key in k for k in value):
            raise ToolError("Unexpected credential in the API response.")
        return {
            k: _normalize(v, api_key, field if field == "line_items" else k)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_normalize(v, api_key, field) for v in value]
    if type(value) is int:
        return str(value) if field in _MONEY_FIELDS or abs(value) >= 2**53 else value
    if isinstance(value, _DecimalToken):
        if field in _MONEY_FIELDS:
            return str(value)
        number = float(value)
        return number if math.isfinite(number) else str(value)
    return value


def _invalid_number(_: str) -> NoReturn:
    raise ValueError("Invalid JSON number")


_HTTP_ERRORS = {
    401: "Check SOSOVALUE_API_KEY.",
    403: "Check your plan and data permissions.",
    429: "Rate limit reached. Wait before trying again.",
}


class MarketAPI:
    """Issue one request per invocation to avoid hidden retries against a user's quota."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None):
        self._transport = transport

    async def get_envelope(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not _ROUTES.fullmatch(path) or any(s in {".", ".."} for s in path.split("/")):
            raise ToolError("Unknown market data endpoint.")
        if re.search(r"[?#\\\s]|%(?:2f|5c|2e|25|00)", path, re.I):
            raise ToolError("Invalid market data path.")
        key = os.environ.get("SOSOVALUE_API_KEY", "").strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ToolError("Set SOSOVALUE_API_KEY in the local server environment. "
                            "Visit https://sosovalue.com/developer to get started.")
        query = {k: v for k, v in (params or {}).items() if v is not None}
        # Never put a mistakenly pasted credential in a URL or HTTP request log.
        if quote(key, safe="") in path or any(key in str(v) for v in query.values()):
            raise ToolError("Do not include credentials in tool arguments.")
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(30, connect=10),
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
            ) as http:
                response = await http.get(
                    _BASE + path,
                    headers={"x-soso-api-key": key, "Accept": "application/json"},
                    params=query,
                )
        except httpx.HTTPError:
            raise ToolError("Could not reach SoSoValue. Check connectivity and retry.") from None
        status = response.status_code
        if status != 200:
            hint = _HTTP_ERRORS.get(status, "Check the request or try again later.")
            raise ToolError(f"SoSoValue HTTP {status}. {hint}")
        try:
            payload = json.loads(
                response.content, parse_float=_DecimalToken, parse_constant=_invalid_number
            )
        except (ValueError, RecursionError):
            raise ToolError("Expected a JSON response from SoSoValue.") from None
        if not isinstance(payload, dict) or type(payload.get("code")) is not int:
            raise ToolError("Unexpected SoSoValue response format.")
        if payload["code"] != 0:
            raise ToolError(f"SoSoValue API code {payload['code']}. Check input and data access.")
        if "data" not in payload:
            raise ToolError("The response has no data field.")
        return _normalize(payload, key)

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return (await self.get_envelope(path, params))["data"]
