# Twiggy Genie

A food-ordering assistant: a FastAPI commerce API, an MCP server and the Genie chat agent.

## Backup model

Genie runs on `LLM_MODEL`. When Google says that model's daily request limit is reached, Genie can
carry on with a second model, set in `LLM_FALLBACK_MODEL`.

- Empty (the default) turns the backup off.
- Only a daily limit switches models. Per-minute limits, timeouts and server errors are retried on
  the same model, as before.
- The model is chosen at the start of each message. During a reply Genie can switch from the main
  model to the backup, never back. The main model returns on the first message after midnight
  Pacific time, when the limit resets.
- The server remembers a reached limit in memory, so after a restart one request finds it again.
- The order gate, the guardrails and the tools are the same on both models.
- The `done` event names the model that answered, or both (`main+backup`) if Genie switched during
  the reply. `cost_usd` always uses the main model's price.
- The backup is off in evals, so every score belongs to one model.
