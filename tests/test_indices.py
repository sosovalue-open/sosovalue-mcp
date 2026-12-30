"""Exercise the four index tools through MCP with synthetic HTTP responses."""

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from sosovalue_mcp.client import MarketAPI
from sosovalue_mcp.server import create_server

FAKE = "offline-index-fixture"
TICKER = {"index_ticker": "ssiMAG7"}


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("SOSOVALUE_API_KEY", FAKE)
    responses = {}
    calls = []

    def reply(request):
        assert request.method == "GET"
        assert request.url.host == "openapi.sosovalue.com"
        assert request.headers["x-soso-api-key"] == FAKE
        assert FAKE not in str(request.url)
        calls.append((request.url.path, dict(request.url.params)))
        body = responses[request.url.path]
        return httpx.Response(200, text='{"code":0,"data":' + body + '}')

    api = MarketAPI(transport=httpx.MockTransport(reply))
    return Client(create_server(api)), responses, calls


async def test_directory_and_constituents_preserve_case_ids_and_weights(session):
    client, responses, calls = session
    responses["/openapi/v1/indices"] = '["ssiMAG7","ssiLayer1"]'
    path = "/openapi/v1/indices/ssiMAG7/constituents"
    responses[path] = """[
        {"currency_id":9007199254740993,"symbol":"btc","weight":0.1234567890123456789,"extra":"omit"},
        {"currency_id":"42","symbol":"eth","weight":0},
        {"currency_id":"43","symbol":"sol","weight":null}
    ]"""
    async with client:
        tickers = (await client.call_tool("list_indices", {})).structured_content["result"]
        assert tickers == ["ssiMAG7", "ssiLayer1"]
        result = await client.call_tool("get_index_constituents", {"index_ticker": f" {tickers[0]} "})
    assert calls == [("/openapi/v1/indices", {}), (path, {})]
    assert result.structured_content["result"] == [
        {"currency_id": "9007199254740993", "symbol": "btc", "weight": "0.1234567890123456789"},
        {"currency_id": "42", "symbol": "eth", "weight": "0"},
        {"currency_id": "43", "symbol": "sol", "weight": None},
    ]


async def test_snapshot_preserves_fractional_returns_and_limits_output(session):
    client, responses, calls = session
    path = "/openapi/v1/indices/ssiMAG7/market-snapshot"
    responses[path] = """{"price":123.4500,"change_pct_24h":-0.0016,"roi_7d":0.01234567890123456789,
        "roi_1m":0,"roi_3m":null,"roi_1y":"0.1500","ytd":-0.24,"internal_note":"omit"}"""
    async with client:
        result = await client.call_tool("get_index_market_snapshot", TICKER)
    assert calls == [(path, {})]
    assert result.structured_content == {
        "price": "123.4500", "change_pct_24h": "-0.0016", "roi_7d": "0.01234567890123456789",
        "roi_1m": "0", "roi_3m": None, "roi_1y": "0.1500", "ytd": "-0.24",
    }


async def test_klines_use_inclusive_milliseconds_and_no_volume(session):
    client, responses, calls = session
    path = "/openapi/v1/indices/ssiMAG7/klines"
    responses[path] = """[{"timestamp":86400000,"open":8.25,"high":10.50,"low":6,"close":9,
        "volume":123},{"timestamp":0,"close":0}]"""
    async with client:
        args = {**TICKER, "interval": "1d"}
        result = await client.call_tool(
            "get_index_klines", {**args, "start_time": 0, "end_time": 86400000, "limit": 501}
        )
        responses[path] = "[]"
        empty = await client.call_tool("get_index_klines", args)
    assert calls == [
        (path, {"interval": "1d", "start_time": "0", "end_time": "86400000", "limit": "500"}),
        (path, {"interval": "1d"}),
    ]
    first, second = result.structured_content["result"]
    assert first == {
        "timestamp": 86400000, "open": "8.25", "high": "10.50", "low": "6", "close": "9",
    }
    assert second["timestamp"] == 0 and second["close"] == "0"
    assert empty.structured_content["result"] == []


@pytest.mark.parametrize("changes", [
    {"index_ticker": ""}, {"index_ticker": "a/b"}, {"index_ticker": "not a ticker"},
    {"interval": "1h"}, {"limit": 0}, {"start_time": -1}, {"start_time": 10, "end_time": 9},
])
async def test_invalid_query_uses_no_quota(session, changes):
    client, _, calls = session
    async with client:
        with pytest.raises(ToolError):
            await client.call_tool("get_index_klines", {**TICKER, "interval": "1d", **changes})
    assert calls == []


@pytest.mark.parametrize("body", ['{"list":[]}', '[null]', '[""]', '["bad/ticker"]'])
async def test_malformed_directory(session, body):
    client, responses, _ = session
    responses["/openapi/v1/indices"] = body
    async with client:
        with pytest.raises(ToolError):
            await client.call_tool("list_indices", {})


async def test_key_echo_is_not_returned_or_logged(session, caplog, capsys):
    client, responses, _ = session
    responses["/openapi/v1/indices"] = '["' + FAKE + '"]'
    async with client:
        result = await client.call_tool("list_indices", {}, raise_on_error=False)
    assert result.is_error
    out, err = capsys.readouterr()
    assert FAKE not in str(result.content) + str(result.structured_content) + caplog.text + out + err
