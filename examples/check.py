"""Start a local stdio session. Only --live makes a data request."""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SAMPLES = {
    "earnings": ("market_data_get_earnings", {"ref": "AAPL.US"}),
    "etf": ("etf_get_etf_history", {"etf_ticker": "IBIT"}),
    "indices": ("get_index_klines", {"index_ticker": "ssimag7", "interval": "1d", "limit": 1}),
    "crypto": ("currency_list_currencies", {"query": "BTC"}),
    "news": ("news_search_news", {"keyword": "Bitcoin", "page_size": 1}),
}


def sample_rows(live: str, payload: dict) -> list:
    """Inspect the rows themselves so that an empty earnings page is reported as empty."""
    if live == "earnings":
        data = payload.get("data")
        rows = data.get("earnings") if isinstance(data, dict) else None
    else:
        rows = payload.get("list" if live == "news" else "result")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise RuntimeError(f"Unexpected {live} response structure.")
    return rows


async def check(live: str | None) -> None:
    env = {"PYTHON_DOTENV_DISABLED": "1", "SOSOVALUE_API_KEY": ""}
    if live:
        key = os.environ.get("SOSOVALUE_API_KEY", "").strip()
        if not key:
            raise SystemExit("Set SOSOVALUE_API_KEY locally before using --live.")
        env["SOSOVALUE_API_KEY"] = key

    # Prefer this checkout when running the example directly from source.
    src = Path(__file__).resolve().parents[1] / "src"
    if (src / "sosovalue_mcp" / "__main__.py").is_file():
        env["PYTHONPATH"] = str(src)
    params = StdioServerParameters(
        command=sys.executable, args=["-B", "-m", "sosovalue_mcp"], env=env
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            if len({t.name for t in tools}) != 19 or len(tools) != 19 or any(
                not t.annotations or t.annotations.readOnlyHint is not True for t in tools
            ):
                raise RuntimeError("Expected 19 distinct read-only tools.")
            print("OK: 19 read-only tools over stdio.")
            if not live:
                return
            name, args = SAMPLES[live]
            result = await client.call_tool(name, args)
            if result.isError:
                raise RuntimeError(f"{name} returned a tool error. Check access and quota.")
            rows = sample_rows(live, result.structuredContent or {})
            print(f"{name} returned a valid response. Nonempty payload: {bool(rows)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", choices=SAMPLES, help="Make one API call using your quota.")
    asyncio.run(check(parser.parse_args().live))
