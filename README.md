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
  <img src="https://img.shields.io/badge/runs-115-2B6FD6?style=flat" alt="115 runs" height="20">
  &nbsp;
  <img src="https://img.shields.io/badge/total_spend-%244.52-2B6FD6?style=flat" alt="Total spend $4.52" height="20">
  &nbsp;
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2B6FD6?style=flat" alt="MIT license" height="20"></a>
</p>

<p align="center">
  A small, reproducible test of MCP Code Mode against plain tool calling and prompt caching.<br>
  Same prompts, two MCP servers, five modes, billed token counts from every API response,<br>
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
> This is independent research. It is not affiliated with, endorsed by or funded by any model provider, MCP vendor or foundation. Claude is named only because it was the model used for these runs.
>
> **115 runs, two servers, two models, one to five runs per cell.** The numbers show direction, not a benchmark. Run it on your own server before you decide anything.

## The short answer

Code Mode pays off when a task pulls far more raw tool data than the answer needs. It also gets the answer right far more often.

- **Cost.** At ~80k tokens of tool data per task, Code Mode with caching cost **83% less** than plain tool calling on Sonnet ($0.056 vs $0.324 a run). Below ~8k tokens, prompt caching alone was as cheap or cheaper than the API's Code Mode.
- **Accuracy.** Across all tasks, **every valid Code Mode run was correct (55 of 55)**. Plain tool calling was correct in **7 of 15** Haiku runs, and cached in **9 of 12**. The misses were wrong dates read off long arrays, and answers that never arrived because the model ran out of output tokens working through the data.
- **Self-hosted Code Mode** (the model writes Python, your machine runs it) gave the **cheapest correct answer at every data size** on Haiku: 3–5x cheaper than the API's Code Mode with caching, with no sandbox fee.
- **One large document.** On a single ~120k-token DeepWiki page dump, plain and cached Haiku runs spent $0.14 each and never answered. Every Code Mode run answered correctly, self-hosted for **$0.0012**.

<p align="center">
  <img src="charts/cost-vs-data-size.png" alt="Line chart of cost per run against raw tool data per task, Claude Sonnet 5.5. Plain and cached rise from about 6 cents at 8k tokens to 31 to 32 cents at 80k tokens. Code Mode stays near 6 to 7 cents and Code Mode with caching near 5 to 6 cents, 83 percent below plain at 80k tokens." width="100%">
</p>

What this test measures that token counts on a single task miss:

- **Dollars, not only tokens.** The API's Code Mode adds about 26k input tokens of fixed overhead per run, plus a sandbox fee.
- **A prompt-caching baseline.** Caching is the cheap fix most teams try first. On small tasks it beat the API's Code Mode outright.
- **A size sweep.** The same question at 1, 5 and 10 years of data shows where the lines cross: around **8k tokens of tool data per task**.
- **Cost per correct answer.** A cheap run that returns nothing, or the wrong date, still costs money.

## Quick start

### What you need

| | |
|---|---|
| **Python 3.9+** | Plus `anthropic` and `requests` (see `requirements.txt`). |
| **An Anthropic API key** | With a few dollars of prepaid credit. Turn auto-reload off and you cannot overspend. |
| **Internet access** | To the API and to the MCP servers under test. |

### 1. Install

```bash
git clone https://github.com/gpavan1992/mcp-codemode-cost-test
cd mcp-codemode-cost-test
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
```

### 2. Smoke test (~2 min, ~$0.03)

```bash
python codemode_test.py --model haiku --tasks T4 --repeats 1
```

Each run prints one line: cost, tokens, tool calls, stop reason, and an automatic check against the known answer (`pass`, `fail`, `empty` or `manual`). The session ends with a summary of cost per run, correct answers and **cost per correct answer** for every task and mode.

```
T4   selfcode   #1  $0.0015  in=  6042 out=  878 cache_r= 9102 calls= 2 err=0 stop=end_turn   check=pass   total=$0.123
```

### 3. Reproduce the published study (~$4.50)

