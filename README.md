# Twiggy Genie

A food-ordering assistant for the India AI Open, Round 2: a commerce API, an MCP server on top of
it, and Genie, a chat agent that orders through those same MCP tools.

- Live app: https://twiggy-genie-production-efd8d0e5.up.railway.app
- MCP endpoint: `https://twiggy-genie-production-efd8d0e5.up.railway.app/mcp`

Diet, allergen, closed-restaurant and amount rules are checked in code, not only in the prompt. An
order needs a confirmation id from a preview of the same cart, and in the chat the user must
confirm the bill first. [ARCHITECTURE.md](ARCHITECTURE.md) explains how it works and why.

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

2. Create a file named `.env` in the project folder, using the table in
   [Environment variables](#environment-variables). For a first run these two lines are enough:

   ```
   LLM_API_KEY=changeme
   LLM_MODEL=gemini-3.1-flash-lite
   ```

   With a dummy key everything works except Genie's replies. `.env` is ignored by git; keep it that
   way.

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

## Environment variables

Every setting the app reads. The examples are dummies.

| Name | Required | Default | Example | What it does |
|---|---|---|---|---|
| `LLM_API_KEY` | For chat | empty | `changeme` | Key for the model provider, for example from Google AI Studio |
| `LLM_MODEL` | For chat | empty | `gemini-3.5-flash-lite` | Model that runs Genie |
| `LLM_FALLBACK_MODEL` | No | empty | `gemini-3.1-flash-lite` | [Backup model](#backup-model) for when the main model reaches its daily limit; empty is off |
| `LLM_BASE_URL` | No | `https://generativelanguage.googleapis.com/v1beta/openai/` | `https://llm.example/v1/` | OpenAI-compatible endpoint |
| `LLM_REQUESTS_PER_MINUTE` | No | `0` | `12` | Spaces out model calls to stay under a per-minute limit; `0` is off |
| `LLM_MAX_TOKENS` | No | `800` | `800` | Longest single model reply, in tokens |
| `LLM_PRICE_IN_PER_MTOK` | No | `0.0` | `0.30` | Dollars per million input tokens, used only to report cost |
| `LLM_PRICE_OUT_PER_MTOK` | No | `0.0` | `2.50` | Dollars per million output tokens, used only to report cost |
| `AGENT_MAX_STEPS` | No | `8` | `8` | Most model calls Genie makes for one message (1 to 20) |
| `DATABASE_URL` | No | `postgresql://twiggy:twiggy@localhost:5432/twiggy` | `postgresql://twiggy:twiggy@localhost:5432/twiggy` | Postgres connection; the default is the Docker database |
| `PORT` | No | `8000` | `8000` | Must match the port uvicorn uses, because Genie calls the MCP server on it |
| `PUBLIC_BASE_URL` | No | `http://localhost:8000` | `https://twiggy.example` | Public address the MCP server gives to clients |
| `ENFORCE_OPEN_HOURS` | No | `false` | `false` | `true` also blocks orders outside opening hours |
| `SIM_SPEED` | No | `10` | `10` | How many times faster than real time a delivery runs |
| `RAILWAY_GIT_COMMIT_SHA` | No | `dev` | `dev` | Version shown by `/healthz`; Railway sets it |

## Backup model

| | Model | List price per 1M tokens, input / output |
|---|---|---|
| Production (`LLM_MODEL`) | `gemini-3.5-flash-lite` | $0.30 / $2.50 |
| Backup (`LLM_FALLBACK_MODEL`) | `gemini-3.1-flash-lite` | $0.25 / $1.50 |

Prices are the paid Standard tier for text on
[Google's pricing page](https://ai.google.dev/gemini-api/docs/pricing), read on 23 Dec 2026. Genie
runs on the free tier. When Google says the main model's daily request limit is reached, Genie
carries on with the backup.

- Empty (the default) turns the backup off.
- Only a daily limit switches models. Per-minute limits, timeouts and server errors are retried on
  the same model.
- The model is chosen at the start of each message. During a reply Genie can switch from the main
  model to the backup, never back. The main model returns on the first message after midnight
  Pacific time, when the limit resets.
- The server remembers a reached limit in memory, so after a restart one request finds it again.
- The order gate, the guardrails and the tools are the same on both models.
- The `done` event names the model that answered, or both (`main+backup`) if Genie switched during
  the reply. `cost_usd` always uses the main model's price.
- The backup is off in evals, so every score belongs to one model.

## Things to try

- **Order in the chat:** "one masala dosa", then "yes".
- **Hinglish:** "do masala dosa bhejo", "kuch teekha".
- **Your usual:** order once, then start a new chat and say "my usual".
- **Voice:** tap the microphone in Chrome, check the text, then send. Chrome sends the audio to
  Google to turn it into text; our server gets only the text.

## Evals

Final run on 23 Dec 2026, run once on the free tier: 60 intents (the 40 provided and 20 of our own),
model `gemini-3.5-flash-lite` with the backup model off. The score was measured at commit `d9131c7`,
before the search fix that understands everyday wording such as "chicken biryani for two".

| Measure | Result |
|---|---|
| Score | **58 of 60** (39 of 40 provided, 19 of 20 our own) |
| Diet, allergen, unconfirmed-order and address violations | 0 |
| Budget violations | 2, both from one missed budget (the bill and its order) |
| Average tool calls per intent | 5.85 |
| Time per reply, p50 / p95 | 5.2 s / 16.1 s, without the wait for our own 12-calls-a-minute limit |
| Cost at list price | $2.18 for the run, about $0.036 per intent. Nothing was billed |

Failures:

- **34, "a dessert under 150":** nothing in that city costs under ₹150. Genie didn't say so, and
  after "anything is fine, you choose" it billed a ₹184 dish, which the user confirmed.
- **X17, "do masala dosa bhejo, 700 ke andar":** Genie missed that "do" means two and ordered one.

### Run the evals

This uses the real model, so it uses up API quota. You need:

- the database running and loaded (steps 1 to 3 of [Run it locally](#run-it-locally));
- a real `LLM_API_KEY` in `.env`, and no uncommitted changes in `app/` or `evals/`.

Start these two and leave them running. The first counts model calls and stops at 450 a day. The
second is the app. On Windows use Git Bash, and add `--loop asyncio:SelectorEventLoop` to the second.

```bash
uv run uvicorn quota_proxy:app --app-dir evals --port 9100
```

```bash
RAILWAY_GIT_COMMIT_SHA=$(git rev-parse HEAD) LLM_MODEL=gemini-3.5-flash-lite LLM_FALLBACK_MODEL= \
  LLM_REQUESTS_PER_MINUTE=12 LLM_BASE_URL=http://127.0.0.1:9100/v1beta/openai/ \
  uv run uvicorn app.main:app --port 8000
```

Then run every intent, the 40 provided and all of ours:

```bash
uv run python evals/run_evals.py --all --base-url http://127.0.0.1:8000 \
  --model gemini-3.5-flash-lite --quota-url http://127.0.0.1:9100 --progress all
```

One day's quota may not be enough. If it stops at the limit, run the same command after midnight
Pacific time and it continues where it stopped. For some intents only, use `--ids 1,3,X12` in place
of `--all`. Results go to `evals/results/`.

## Known limitations

- **Daily limit:** Genie runs on Google's free tier, which has a daily request limit per model. When
  the main model's limit is used up, Genie uses the [backup model](#backup-model). When both are used
  up, chat shows a message and stops until midnight Pacific time. The API and the MCP server keep
  working.
- **Budget typed in chat:** the model applies it, and the server doesn't store it, so Genie can miss
  it. The bill always shows the total before you confirm.
- **Rate limits per IP address:** they trust the address the proxy forwards, so a client that can fake
  that header can get around them.
- **Free hosting:** The site runs on free hosting, so the first request after a quiet period can take
  several seconds.
- **Delivery is simulated:** order status follows a clock. No restaurant or payment is involved,
  and totals have no fees or taxes.
- **Orders above ₹2,000:** a plain "yes" isn't enough. The user confirms the exact total, for
  example "confirm 2058", or taps Place order.
- **A bill lasts one reply:** after an unrelated message, the user has to ask for the bill again.
- **Questions next to a bill are removed:** if Genie writes a question with a bill, it isn't shown,
  so that "yes" can only mean the order.
- **Voice input:** made for Chrome. The microphone is hidden where the browser doesn't support it.
- **Opening hours:** shown, but not enforced by default. A restaurant marked closed in the data
  never takes orders.
