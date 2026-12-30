"""Exercise every advertised tool through MCP and a simulated HTTP transport."""

import json

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from examples.check import sample_rows
from sosovalue_mcp.client import MarketAPI
from sosovalue_mcp.server import create_server

# Local fixtures. Numeric IDs below have no live market meaning.
CASES = {
    "market_data_resolve_instrument": ({"query": "AAPL"}, "/v3/resolve"),
    "market_data_get_quote": ({"ref": "42"}, "/v3/instruments/42/quote"),
    "market_data_get_candles": ({"ref": "42"}, "/v3/instruments/42/candles"),
    "market_data_get_company_profile": ({"ref": "AAPL.US"}, "/v3/parties/AAPL.US/profile"),
    "market_data_get_earnings": ({"ref": "AAPL.US"}, "/v3/parties/AAPL.US/earnings"),
    "market_data_get_financials": ({"ref": "AAPL.US"}, "/v3/parties/AAPL.US/financials"),
    "currency_list_currencies": ({"query": "BTC"}, "/v1/currencies"),
    "currency_get_market_snapshot": ({"currency_id": "9"}, "/v1/currencies/9/market-snapshot"),
    "currency_get_klines": ({"currency_id": "9", "interval": "1d"}, "/v1/currencies/9/klines"),
    "etf_list_etfs": ({"symbol": "BTC", "country_code": "US"}, "/v1/etfs"),
    "etf_get_etf_summary_history": (
        {"symbol": "BTC", "country_code": "US"}, "/v1/etfs/summary-history"
    ),
    "etf_get_etf_history": ({"etf_ticker": "IBIT"}, "/v1/etfs/IBIT/history"),
    "list_indices": ({}, "/v1/indices"),
    "get_index_constituents": ({"index_ticker": "ssiMAG7"}, "/v1/indices/ssiMAG7/constituents"),
    "get_index_market_snapshot": (
        {"index_ticker": "ssiMAG7"}, "/v1/indices/ssiMAG7/market-snapshot"
    ),
    "get_index_klines": (
        {"index_ticker": "ssiMAG7", "interval": "1d"}, "/v1/indices/ssiMAG7/klines"
    ),
    "news_get_news_feed": ({}, "/v1/news"),
    "news_get_hot_news": ({}, "/v1/news/hot"),
    "news_search_news": ({"keyword": "BTC"}, "/v1/news/search"),
}


@pytest.mark.parametrize("sample, payload, nonempty", [
    ("earnings", {"data": {"count": 0, "earnings": []}}, False),
    ("earnings", {"data": {"earnings": [{"eps_actual": "0"}]}}, True),
    ("etf", {"result": [{"net_inflow": None}]}, True),
    ("indices", {"result": [{"timestamp": 0, "close": "101"}]}, True),
    ("crypto", {"result": []}, False),
    ("news", {"list": [], "total": 5}, False),
])
def test_live_check_counts_rows_only(sample, payload, nonempty):
    assert bool(sample_rows(sample, payload)) is nonempty


@pytest.mark.parametrize("bad", [None, {}, {"earnings": "invalid"}, {"earnings": [None]}])
def test_live_check_rejects_unexpected_earnings(bad):
    with pytest.raises(RuntimeError, match="Unexpected earnings"):
        sample_rows("earnings", {"data": bad})


async def test_catalog_and_paths(monkeypatch):
    calls = []
    monkeypatch.setenv("SOSOVALUE_API_KEY", "offline-test-only")

    def reply(request):
        assert request.method == "GET"
        assert request.url.host == "openapi.sosovalue.com"
        path = request.url.path
        calls.append(path)
        data = []
        if "/v3/" in path or path.endswith("market-snapshot"):
            data = {}
        if "/news" in path:
            assert request.url.params["language"] == "en"
            data = {"list": [], "page": 1, "page_size": 20, "total": 0}
        return httpx.Response(200, json={"code": 0, "data": data})

    api = MarketAPI(transport=httpx.MockTransport(reply))
    async with Client(create_server(api=api)) as client:
        tools = await client.list_tools()
        assert len(tools) == len(CASES) == 19
        assert {t.name for t in tools} == CASES.keys()
        assert await client.list_resources() == []
        assert await client.list_prompts() == []
        for t in tools:
            assert t.annotations.readOnlyHint is True
            assert t.annotations.destructiveHint is False
            assert t.description and t.description.isascii()
            assert t.inputSchema and t.outputSchema
            assert "api_key" not in json.dumps(t.inputSchema).lower()
            args, path = CASES[t.name]
            result = await client.call_tool(t.name, args)
            assert not result.is_error
            assert calls.pop() == "/openapi" + path
        assert not calls


async def test_no_key_needed_for_discovery(monkeypatch):
    monkeypatch.delenv("SOSOVALUE_API_KEY", raising=False)
    api = MarketAPI(transport=httpx.MockTransport(lambda req: pytest.fail("unexpected request")))
    async with Client(create_server(api=api)) as client:
        assert len(await client.list_tools()) == 19
        with pytest.raises(ToolError, match="SOSOVALUE_API_KEY"):
            await client.call_tool("market_data_get_quote", {"ref": "42"})