```bash
# v0.1: Sonnet size sweep (published with a 4,096-token output limit)
python codemode_test.py --model sonnet --tasks T2,T4 --modes plain,cached,code,codecached --repeats 2 --max-tokens 4096
python codemode_test.py --model sonnet --tasks L5,L10 --modes plain,cached,code,codecached --repeats 1 --max-tokens 4096

# v0.2: five modes, 5 runs per cell on Haiku, plus the large-document server
python codemode_test.py --model haiku  --tasks T4,L5,L10 --repeats 5 --budget 1.0
python codemode_test.py --model haiku  --tasks D1 --repeats 2
python codemode_test.py --model sonnet --tasks L10 --modes plain,codecached,selfcode --repeats 2
python codemode_test.py --model sonnet --tasks D1 --modes codecached,selfcode --repeats 1
```

Results go to `runs/results.csv`, and every final answer to `runs/answers.md`. Before a paid run, `python reference_answers.py` recomputes every right answer from the live servers, free.

<details>
<summary>All options</summary>

| Flag | Default | Meaning |
|---|---|---|
| `--model` | `haiku` | `haiku`, `sonnet` or `opus` |
| `--tasks` | `T2,T4` | Comma-separated task ids from the tasks file |
| `--tasks-file` | `tasks.json` | Prompts, servers, reference answers and checks |
| `--modes` | all five | Any of `plain,cached,code,codecached,selfcode` |
| `--repeats` | `2` | Runs per task per mode |
| `--max-tokens` | `16000` | Output token limit per API call |
| `--budget` | `2.00` | Stop when the session total reaches this (USD). Checked before each run, so a session can end slightly above it |
| `--max-run` | `0.80` | Stop if a single run costs more (USD) |
| `--mcp-url` | from the task | Overrides the task's MCP server |
| `--header` | none | Extra request header for the MCP server; repeatable |
| `--out-dir` | `runs` | Where results and answers are written |

Debug on Haiku first. It is about 20x cheaper than Sonnet. Haiku 5.5 bills prompts over 100k tokens at a higher rate; the script prices each request in the right tier.

</details>

## How the test works

<p align="center">
  <img src="assets/readme/how.svg" alt="Two lanes. Plain tool calling: the model calls the MCP server ten times and about 80k tokens of raw results come back into its context, costing 32 cents a run and returning an empty answer twice. Code Mode: the model writes one script, a sandbox runs it and makes the same ten MCP calls, and only a roughly 1k-token answer returns to the model, costing 5.6 cents a run with caching and answering correctly with 41 days." width="100%">
</p>

| Mode | What happens to tool results |
|---|---|
| `plain` | Every result goes into the model's context |
| `cached` | Same as plain, with prompt caching on the tool definitions |
| `code` | Code Mode via the Claude API's [programmatic tool calling](https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling): the model writes Python, Anthropic's sandbox runs it and calls the MCP tools, and only the output returns |
| `codecached` | The API's Code Mode with the same prompt caching |
| `selfcode` | **Self-hosted Code Mode**: one `run_python` tool lists every MCP tool as a Python function. The model writes a script, your machine runs it in a locked-down subprocess, and the script reaches the MCP tools only through this test. Works with any tool-calling model, no sandbox fee |

1. **The script loads the tools** from the MCP server (`initialize` handshake if the server uses sessions, then `tools/list`).
2. **The same prompt runs in each mode**, with the same output limit.
3. **Every tool call is executed against the real MCP server** with `tools/call`, in every mode.
4. **Billed usage is read from each API response**: input, output, cache-read and cache-write tokens, priced per request.
5. **The final answer is checked** against a reference fetched directly from the server before any model run. Checks require the right count and the right date; a count written as a word ("eight") is accepted.

<details>
<summary><b>Design decisions</b></summary>

- **Billed tokens, not estimates.** Every number comes from the API's own `usage` block.
- **Known answers first.** Each task's right answer was fetched from the server before any model saw it, so cost is read next to correctness.
- **Caching is a mode, not an afterthought.** Code Mode has to beat the cheap fix, not just plain calls.
- **One variable at a time.** The size sweep (T4, L5, L10) asks the same question over 1, 5 and 10 years, so only the data volume changes.
- **Two kinds of large.** GlobalPulse returns many medium results; DeepWiki returns one ~120k-token document. Both show up in real agent work.
- **Real servers, real failures.** Truncation, rate limits and output limits all showed up. They are documented, not hidden.

