"""
MCP Code Mode cost test: the same prompts against one MCP server in four modes,
with billed token counts read from every API response.

Modes
  plain       normal tool calling; every tool result goes into the model's context
  cached      plain + prompt caching on the tool definitions
  code        Code Mode via programmatic tool calling: the model writes Python in a
              sandbox, the sandbox calls the MCP tools, only the final output returns
  codecached  code + prompt caching on the tool definitions

Quick start
  python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  export ANTHROPIC_API_KEY=...
  python codemode_test.py --model haiku --tasks T2 --repeats 1          # smoke test, ~$0.02
  python codemode_test.py --model sonnet --tasks T2,T4,L5,L10 \
      --modes plain,cached,code,codecached --repeats 2 --budget 4 --max-run 0.8

Your own MCP server
  python codemode_test.py --mcp-url https://your-server/mcp \
      --header "Authorization: Bearer $TOKEN" --tasks-file my_tasks.json ...

Outputs (in --out-dir, default ./runs)
  results.csv   one row per run: tokens, cost, turns, stop reason, auto-check
  answers.md    every final answer, to check by hand
"""
import argparse, csv, json, os, re, sys, time
import requests
import anthropic

DEFAULT_MCP_URL = "https://globalpulse-mcp-production.up.railway.app/mcp"

MODELS = {
    "haiku":  "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus":   "claude-opus-5-5",
}
# USD per million tokens: input, output, cache read, cache write (5 min). Check current pricing.
PRICES = {
    "haiku":  dict(inp=0.10, out=0.50,  cread=0.01, cwrite=0.125),   # prompts up to 100k tokens
    "sonnet": dict(inp=2.00, out=10.00, cread=0.20, cwrite=2.50),
    "opus":   dict(inp=4.00, out=20.00, cread=0.40, cwrite=5.00),
}
# Code execution: $0.05 per session-hour, 5-minute minimum (estimate; check your billing page)
CODE_EXEC_PER_RUN = 0.05 * 5 / 60
CODE_TOOL = "code_execution_20260120"
MODES = ("plain", "cached", "code", "codecached")
MAX_TURNS = 20


# ---------- MCP over streamable HTTP (stateless JSON-RPC) ----------
class MCP:
    def __init__(self, url, headers):
        self.url, self.headers = url, headers

    def rpc(self, method, params=None):
        r = requests.post(
            self.url, timeout=120,
            headers={"content-type": "application/json",
                     "accept": "application/json, text/event-stream", **self.headers},
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        )
        r.raise_for_status()
        text = r.text
        if text.lstrip().startswith("event:") or "\ndata:" in text:      # SSE response
            text = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")][-1]
        msg = json.loads(text)
        if "error" in msg:
            raise RuntimeError(msg["error"])
        return msg["result"]

    def tools(self):
        return [{"name": t["name"], "description": t.get("description", ""),
                 "input_schema": t["inputSchema"]} for t in self.rpc("tools/list")["tools"]]

    def call(self, name, args):
        try:
            res = self.rpc("tools/call", {"name": name, "arguments": args})
            text = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
            return text, bool(res.get("isError"))
        except Exception as e:
            return f"Tool error: {e}", True


# ---------- one run ----------
def run(client, mcp, model_key, mode, prompt, base_tools, max_tokens):
    tools = json.loads(json.dumps(base_tools))
    if mode in ("cached", "codecached"):
        tools[-1]["cache_control"] = {"type": "ephemeral"}       # caches every tool definition
    if mode in ("code", "codecached"):
        for t in tools:
            t["allowed_callers"] = [CODE_TOOL]                   # tools callable only from code
        tools = [{"type": CODE_TOOL, "name": "code_execution"}] + tools

    messages = [{"role": "user", "content": prompt}]
    u = dict(inp=0, out=0, cread=0, cwrite=0)
    container, turns, calls, errors, stop, final = None, 0, 0, 0, "", ""

    while turns < MAX_TURNS:
        turns += 1
        kw = dict(model=MODELS[model_key], max_tokens=max_tokens, tools=tools, messages=messages)
        if container:
            kw["container"] = container
        resp = client.messages.create(**kw)

        us = resp.usage
        u["inp"] += us.input_tokens
        u["out"] += us.output_tokens
        u["cread"] += getattr(us, "cache_read_input_tokens", 0) or 0
        u["cwrite"] += getattr(us, "cache_creation_input_tokens", 0) or 0
        if getattr(resp, "container", None):
            container = resp.container.id
        stop = resp.stop_reason

        messages.append({"role": "assistant", "content": resp.content})
        tool_uses = [b for b in resp.content if b.type == "tool_use"]
        if stop != "tool_use" or not tool_uses:
            final = "\n".join(b.text for b in resp.content if b.type == "text")
            break

        results = []
        for b in tool_uses:
            text, is_err = mcp.call(b.name, b.input)
            calls += 1
            errors += is_err
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": is_err})
        messages.append({"role": "user", "content": results})

    p = PRICES[model_key]
    cost = (u["inp"] * p["inp"] + u["out"] * p["out"] + u["cread"] * p["cread"] + u["cwrite"] * p["cwrite"]) / 1e6
    if mode in ("code", "codecached") and container:
        cost += CODE_EXEC_PER_RUN
    return dict(turns=turns, tool_calls=calls, tool_errors=errors, stop_reason=stop,
                input=u["inp"], output=u["out"], cache_read=u["cread"], cache_write=u["cwrite"],
                cost=round(cost, 5)), final


