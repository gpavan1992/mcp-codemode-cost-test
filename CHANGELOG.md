# Changelog

## v0.1.0 (2026-12-20)

- Four modes: plain, cached, Code Mode (programmatic tool calling), Code Mode + cached.
- Six tasks with reference answers fetched from the GlobalPulse MCP server, including a size sweep at ~8k, ~40k and ~80k tokens of tool data.
- Billed usage from every API response; cost computed from list prices.
- Automatic answer checks, stop-reason logging, per-run and session spend limits.
- `--mcp-url` and `--header` for testing any streamable-HTTP MCP server.
- Published results (27 runs, $2.18) and charts.
