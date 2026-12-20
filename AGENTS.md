# Notes for AI coding agents

- Run `python tests/static_check.py` after any change. It needs no network or API key.
- Do not run live tests (`codemode_test.py` without `--help`) unless the user asks: they spend real API credit.
- Never print, log or commit `ANTHROPIC_API_KEY` or MCP auth headers.
- Keep the four modes comparable: the same prompt, tools and output limit in every mode.
- Do not edit published files in `results/`. Add a new dated CSV instead.
- When adding a task, fetch its reference answer from the server directly, add `check` regexes, and confirm `static_check.py` passes.
- The README's numbers come from `results/2026-12-20-runs.csv`. If you change one, change the other, and redraw charts with `python make_charts.py`.
