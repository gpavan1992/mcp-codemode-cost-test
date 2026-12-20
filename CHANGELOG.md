# Changelog

## v0.2.1

- Corrected claims after a technical review: crossover between ~8k and ~40k (not a break-even at 8k); API Code Mode adds ~4–8k input tokens, not 26k; self-hosted lead is mostly the estimated sandbox fee; data sizes marked as estimates; self-hosted security notes now state that only the network is blocked, on macOS only.
- `answers.md`: headers show regraded checks; six D1 Haiku Code Mode answers noted as not saved.

## v0.2.0 (2026-12-20)

- **Self-hosted Code Mode** (`selfcode`): one `run_python` tool, model-written Python run in a local subprocess (network blocked on macOS only), MCP calls brokered over stdin/stdout. Tested with Claude only; no sandbox fee.
- **MCP sessions**: `initialize` handshake and `Mcp-Session-Id`, with fallback to stateless servers.
- **Cost per correct answer** in every session summary.
- **Second server**: DeepWiki (task D1, one ~120k-token document per call), with a `server` field per task.
- `reference_answers.py` recomputes every right answer from the live servers.
- Per-request pricing, including Haiku 5.5's higher tier for prompts over 100k tokens; streaming for long outputs; default output limit raised to 16,000 tokens.
- Stricter checks: the hottest day's date must sit next to its temperature; counts written as words are accepted.
- Published v0.2 results: 88 runs (Haiku, 5 per cell; Sonnet, 1–2 per cell), re-graded, with every answer. Four Sonnet runs marked `upstream_error` after the weather provider's HTTP 429 rate limit.

## v0.1.0 (2026-12-20)

- Four modes: plain, cached, Code Mode (programmatic tool calling), Code Mode + cached.
- Six tasks with reference answers fetched from the GlobalPulse MCP server, including a size sweep at ~8k, ~40k and ~80k tokens of tool data.
- Billed usage from every API response; cost computed from list prices.
- Automatic answer checks, stop-reason logging, per-run and session spend limits.
- `--mcp-url` and `--header` for testing any streamable-HTTP MCP server.
- Published results (27 runs, $2.18) and charts.
