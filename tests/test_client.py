"""Synthetic responses only. This module never contacts the live API."""

import httpx
import pytest
from fastmcp.exceptions import ToolError

from sosovalue_mcp.client import MarketAPI, segment

FAKE = "local-test-only"


@pytest.fixture(autouse=True)
def fixture_key(monkeypatch):
    monkeypatch.setenv("SOSOVALUE_API_KEY", FAKE)


async def test_headers_host_precision_metadata_and_null(monkeypatch):
    monkeypatch.setenv("SOSOVALUE_BASE_URL", "https://example.invalid")
    raw = b"""{"code":0,"data":{"price":1.000000000000000001,"score":0.75,
        "net_inflow":0,"eps_estimate":null,"id":9007199254740993,
        "line_items":{"diluted_eps":-1.0000e-12,"revenue":42}},
        "warnings":["partial"],"meta":{"as_of":"2025-01-01","final":false}}"""

    def reply(req):
        assert req.method == "GET"
        assert str(req.url) == "https://openapi.sosovalue.com/openapi/v3/instruments/42/quote?fx=USD"
        assert req.headers["x-soso-api-key"] == FAKE
        return httpx.Response(200, content=raw)

    api = MarketAPI(transport=httpx.MockTransport(reply))
    body = await api.get_envelope("/v3/instruments/42/quote", {"fx": "USD", "venue": None})
    assert body["data"] == {
        "id": "9007199254740993", "price": "1.000000000000000001",
        "score": 0.75, "net_inflow": "0", "eps_estimate": None,
        "line_items": {"diluted_eps": "-1.0000e-12", "revenue": "42"},
    }
    assert body["warnings"] == ["partial"]
    assert body["meta"] == {"as_of": "2025-01-01", "final": False}


@pytest.mark.parametrize("status", [301, 307, 400, 401, 403, 404, 429, 500, 503])
async def test_no_redirects_retries_or_error_echo(status):
    calls = []

    def reply(req):
        calls.append(req.url.host)
        return httpx.Response(status, text=FAKE, headers={"location": "https://example.invalid"})

    api = MarketAPI(transport=httpx.MockTransport(reply))
    with pytest.raises(ToolError, match=f"HTTP {status}") as error:
        await api.get("/v1/currencies")
    assert FAKE not in str(error.value)
    assert calls == ["openapi.sosovalue.com"]


@pytest.mark.parametrize("body", [
    b"not json", b'{"data":[]}', b'{"code":0}', b'{"code":false,"data":[]}',
    b'{"code":0,"data":NaN}', b'{"code":400301,"message":"local-test-only","data":null}',
])
async def test_reject_unusable_or_denied_payload(body):
    api = MarketAPI(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=body)))
    with pytest.raises(ToolError) as error:
        await api.get_envelope("/v3/resolve")
    assert FAKE not in str(error.value)


async def test_timeout():
    def fail(req):
        raise httpx.ReadTimeout(FAKE, request=req)

    api = MarketAPI(transport=httpx.MockTransport(fail))
    with pytest.raises(ToolError, match="connectivity") as error:
        await api.get("/v1/etfs")
    assert FAKE not in str(error.value)


@pytest.mark.parametrize("invalid", [
    "", ".", "..", "/news", "id?x", "tag#x", "%2F", "a\\b", "a\nb", "a" * 257
])
def test_segment(invalid):
    with pytest.raises(ValueError):
        segment(invalid)


@pytest.mark.parametrize("path", [
    "/v1/other", "https://example.invalid/v1/news", "/v1/news?param=x",
    "/v1/indices/ssiMAG7/publish", "/v1/indices/ssiMAG7/market-snapshot/extra",
    "/v3/instruments/../quote", "/v3/parties/%2F/profile",
])
async def test_refuse_unknown_routes(path):
    api = MarketAPI(transport=httpx.MockTransport(lambda req: pytest.fail("unexpected request")))
    with pytest.raises(ToolError):
        await api.get(path)


@pytest.mark.parametrize("path, params", [
    (f"/v1/indices/{FAKE}/constituents", {}),
    ("/v1/news/search", {"keyword": f"example {FAKE}"}),
])
async def test_key_is_never_sent_in_urls(path, params):
    api = MarketAPI(transport=httpx.MockTransport(lambda req: pytest.fail("unexpected request")))
    with pytest.raises(ToolError, match="credentials") as error:
        await api.get(path, params)
    assert FAKE not in str(error.value)


@pytest.mark.parametrize("body", [
    br'{"code":0,"data":{"nested":["value local\u002dtest-only"]}}',
    br'{"code":0,"data":{"local-test-only":null}}',
])
async def test_reject_credential_in_decoded_fields(body):
    api = MarketAPI(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=body)))
    with pytest.raises(ToolError, match="credential") as error:
        await api.get("/v1/indices")
    assert FAKE not in str(error.value)