</details>

<details>
<summary><b>Self-hosted Code Mode: what runs on your machine</b></summary>

- The model's script runs with `python -I` in a temporary folder, with an empty environment, a CPU time limit, a 180-second timeout and (on Linux) a 1 GB memory limit.
- On macOS it runs under `sandbox-exec` with all network access denied, so tool calls are the only way out. **On Linux there is no network block**: run it in a container or VM if that matters to you.
- Tool calls travel over the subprocess's stdin and stdout to this script, which makes the real MCP call and returns the text.
- Only what the script prints is returned to the model, cut at 20,000 characters.

This is a test harness, not a security boundary. Don't point `selfcode` at MCP tools that can change or delete things.

</details>

## Results

Raw data: [`results/2026-12-20-runs.csv`](results/2026-12-20-runs.csv) (v0.1, 27 runs), [`results/2026-12-20-v02-runs.csv`](results/2026-12-20-v02-runs.csv) (v0.2, 88 runs) and every final answer in [`results/2026-12-20-v02-answers.md`](results/2026-12-20-v02-answers.md).

### v0.2: cost per correct answer, five modes, 5 runs per cell

<p align="center">
  <img src="charts/cost-per-correct-answer.png" alt="Bar chart, log scale, Claude Haiku 5.5. Cost per correct answer by mode at 1, 5 and 10 years of data. Self-hosted Code Mode is lowest everywhere at about a tenth to a fifth of a cent, correct 5 of 5 each time. Plain was correct 3 of 5, 3 of 5 and 1 of 3, rising to 38 cents per correct answer at 10 years." width="100%">
</p>

Claude Haiku 5.5, USD per correct answer (correct / runs):

| Task | Tool data | Plain | Cached | Code Mode | Code + cached | **Self-hosted** |
|---|---|---|---|---|---|---|
| **T4** hot days, 1 year | ~8k, 1 call | 0.0071 (3/5) | 0.0038 (5/5) | 0.0086 (5/5) | 0.0065 (5/5) | **0.0013** (5/5) |
| **L5** same, 5 years | ~40k, 5 calls | 0.0176 (3/5) | 0.0117 (4/5) | 0.0096 (5/5) | 0.0073 (5/5) | **0.0021** (5/5) |
| **L10** same, 10 years | ~80k, 10 calls | 0.3803 (1/3) | not run | 0.0083 (5/5) | 0.0070 (5/5) | **0.0023** (5/5) |
| **D1** OAuth mentions in one 58-page wiki | ~120k, 1 call | none (0/2, $0.142 a run) | none (0/2, $0.142 a run) | 0.0074 (2/2) | 0.0059 (2/2) | **0.0012** (2/2) |

Claude Sonnet 5.5, 16k output limit:

| Task | Plain | Code + cached | Self-hosted |
|---|---|---|---|
| **L10** | 0.3324 (2/2) | 0.0549 (2/2) | rate-limited, see Limits |
| **D1** | not run | 0.0331 (1/1) | **0.0158** (1/1) |

<details>
<summary><b>What the failures were</b></summary>

- **Wrong dates (plain and cached).** Five runs got the count right but named the wrong hottest day (5 May, 6 May, or dates in mid-April instead of 4 May). The models said they read the daily arrays by hand. Every Code Mode run computed the dates and got them right.
- **No answer (`max_tokens`).** Two of three plain Haiku runs on the 10-year task, and all four plain and cached runs on DeepWiki, used up the full 16k output tokens working through the data and stopped before answering. Each still cost $0.10–0.14.
- **Expensive success.** The one plain Haiku run that answered the 10-year task made an extra tool call, pushed its prompt past 100k tokens into the higher price tier, and cost $0.17.

</details>

### v0.1: the size sweep on Sonnet

Average cost per run, USD, Claude Sonnet 5.5, 4,096-token output limit:

