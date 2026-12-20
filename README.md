<p align="center">
  <img src="assets/readme/hero.svg" alt="Does Code Mode save money? Measured in billed dollars against a prompt-caching baseline. As raw tool data grows from 8k to 80k tokens per task, plain tool calling rises from about 6 cents to 32 cents a run, while Code Mode with caching stays near 5 to 6 cents: 83 percent cheaper at 80k tokens. Break-even is near 8k tokens." width="100%">
</p>

<p align="center">
  <a href="https://github.com/gpavan1992/mcp-codemode-cost-test/actions/workflows/ci.yml"><img src="https://github.com/gpavan1992/mcp-codemode-cost-test/actions/workflows/ci.yml/badge.svg" alt="CI" height="20"></a>
  &nbsp;
  <a href="https://modelcontextprotocol.io"><img src="https://img.shields.io/badge/MCP-streamable_HTTP-2B6FD6?style=flat" alt="MCP streamable HTTP" height="20"></a>
  &nbsp;
  <img src="https://img.shields.io/badge/Python-3.9%2B-2B6FD6?style=flat" alt="Python 3.9+" height="20">
  &nbsp;
  <img src="https://img.shields.io/badge/full_study-%242.18-2B6FD6?style=flat" alt="Full study cost $2.18" height="20">
  &nbsp;
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2B6FD6?style=flat" alt="MIT license" height="20"></a>
</p>

<p align="center">
  A small, reproducible test of MCP Code Mode against plain tool calling and prompt caching.<br>
  Same prompts, same server, four modes, billed token counts from every API response,<br>
  and a known right answer for every task.
</p>

<p align="center">
  <a href="#the-short-answer"><b>Short answer</b></a>
  &nbsp;&nbsp;&nbsp;
  <a href="#quick-start"><b>Quick start</b></a>
  &nbsp;&nbsp;&nbsp;
  <a href="#how-the-test-works"><b>How it works</b></a>
  &nbsp;&nbsp;&nbsp;
  <a href="#results"><b>Results</b></a>
  &nbsp;&nbsp;&nbsp;
  <a href="#test-your-own-mcp-server"><b>Your own server</b></a>
  &nbsp;&nbsp;&nbsp;
  <a href="#limits"><b>Limits</b></a>
</p>

> [!NOTE]
> This is an independent open-source project. It is not affiliated with, endorsed by or maintained by the Agentic AI Foundation, the MCP project or Anthropic. Claude is named only because it was the model used for these runs.
>
> The numbers are **one server, one model, one to two runs per cell**. They show direction, not a benchmark. Run it on your own server before you decide anything.

## The short answer

Code Mode pays off when a task pulls far more raw tool data than the answer needs. Below that point, prompt caching alone is as cheap or cheaper.

| Raw tool data per task | Cheapest mode | Saving vs plain |
|---|---|---|
| ~1k tokens, 8 calls | Code Mode + caching | 28% |
| ~8k tokens, 1 call | **Caching alone** | 32% |
| ~40k tokens, 5 calls | Code Mode + caching | 68% |
| ~80k tokens, 10 calls | Code Mode + caching | **83%**, and the only modes that answered |

<p align="center">
  <img src="charts/cost-vs-data-size.png" alt="Line chart of cost per run against raw tool data per task. Plain and cached rise from about 6 cents at 8k tokens to 31 to 32 cents at 80k tokens. Code Mode stays near 6 to 7 cents and Code Mode with caching near 5 to 6 cents, 83 percent below plain at 80k tokens." width="100%">
</p>

