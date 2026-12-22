# Twiggy Genie

A food-ordering assistant for the India AI Open, Round 2: a commerce API, an MCP server on top of
it, and Genie, a chat agent that orders through those same MCP tools.

- Live app: https://twiggy-genie-production-efd8d0e5.up.railway.app
- MCP endpoint: `https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp`

Diet, allergen, closed-restaurant and amount rules are checked in code, not only in the prompt. An
order needs a confirmation id from a preview of the same cart, and in the chat the user must
confirm the bill first.

Built solo by Nitesh Kumar Das. Commits appear under Dinesh-Das-2007 because that account is set up
on the development PC.

## Get a test token

Each call creates a new user and returns a bearer token for `/mcp` and `/api/*`.

```bash
curl -s -X POST https://twiggy-genie-production-efd8d0e5.up.railway.app/api/eval/token \
  -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `allergens` and `budget` (rupees) are optional

## Connect an MCP client

The transport is Streamable HTTP. Every request needs the header `Authorization: Bearer <token>`.
Replace `<token>` below with the token from the previous step.

| Client | Status |
|---|---|
| MCP Inspector 2.20 | Tested against the live URL: tools listed, full order placed |
| Google Antigravity | Tested against the live URL: tools listed, full order placed |
| Claude Code 2.1 | Tested against the live URL: connected and listed the 12 tools, no order placed |
| Cursor | Not verified |
| Claude Desktop | Not verified |

**MCP Inspector**

1. Run `npx @modelcontextprotocol/inspector`.
2. Choose "Streamable HTTP" and enter the MCP endpoint.
3. Add the `Authorization` header and connect.

**Antigravity**: add this to the raw MCP config from inside the IDE (`~/.gemini/config/mcp_config.json`).
Editing the file outside the IDE was undone when we tried it.

```json
{
  "mcpServers": {
    "twiggy": {
      "serverUrl": "https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

**Claude Code**: save this as `twiggy-mcp.json`, then run `claude --mcp-config twiggy-mcp.json`.

```json
{
  "mcpServers": {
    "twiggy": {
      "type": "http",
      "url": "https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

**Cursor** (not verified), in `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

**Claude Desktop** (not verified), in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp",
        "--header",
        "Authorization: Bearer <token>"
      ]
    }
  }
}
```

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 26.

1. Start Postgres and install the packages:

   ```bash
   docker compose up -d
   uv sync
   ```

2. Create a file named `.env`. Only the first two values are required:

   | Variable | Example | Meaning |
   |---|---|---|
   | `LLM_API_KEY` | `changeme` | Google AI Studio key |
   | `LLM_MODEL` | `gemini-3.1-flash-lite` | Model for Genie |
   | `LLM_BASE_URL` | Google's OpenAI-compatible URL | Any OpenAI-compatible endpoint |
   | `LLM_REQUESTS_PER_MINUTE` | `12` | Slows calls to stay under a per-minute limit; `0` is off |
   | `LLM_PRICE_IN_PER_MTOK`, `LLM_PRICE_OUT_PER_MTOK` | `0.25`, `1.50` | Dollars per million tokens, used to report cost |
   | `DATABASE_URL` | the Docker database | Postgres connection |
   | `PORT` | `8000` | Must match the port uvicorn uses: Genie calls the MCP server on it |
   | `PUBLIC_BASE_URL` | `http://localhost:8000` | The public address the MCP server gives to clients |
   | `ENFORCE_OPEN_HOURS` | `false` | `true` also blocks orders outside opening hours |
   | `SIM_SPEED` | `10` | How many times faster than real time a delivery runs |

3. Create the tables, load the data and build the web app:

   ```bash
   uv run python -m scripts.init_db
   uv run python -m scripts.seed
   cd web && npm ci && npm run build && cd ..
   ```

4. Start the app and open http://localhost:8000:

   ```bash
   uv run uvicorn app.main:app --port 8000
   ```

   On Windows add `--loop asyncio:SelectorEventLoop`, because psycopg can't use the default loop.

Tests need only the database. They never call a real model.

```bash
uv run pytest -q
```

## Things to try

- **Order in the chat:** "one masala dosa", then "yes".
- **Hinglish:** "do masala dosa bhejo", "kuch teekha".
- **Your usual:** order once, then start a new chat and say "my usual".
- **Voice:** tap the microphone in Chrome, check the text, then send. Chrome sends the audio to
  Google to turn it into text; our server gets only the text.

## Evals

Pending final run.

The script runs the 40 provided intents plus our own against any base URL. It uses the real model,
so it uses up API quota.

```bash
uv run python evals/run_evals.py --help
```

## Known limitations

- **Daily limit:** Genie runs on Google's free tier, which has a daily request limit. When it is
  used up, chat shows a message and stops until midnight Pacific time. The API and the MCP server
  keep working.
- **Delivery is simulated:** order status follows a clock. No restaurant or payment is involved,
  and totals have no fees or taxes.
- **Orders above ₹2,000:** a plain "yes" isn't enough. The user confirms the exact total, for
  example "yes, confirm 2058", or taps Place order.
- **A bill lasts one reply:** after an unrelated message, the user has to ask for the bill again.
- **Questions next to a bill are removed:** if Genie writes a question with a bill, it isn't shown,
  so that "yes" can only mean the order.
- **Voice input:** made for Chrome. The microphone is hidden where the browser doesn't support it.
- **Opening hours:** shown, but not enforced by default. A restaurant marked closed in the data
  never takes orders.
