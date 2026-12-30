# SoSoValue MCP

Research US earnings, ETF flows, SoSoValue indices, crypto prices and financial news from an MCP client. [Get started with SoSoValue](https://sosovalue.com/developer).

**Private release candidate.** License and copyright approval are pending. Keep this build internal.

This local Python server exposes [19 read-only tools](docs/tools.md) over standard input and output (stdio). It calls the SoSoValue API with your key. No listener, account management, order submission or code execution is exposed as a tool.

## Quick start

Use Python 3.11 or later. From the repository root on macOS or Linux, create an isolated environment and verify tool discovery.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python examples/check.py
```

The check launches a new stdio process and should print `OK: 19 read-only tools over stdio.` It needs no API key. On Windows, activate the virtual environment with `.venv\Scripts\Activate.ps1` in PowerShell and use its Python executable.

### Connect your MCP client

Use the absolute path printed by `python -c "import sys; print(sys.executable)"` as the command. For clients that use an `mcpServers` object, replace the sample path below. The equivalent console command is `sosovalue-mcp-readonly`.

```json
{
  "mcpServers": {
    "sosovalue": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "sosovalue_mcp"]
    }
  }
}
```

Get an API key from the [SoSoValue developer portal](https://sosovalue.com/developer). Set `SOSOVALUE_API_KEY` in the **server process environment** using your client's secret settings. A browser session or OAuth login to the hosted MCP server does not supply this key. Some desktop apps start with a different environment from your shell. Keep keys out of prompts, arguments, screenshots, shared configuration and version control.

Before running a live query, check where your client sends tool results. Use local processing unless you have permission to share the data with your model provider.

### Try a query

- **Earnings.** For AAPL.US, compare the latest reported EPS with its estimate. Identify the release time and exchange sessions used to measure the price change.
- **ETF flows.** Compare IBIT and aggregate US spot Bitcoin ETF net flows over the last five common reported days. Flag gaps and keep reported zeros.
- **Indices.** Find ssiMAG7 in the SoSoValue index list. Show its three largest constituents, their combined weight and the last seven daily closes.
- **Crypto and news.** Resolve BTC, show daily bars for recent complete days and cite the publication times of relevant headlines. Separate events from claims of causation.

### Check live access

Once the key is available in your shell, run any of the following checks. Each makes one request, can consume quota and prints only the check status. A valid empty page can indicate limited coverage or plan restrictions.

```sh
python examples/check.py --live earnings
python examples/check.py --live etf
python examples/check.py --live indices
python examples/check.py --live crypto
python examples/check.py --live news
```

See the [tool reference](docs/tools.md) for date ranges, units and examples.

## Tests and troubleshooting

```sh
python -m pip install ".[test]"
python -m pytest -q
```

The tests use local fixtures. HTTP 401 usually calls for checking the key, 403 for checking data access and 429 for waiting before the next request. Requests go directly to `https://openapi.sosovalue.com/openapi` with no automatic redirects, environment proxy discovery or retries. A manual stdio launch waits for a client to send MCP messages.

## License and data use

The [proposed MIT license](LICENSE) is under review and covers code only. It grants no rights to redistribute API data.

The [API terms](https://sosovalue.com/developer/legal/terms) require prior written consent before sharing API data or derived data with third parties, including external AI services. Do not share your key or offer a proxy to other users. When displaying results, credit [Powered by SoSoValue](https://sosovalue.com/developer) near the data and follow the [attribution guidelines](https://sosovalue.com/developer/legal/attribution) for your plan.