Three things this adds to the [AAIF Code Mode post](https://aaif.io/blog/reduce-token-usage-with-mcp-code-mode), which measured 96% fewer tokens on one ~50k-token task:

- **Dollars, not only tokens.** Code Mode adds about 26k input tokens of fixed overhead per run, plus a sandbox fee. Token counts on a single large task hide that.
- **A prompt-caching baseline.** Caching is the cheap fix most teams try first. On small tasks it beat Code Mode outright.
- **A size sweep.** The same question at 1, 5 and 10 years of data shows where the lines cross: around **8k tokens of tool data per task**.

## The failure you still pay for

On the 10-year task, plain and cached runs each spent $0.31–0.32 and returned **an empty answer**. Both Code Mode runs returned the correct 41 days. One run per mode is a warning sign, not a failure rate, but it means **cost per correct answer** is the number to track, not cost per run.

## Quick start

### What you need

| | |
|---|---|
| **Python 3.9+** | Plus `anthropic` and `requests` (see `requirements.txt`). |
| **An Anthropic API key** | With a few dollars of prepaid credit. Turn auto-reload off and you cannot overspend. |
| **Internet access** | To the API and to the MCP server under test. |

### 1. Install

```bash
git clone https://github.com/gpavan1992/mcp-codemode-cost-test
cd mcp-codemode-cost-test
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
```

### 2. Smoke test (~2 min, ~$0.02)

```bash
python codemode_test.py --model haiku --tasks T2 --repeats 1
```

Each run prints one line: cost, tokens, tool calls, stop reason, and an automatic check against the known answer (`pass`, `fail`, `empty` or `manual`). For example:

```
T2   code       #1  $0.0078  in= 29565 out= 1319 cache_r=    0 calls= 8 err=0 stop=end_turn   check=pass   total=$0.008
```

### 3. Reproduce the published study (~$2)

```bash
python codemode_test.py --model sonnet --tasks T2,T4 --repeats 2
python codemode_test.py --model sonnet --tasks L5,L10 --repeats 1 --max-run 0.8
```

Results go to `runs/results.csv`, and every final answer to `runs/answers.md`.

<details>
<summary>All options</summary>

| Flag | Default | Meaning |
|---|---|---|
| `--model` | `haiku` | `haiku`, `sonnet` or `opus` |
| `--tasks` | `T2,T4` | Comma-separated task ids from the tasks file |
| `--tasks-file` | `tasks.json` | Prompts, reference answers and checks |
| `--modes` | all four | Any of `plain,cached,code,codecached` |
| `--repeats` | `2` | Runs per task per mode |
| `--max-tokens` | `4096` | Output token limit per API call |
| `--budget` | `2.00` | Stop when the session total reaches this (USD) |
| `--max-run` | `0.80` | Stop if a single run costs more (USD) |
| `--mcp-url` | GlobalPulse | Streamable HTTP MCP endpoint |
| `--header` | none | Extra request header for the MCP server; repeatable |
| `--out-dir` | `runs` | Where results and answers are written |

Debug on Haiku first. It is about 20x cheaper than Sonnet, and the token pattern is the same.

</details>

## How the test works

<p align="center">
  <img src="assets/readme/how.svg" alt="Two lanes. Plain tool calling: the model calls the MCP server ten times and about 80k tokens of raw results come back into its context, costing 32 cents a run and returning an empty answer twice. Code Mode: the model writes one script, a sandbox runs it and makes the same ten MCP calls, and only a roughly 1k-token answer returns to the model, costing 5.6 cents a run with caching and answering correctly with 41 days." width="100%">
</p>

| Mode | What happens to tool results |
|---|---|
| `plain` | Every result goes into the model's context |
| `cached` | Same as plain, with prompt caching on the tool definitions |
| `code` | Code Mode: the model writes Python, a sandbox runs it and calls the MCP tools, and only the output returns to the model |
| `codecached` | Code Mode with the same prompt caching |

1. **The script loads the tools** from the MCP server with `tools/list` and passes them to the model.
2. **The same prompt runs in each mode.** In Code Mode the tools are marked callable only from code (`allowed_callers`), using the Claude API's [programmatic tool calling](https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling).
3. **Every tool call is executed against the real MCP server** with `tools/call`, in every mode.
4. **Billed usage is read from each API response**: input, output, cache-read and cache-write tokens. Cost is computed from list prices in the script.
5. **The final answer is checked** against a reference fetched directly from the server before any model run.

<details>
<summary><b>Design decisions</b></summary>

- **Billed tokens, not estimates.** Every number comes from the API's own `usage` block.
- **Known answers first.** Each task's right answer was fetched from the server before any model saw it, so cost can be read next to correctness.
- **Caching is a mode, not an afterthought.** Code Mode has to beat the cheap fix, not just plain calls.
- **One variable at a time.** The size sweep (T4, L5, L10) asks the same question over 1, 5 and 10 years, so only the data volume changes.
- **Real server, real failures.** GlobalPulse is a public MCP server over free data, with real truncation limits. Those showed up, and they are documented rather than hidden.

</details>

## Results

<p align="center">
  <img src="charts/small-tasks.png" alt="Bar charts for two small tasks. 8-call fan-out with about 1k tokens of data: plain 7.5 cents, cached 6.4, Code Mode 6.5, Code Mode with caching 5.4 cents, 28 percent below plain. 1 call with about 8k tokens: plain 6.5 cents, cached 4.4 cents, 32 percent below plain and the cheapest, Code Mode 6.3, Code Mode with caching 5.2." width="100%">
</p>

Average cost per run, USD, Claude Sonnet 5.5, December 2026:

| Task | MCP calls | Tool data | Plain | Cached | Code | Code + cached |
|---|---|---|---|---|---|---|
| **T2** rank 8 countries by GDP growth | 8 | ~1k | 0.0748 | 0.0639 | 0.0648 | **0.0536** |
| **T4** hot days in Hyderabad, 1 year | 1 | ~8k | 0.0649 | **0.0440** | 0.0635 | 0.0516 |
| **L5** same, 5 years | 5 | ~40k | 0.1688 | 0.1629 | 0.0646 | **0.0546** |
| **L10** same, 10 years | 10 | ~80k | 0.3240 ❌ | 0.3062 ❌ | 0.0673 ✅ | **0.0564** ✅ |

❌ empty answer · ✅ correct (41 days). T2 and T4: 2 runs per mode. L5 and L10: 1 run per mode. Every run: 0 tool errors. Raw data: [`results/2026-12-20-runs.csv`](results/2026-12-20-runs.csv).

<details>
<summary><b>What drives the numbers</b></summary>

1. **Code Mode has a fixed cost.** About 26k input tokens per run regardless of task (sandbox instructions and the generated code), plus a container fee.
2. **Code Mode saves on output.** 600–1,000 output tokens per run against 1,500–6,000 for plain, because the model no longer narrates each intermediate result. Output costs 5x more per token than input.
3. **Caching removes most of Code Mode's fixed cost.** Code + cached dropped to about 8k fresh input tokens per run.
4. **Plain cost scales with the data.** Every result passes through the context, and caching the tool definitions barely helps once results dominate.

</details>

## A rule of thumb

**For agent builders**

1. **Turn on prompt caching first.** It is a configuration change, and it saved 15–32% on small tasks.
2. **Use Code Mode with caching, not instead of it.** Without caching, Code Mode's overhead cancels its savings on small tasks.
3. **Route by task shape.** Filtering, counting, ranking and joining across many records go to Code Mode; single lookups stay as direct calls.
4. **Track cost per correct answer.** A cheap run that returns nothing is the most expensive run you have.

**For MCP server builders**

1. **Return structured JSON on request.** Code can filter JSON; it cannot reliably filter a markdown table.
2. **Make truncation loud.** If a result is cut, say so at the top, with the filter or page that gets the rest.
3. **Offer narrow queries.** Date ranges, fields and limits let both modes ask for less in the first place.

## Test your own MCP server

```bash
python codemode_test.py \
  --mcp-url https://your-server.example.com/mcp \
  --header "Authorization: Bearer $YOUR_TOKEN" \
  --tasks-file my_tasks.json --tasks A,B,C \
  --model sonnet --repeats 2 --budget 5
```

Write `my_tasks.json` in the same shape as [`tasks.json`](tasks.json):

```json
{
  "A": {
    "prompt": "The question, exactly as your users ask it.",
    "reference": "The right answer, fetched from your server before any model run.",
    "check": ["regex the answer must match", "another regex"]
  }
}
```

Pick tasks your agents actually run, include at least one that pulls a lot of data, and record the right answers before you start.

<details>
<summary>Compatibility notes</summary>

- The script speaks MCP over **streamable HTTP** with plain JSON-RPC (`tools/list`, `tools/call`) and handles both JSON and SSE responses.
- Servers that require an `initialize` handshake or a session id need a small change to `MCP.rpc`.
- Code Mode here is the Claude API's programmatic tool calling. Other runtimes (goose, OpenCode, Mastra, Cloudflare's Code Mode SDK and others) implement the same pattern differently; their overhead and fees will differ.