| Task | MCP calls | Tool data | Plain | Cached | Code | Code + cached |
|---|---|---|---|---|---|---|
| **T2** rank 8 countries by GDP growth | 8 | ~1k | 0.0748 | 0.0639 | 0.0648 | **0.0536** |
| **T4** hot days in Hyderabad, 1 year | 1 | ~8k | 0.0649 | **0.0440** | 0.0635 | 0.0516 |
| **L5** same, 5 years | 5 | ~40k | 0.1688 | 0.1629 | 0.0646 | **0.0546** |
| **L10** same, 10 years | 10 | ~80k | 0.3240 ❌ | 0.3062 ❌ | 0.0673 ✅ | **0.0564** ✅ |

❌ empty answer (hit the 4,096-token output limit; v0.2 confirmed the cause) · ✅ correct (41 days). T2 and T4: 2 runs per mode; L5 and L10: 1.

<p align="center">
  <img src="charts/small-tasks.png" alt="Bar charts for two small tasks on Sonnet. 8-call fan-out with about 1k tokens of data: plain 7.5 cents, cached 6.4, Code Mode 6.5, Code Mode with caching 5.4 cents, 28 percent below plain. 1 call with about 8k tokens: plain 6.5 cents, cached 4.4 cents, 32 percent below plain and the cheapest, Code Mode 6.3, Code Mode with caching 5.2." width="100%">
</p>

<details>
<summary><b>What drives the numbers</b></summary>

1. **The API's Code Mode has a fixed cost.** About 26k input tokens per run regardless of task (sandbox instructions and the generated code), plus a container fee of about $0.004. On Haiku that fee alone costs more than all the tokens.
2. **Self-hosted Code Mode's fixed cost is smaller.** About 6k fresh input tokens plus ~12k cached, and no container fee.
3. **Code Mode saves on output.** 600–1,900 output tokens per run against 2,000–18,000 for plain, because the model no longer reads and narrates each intermediate result. Output costs 5x more per token than input.
4. **Caching removes most of the API Code Mode's fixed cost.** Code + cached dropped to about 8k fresh input tokens per run.
5. **Plain cost scales with the data.** Every result passes through the context, and caching the tool definitions barely helps once results dominate.

</details>

## A rule of thumb

**For agent builders**

1. **Turn on prompt caching first.** It is a configuration change, and it saved 15–32% on small tasks.
2. **Use Code Mode for anything that filters, counts, ranks or joins.** It was the only approach that was always right, and the gap in cost grows with the data.
3. **Use Code Mode with caching, not instead of it.** Without caching, the API's Code Mode overhead cancels its savings on small tasks.
4. **Consider self-hosting the sandbox** if you already run one. It was 3–5x cheaper per correct answer than the API's Code Mode in these runs.
5. **Track cost per correct answer.** A cheap run that returns nothing, or the wrong date, is the most expensive run you have.

**For MCP server builders**

1. **Return structured JSON on request.** Code can filter JSON; it cannot reliably filter a markdown table.
2. **Make truncation loud.** If a result is cut, say so at the top, with the filter or page that gets the rest.
3. **Offer narrow queries.** Date ranges, fields and limits let every mode ask for less in the first place.
4. **Pass upstream errors through clearly.** When the weather provider rate-limited these runs, the models reported the HTTP 429 honestly instead of guessing, because the error text reached them.

## Test your own MCP server

```bash
python codemode_test.py \
  --mcp-url https://your-server.example.com/mcp \
  --header "Authorization: Bearer $YOUR_TOKEN" \
  --tasks-file my_tasks.json --tasks A,B,C \
  --model haiku --repeats 3 --budget 5
```

Write `my_tasks.json` in the same shape as [`tasks.json`](tasks.json):

```json
{
  "A": {
    "server": "https://your-server.example.com/mcp",
    "prompt": "The question, exactly as your users ask it.",
    "reference": "The right answer, fetched from your server before any model run.",
    "check": ["regex the answer must match", "another regex"]
  }
}
```

Pick tasks your agents actually run, include at least one that pulls a lot of data, and record the right answers before you start.

<details>
<summary>Compatibility notes</summary>

