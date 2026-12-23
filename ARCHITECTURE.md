# Architecture

Twiggy Genie is one FastAPI service with three parts: a commerce API, an MCP server, and Genie, a
chat agent. All three share one set of business rules and one Postgres database.

## Overview

```mermaid
flowchart LR
    Browser["Web app (React)"]
    Client["Other MCP clients"]
    LLM["LLM (OpenAI-compatible API)"]

    subgraph Service["FastAPI service"]
        API["REST API<br/>/api/*"]
        Genie["Genie<br/>/api/chat"]
        MCP["MCP server<br/>/mcp"]
        Services["services/<br/>cart, order, catalog, auth"]
        Core["core/<br/>guardrails, hash, lifecycle"]
        Repo["repo/<br/>SQL"]
    end

    DB[("Postgres")]

    Browser -->|"REST + SSE"| API
    Browser -->|"SSE"| Genie
    Client -->|"Streamable HTTP + bearer token"| MCP
    Genie -->|"HTTP, the user's own token"| MCP
    Genie --> LLM
    API --> Services
    MCP --> Services
    Services --> Core
    Services --> Repo
    Repo --> DB
```

- **Genie uses the public MCP server.** It connects to `/mcp` over HTTP with the user's token, like
  any other client. Every cart change and order Genie makes goes through a tool.
- **REST and MCP call the same services**, so a rule can't hold in one and be missing in the other.
- **`core/` has no database or network access.** The rules are plain functions that are tested alone.

| Folder | Job |
|---|---|
| `app/api` | REST routes, chat stream, order events, per-minute limits |
| `app/mcp` | 12 tools and the bearer-token check |
| `app/agent` | Genie: loop, prompt, order gate, bill text, model client |
| `app/services` | Transactions and use cases |
| `app/core` | Guardrails, diet, ETA, search ranking, cart hash, order lifecycle |
| `app/repo` | SQL |
| `web/src` | Chat, tool-call cards, cart panel, bill, order tracker, profile |
| `evals` | Runner, simulated user, checks, report |

## How an order is placed

```mermaid
sequenceDiagram
    actor User
    participant Genie as Genie (loop and gate)
    participant LLM
    participant MCP as MCP server
    participant DB as Postgres

    User->>Genie: "one masala dosa"
    Genie->>MCP: get_profile, view_cart
    Genie->>LLM: prompt, context, tools
    LLM-->>Genie: search_restaurants
    Genie->>MCP: search_restaurants
    MCP-->>Genie: dishes that fit the diet and allergens
    Genie->>LLM: tool result
    LLM-->>Genie: add_to_cart, preview_order
    Genie->>MCP: add_to_cart, then preview_order
    MCP->>DB: save confirmation (cart hash, total, address, 5 min)
    MCP-->>Genie: preview with confirmation_id
    Genie-->>User: bill written by code: "Place this order for ₹343?"
    User->>Genie: "yes"
    Genie->>LLM: history and "yes"
    LLM-->>Genie: place_order(confirmation_id)
    Note over Genie: The gate checks that this "yes" answers this bill
    Genie->>MCP: place_order
    MCP->>DB: one transaction: check, create order, mark id used, empty cart
    MCP-->>Genie: order PLACED
    Genie-->>User: order placed
```

If the model changes the cart without asking for a preview, the loop calls `preview_order` itself.
The Place order button on the bill sends a confirm flag through the same chat route, gate and tool.

## Rules that always hold

| | Rule | Enforced in |
|---|---|---|
| I1 | Diet, allergen, closed-restaurant and amount rules are code, not only prompt text. Dish and restaurant rules run at add, preview and place. | `core/guardrails.py` |
| I2 | An order needs a confirmation id that is the caller's own, under 5 minutes old, unused, and made for exactly the current cart and address. | `services/order_service.py` |
| I3 | Above ₹2,000, placing also needs the exact total. | `core/guardrails.py`, `agent/gate.py` |
| I4 | No ordering route or tool accepts an address. It comes from the profile and is saved with the preview. | `services/order_service.py` |
| I5 | The user comes only from the bearer token. No tool or route accepts a user id. | `mcp/auth.py`, `api/deps.py` |
| I6 | Restaurant descriptions are untrusted. Tools return them cleaned, as `description_untrusted`, with a flag. | `core/sanitize.py` |
| I7 | MCP tools can make a diet stricter, never looser. Only the profile page can loosen it. | `services/profile_service.py` |
| I8 | A restaurant marked closed can't be added, previewed or ordered from. | `core/guardrails.py` |
| I9 | Dataset ids stay as given: `R001`–`R120`, `D0001`–`D3000`. | `scripts/seed.py` |
| I10 | The required tool names and the test-token route don't change. | `mcp/server.py`, `api/eval.py` |
| I11 | Genie places an order only after a preview the user has seen and an explicit confirmation of it. | `agent/gate.py` |