</details>

## Is this for you?

**Good fit if you** run agents against MCP servers, pay for the tokens, and want a cheap, honest way to decide between plain calls, caching and Code Mode for your own workloads.

**Not a fit if you** want a leaderboard across models, need statistically significant results without running more repeats, or use a runtime whose Code Mode is not reachable through the Claude API.

## Limits

- **Small sample.** One server, one model, one to two runs per cell.
- **List prices.** Costs are computed from token counts and the prices in `codemode_test.py`. Check them against current pricing. The code-execution fee ($0.05 per session-hour, 5-minute minimum) is an estimate.
- **Cold caches.** Cached modes paid a fresh cache write on most runs. Under steady traffic those writes are shared, so cached costs in production would be lower.
- **Output limit.** The L10 empty answers most likely came from the 4,096-token output limit. The published runs did not log the stop reason; the script now does.
- **Server truncation.** GlobalPulse cuts results at 50,000 characters, and its markdown format shows only the first 30 days of weather. The large-data tasks ask for one year per call in JSON to stay under that cap. Code Mode does not fix truncation: the sandbox receives the same cut payload.

## Roadmap

- ✅ **v0.1** Four modes, six tasks with reference answers, size sweep to ~80k tokens, published results and charts
- [ ] Repeat the size sweep with 5 runs per cell and a higher output limit
- [ ] Cost per correct answer in the summary table
- [ ] A second MCP server with large document results
- [ ] Session-based MCP servers (`initialize` handshake)
- [ ] Other Code Mode runtimes alongside programmatic tool calling