- The script speaks MCP over **streamable HTTP**, handles JSON and SSE responses, and does the `initialize` handshake, keeping an `Mcp-Session-Id` if the server issues one. Servers without sessions work too.
- One run uses one server. Run each server's tasks in a separate command.
- The API's Code Mode here is Claude's programmatic tool calling. Self-hosted Code Mode works with any tool-calling model if you swap the client. Other runtimes (goose, OpenCode, Mastra, Cloudflare's Code Mode SDK and others) implement the pattern differently; their overhead and fees will differ.

</details>

## Is this for you?

**Good fit if you** run agents against MCP servers, pay for the tokens, and want a cheap, honest way to decide between plain calls, caching and Code Mode for your own workloads.

**Not a fit if you** want a leaderboard across models, or need statistically significant results without running more repeats.

## Limits

- **Small sample.** Two servers, two models, one to five runs per cell. Haiku carries the five-run cells; Sonnet has one to two.
- **Rate limits.** During the Sonnet runs, the weather provider behind GlobalPulse returned HTTP 429 (hourly limit). Four runs (3 self-hosted, 1 Code + cached on L10) are marked `upstream_error` and left out of accuracy and cost per correct answer. Self-hosted Code Mode on Sonnet for L10 was not re-run.
- **Cells not run.** Budget ran out before cached on Haiku L10.
- **List prices.** Costs are computed from token counts and the prices in `codemode_test.py`. Check them against current pricing. The code-execution container fee ($0.05 per session-hour, 5-minute minimum) is an estimate.
- **Cold caches.** Cached modes often paid a fresh cache write. Under steady traffic those writes are shared, so cached costs in production would be lower.
- **Output limit.** v0.1 used 4,096 output tokens, v0.2 used 16,000. Plain runs still hit 16,000 on the largest tasks.
- **Grading.** Checks are regexes, re-applied to every v0.2 answer after the runs and checked by hand. Two counts are accepted for one DeepWiki page (43 or 44) depending on whether the page's own title line is counted.
- **Server truncation.** GlobalPulse cuts results at 50,000 characters, and its markdown format shows only the first 30 days of weather. The weather tasks ask for one year per call in JSON to stay under that cap.

## Roadmap

- ✅ **v0.1** Four modes, size sweep to ~80k tokens on Sonnet, published results and charts
- ✅ **v0.2** Five runs per cell on Haiku and a 16k output limit
- ✅ **v0.2** Cost per correct answer in every summary
- ✅ **v0.2** A second MCP server with large documents (DeepWiki, ~120k tokens per call)
- ✅ **v0.2** Session-based MCP servers (`initialize` handshake, `Mcp-Session-Id`)
- ✅ **v0.2** A second Code Mode runtime: self-hosted Code Mode for any model
- [ ] Your server: open a *Break-even report* issue

## File structure

<details>
<summary>Show the repository layout</summary>

```
mcp-codemode-cost-test/
├── codemode_test.py          # the test: 5 modes, billed usage, auto-checks, MCP sessions
├── reference_answers.py      # recomputes every right answer from the live servers
├── tasks.json                # prompts, servers, reference answers, check regexes
├── requirements.txt
├── results/
│   ├── 2026-12-20-runs.csv         # v0.1 runs (Sonnet)
│   ├── 2026-12-20-v02-runs.csv     # v0.2 runs (Haiku and Sonnet), re-graded
│   └── 2026-12-20-v02-answers.md   # every v0.2 final answer
├── charts/                   # README charts, drawn from the results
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

**Pavan Galiveeti**, Lead PM building AI products. Built in public with [Claude](https://claude.com) as pair programmer, on the [GlobalPulse MCP server](https://github.com/gpavan1992/Globalpulse-MCP) and the public [DeepWiki MCP server](https://mcp.deepwiki.com). Feedback welcome on [LinkedIn](https://linkedin.com/in/pavangaliveeti) or in [issues](https://github.com/gpavan1992/mcp-codemode-cost-test/issues).

## License

[MIT](LICENSE). Free to use, modify and redistribute, including commercially. Keep the copyright notice.

<p align="center">
  <sub>Numbers from December 2026 list prices and a small sample. Re-run before you rely on them.</sub>
</p>