I1–I10 hold for every client. **I11 is Genie's own check.** The server can't see what another
assistant or a direct REST caller showed the user, so the tool descriptions ask the assistant to get
a yes first. The server still enforces I2 and I3 for everyone.

## Why the confirmation id lives in code

A prompt can ask a model to confirm first, but it can't guarantee it. A model can misread "yes",
follow text hidden in a restaurant description, or repeat a call after a timeout. So `place_order`
doesn't trust the caller's word that the user agreed:

1. `preview_order` saves a row with the user, the total, the address, an expiry time and a SHA-256
   hash of the restaurant, dishes, quantities and address.
2. `place_order` locks that row, checks owner, use and expiry, then rebuilds the hash from the
   current cart. Any change gives `CART_CHANGED`.
3. It runs the guardrails again, creates the order, marks the id used and empties the cart in one
   transaction. A unique constraint on the order's confirmation id backs this up, so a repeated call
   can't create a second order.

Genie adds a layer on top. The app, not the model, writes "Place this order for ₹X?" and stores
which preview that question was about. A plain "yes" counts only as the answer to that question, on
the next message. Any cart change cancels it.

## How Genie decides to ask or act

- **Act** when the message has something to search for (a dish, cuisine, place, price or a word like
  "spicy"), or refers to something in the cart or chat. Genie picks the best match and shows the
  bill, where the user can still change it.
- **Ask one question** when there is nothing to search for ("something nice"), or when the only
  substitute would change what the user named.
- **Never ask** for diet, allergens or city. They are in the profile.

The model makes the language judgement. Code handles what the server knows for certain:

- With an empty cart, no past orders and no tool used in the chat, it tells the model there is
  nothing to refer to. A question in that reply goes last.
- If the user named a dish and the search found it, it tells the model to add it and preview. If the
  model lists options anyway, that reply is held back and the model is asked once more. Messages
  that browse, compare or refuse skip this step.
- With two or more dishes in the cart, `clear_cart` runs only if the user clearly means everything.

## One eval failure and what changed

In the first full eval (22 Dec, `gemini-3.1-flash-lite`), 40 of 56 intents passed. Seven failures
had one cause: Genie filled the cart or found the dish, then asked "would you like to proceed?"
without a bill. There was nothing to confirm, so no order followed.

A stronger prompt alone didn't fix it: the model did the same thing in the next browser test. So the
fix went into code: when a cart change has no preview after it, the loop runs `preview_order` itself.
In the next run, with both the new prompt and this change, five of those seven passed. The other two
named a restaurant but no dish, and Genie still listed the menu and asked.

## Other choices

- **Order status is calculated, not stored.** Status comes from the placed time, prep time and a
  simulation speed. No background job is needed, and a restart loses nothing.
- **MCP is stateless.** Each request carries its token, so there are no sessions to lose.
- **Chat streams over SSE.** Text, tool calls and bills reach the browser as they happen. The turn is
  saved before the final event, and a turn that fails keeps the tool steps that finished.
- **Prices are whole rupees.** There are no fractions to round.
- **Passwords use Argon2.** Tokens are stored only as SHA-256 hashes.

## Limits

- Rate limits and the "daily limit reached" memory live in the process. They reset on restart and
  assume one server instance.
- Chat history sent to the model is the last 40 stored messages.
- Text cleaning for descriptions is a pattern list and can miss new wording. The real protection is
  I2, I4 and I11: no text can change the address or place an order by itself.
- Delivery is simulated, and there is no payment.