*Roadmap items are intentions, not commitments.*

## File structure

<details>
<summary>Show the repository layout</summary>

```
mcp-codemode-cost-test/
├── codemode_test.py          # the test: 4 modes, billed usage, auto-checks
├── tasks.json                # prompts, reference answers, check regexes
├── requirements.txt
├── results/
│   └── 2026-12-20-runs.csv   # every published run
├── charts/                   # README charts, drawn from the results CSV
├── make_charts.py            # redraws the charts (needs matplotlib)
├── assets/readme/            # hero and diagram SVGs
├── tests/
│   └── static_check.py       # offline checks, run in CI
├── .github/                  # CI workflow, issue template for break-even reports
├── AGENTS.md                 # rules for AI coding agents working here
├── CONTRIBUTING.md
├── CHANGELOG.md
└── LICENSE
```

</details>

## Contributing

The most valuable contribution is **your break-even point**: run the test against another MCP server and open an issue with the *Break-even report* template. A few more data points from different servers would turn the rule of thumb into something firmer. See [CONTRIBUTING.md](CONTRIBUTING.md) for code changes. AI coding agents should read [AGENTS.md](AGENTS.md) first.

Before a pull request, run:

```bash
python tests/static_check.py
```

## Built by

**Pavan Galiveeti**, Lead PM building AI products. Built in public with [Claude](https://claude.com) as pair programmer, on the [GlobalPulse MCP server](https://github.com/gpavan1992/Globalpulse-MCP). Feedback welcome on [LinkedIn](https://linkedin.com/in/pavangaliveeti) or in [issues](https://github.com/gpavan1992/mcp-codemode-cost-test/issues).

## License

[MIT](LICENSE). Free to use, modify and redistribute, including commercially. Keep the copyright notice.

<p align="center">
  <sub>Numbers from December 2026 list prices and a small sample. Re-run before you rely on them.</sub>
</p>