def auto_check(final, patterns):
    if not patterns:
        return "manual"
    if not final.strip():
        return "empty"
    return "pass" if all(re.search(p, final) for p in patterns) else "fail"


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=MODELS, default="haiku")
    ap.add_argument("--tasks", default="T2,T4")
    ap.add_argument("--tasks-file", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.json"))
    ap.add_argument("--modes", default="plain,cached,code,codecached")
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=4096, help="output token limit per API call")
    ap.add_argument("--budget", type=float, default=2.00, help="stop when total spend reaches this (USD)")
    ap.add_argument("--max-run", type=float, default=0.80, help="stop if a single run costs more (USD)")
    ap.add_argument("--mcp-url", default=DEFAULT_MCP_URL)
    ap.add_argument("--header", action="append", default=[], help='extra MCP header, e.g. "Authorization: Bearer X"')
    ap.add_argument("--out-dir", default="runs")
    a = ap.parse_args()

    tasks = json.load(open(a.tasks_file))
    for m in a.modes.split(","):
        if m not in MODES:
            sys.exit(f"Unknown mode {m}. Use: {', '.join(MODES)}")
    headers = dict(h.split(":", 1) for h in a.header)
    headers = {k.strip(): v.strip() for k, v in headers.items()}

    mcp = MCP(a.mcp_url, headers)
    client = anthropic.Anthropic()
    base_tools = mcp.tools()
    os.makedirs(a.out_dir, exist_ok=True)
    print(f"Loaded {len(base_tools)} tools from {a.mcp_url}. Model: {MODELS[a.model]}\n")

    rows, total, stopped = [], 0.0, False
    with open(os.path.join(a.out_dir, "answers.md"), "a") as ans:
        for task in a.tasks.split(","):
            spec = tasks[task]
            for mode in a.modes.split(","):
                for i in range(1, a.repeats + 1):
                    if stopped or total >= a.budget:
                        stopped = True
                        break
                    t0 = time.time()
                    try:
                        r, final = run(client, mcp, a.model, mode, spec["prompt"], base_tools, a.max_tokens)
                    except Exception as e:
                        print(f"{task:4} {mode:10} #{i}  FAILED: {e}")
                        continue
                    r.update(model=a.model, task=task, mode=mode, rep=i,
                             seconds=round(time.time() - t0, 1),
                             check=auto_check(final, spec.get("check", [])),
                             time=time.strftime("%Y-%m-%dT%H:%M:%S"))
                    rows.append(r)
                    total += r["cost"]
                    print(f"{task:4} {mode:10} #{i}  ${r['cost']:.4f}  in={r['input']:>6} out={r['output']:>5} "
                          f"cache_r={r['cache_read']:>5} calls={r['tool_calls']:>2} err={r['tool_errors']} "
                          f"stop={r['stop_reason']:<10} check={r['check']:<6} total=${total:.3f}")
                    ans.write(f"\n## {a.model} {task} {mode} #{i}  (check: {r['check']}, stop: {r['stop_reason']})\n{final}\n")
                    if r["cost"] > a.max_run:
                        print(f"Run cost > ${a.max_run}. Stopping to protect credits.")
                        stopped = True
    if stopped:
        print("Stopped early (budget or per-run limit).")
    if not rows:
        sys.exit("No successful runs.")

    keys = ["time", "model", "task", "mode", "rep", "cost", "input", "output", "cache_read", "cache_write",
            "turns", "tool_calls", "tool_errors", "stop_reason", "check", "seconds"]
    path = os.path.join(a.out_dir, "results.csv")
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        if new:
            w.writeheader()
        w.writerows([{k: r[k] for k in keys} for r in rows])

    modes = a.modes.split(",")
    print("\nAverage cost per run (USD)")
    print(f"{'task':6}" + "".join(f"{m:>12}" for m in modes))
    for task in a.tasks.split(","):
        line = f"{task:6}"
        for m in modes:
            c = [r["cost"] for r in rows if r["task"] == task and r["mode"] == m]
            line += f"{(sum(c) / len(c)) if c else float('nan'):>12.4f}"
        print(line)
    print(f"\nTotal spent this session: ${total:.3f}  ({path}, {os.path.join(a.out_dir, 'answers.md')})")


if __name__ == "__main__":
    main()
