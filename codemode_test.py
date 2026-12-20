"""
MCP Code Mode cost test: the same prompts against one MCP server in five modes,
with billed token counts read from every API response.

Modes
  plain       normal tool calling; every tool result goes into the model's context
  cached      plain + prompt caching on the tool definitions
  code        Code Mode via the Claude API's programmatic tool calling: the model writes
              Python in Anthropic's sandbox, the sandbox calls the MCP tools, only the
              final output returns
  codecached  code + prompt caching on the tool definitions
  selfcode    self-hosted Code Mode: the model writes Python, THIS machine runs it in a
              locked-down subprocess that can only reach the MCP tools through this
              script; works with any tool-calling model, no container fee

Quick start
  python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  export ANTHROPIC_API_KEY=...
  python codemode_test.py --model haiku --tasks T2 --repeats 1          # smoke test, ~$0.02

Your own MCP server
  python codemode_test.py --mcp-url https://your-server/mcp \
      --header "Authorization: Bearer $TOKEN" --tasks-file my_tasks.json ...

Outputs (in --out-dir, default ./runs)
  results.csv   one row per run: tokens, cost, turns, stop reason, auto-check
  answers.md    every final answer, to check by hand
"""
import argparse, csv, json, os, re, shutil, subprocess, sys, tempfile, time
import requests

DEFAULT_MCP_URL = "https://globalpulse-mcp-production.up.railway.app/mcp"

MODELS = {
    "haiku":  "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus":   "claude-opus-5-5",
}
# USD per million tokens: input, output, cache read, cache write (5 min). Check current pricing.
# Haiku 5.5 is priced per request in two tiers: prompts up to 100k tokens, and prompts above.
PRICES = {
    "haiku":  dict(inp=0.10, out=0.50,  cread=0.01, cwrite=0.125),
    "sonnet": dict(inp=2.00, out=10.00, cread=0.20, cwrite=2.50),
    "opus":   dict(inp=4.00, out=20.00, cread=0.40, cwrite=5.00),
}
LONG_PROMPT = {"haiku": (100_000, dict(inp=0.50, out=2.50, cread=0.05, cwrite=0.625))}
# Anthropic code execution: $0.05 per session-hour, 5-minute minimum (estimate; check billing)
CODE_EXEC_PER_RUN = 0.05 * 5 / 60
CODE_TOOL = "code_execution_20260120"
MODES = ("plain", "cached", "code", "codecached", "selfcode")
MAX_TURNS = 20
SELFCODE_TIMEOUT = 180          # seconds per script
SELFCODE_OUTPUT_LIMIT = 20_000  # characters of printed output returned to the model


# ---------- MCP over streamable HTTP ----------
class MCP:
    """Minimal streamable-HTTP MCP client. Tries the initialize handshake once and keeps
    the Mcp-Session-Id if the server issues one; falls back to stateless JSON-RPC."""

    def __init__(self, url, headers):
        self.url, self.headers = url, dict(headers)
        self.session_id, self._initialized, self._id = None, False, 0

    def _post(self, payload, expect_reply=True):
        h = {"content-type": "application/json",
             "accept": "application/json, text/event-stream", **self.headers}
        if self.session_id:
            h["mcp-session-id"] = self.session_id
        r = requests.post(self.url, timeout=180, headers=h, json=payload)
        r.raise_for_status()
        sid = r.headers.get("mcp-session-id")
        if sid:
            self.session_id = sid
        if not expect_reply or not r.text.strip():
            return None
        text = r.text
        if text.lstrip().startswith("event:") or "\ndata:" in text:      # SSE response
            datas = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")]
            msgs = [json.loads(d) for d in datas if d]
            replies = [m for m in msgs if m.get("id") == payload.get("id")]
            msg = replies[-1] if replies else msgs[-1]
        else:
            msg = json.loads(text)
        if "error" in msg:
            raise RuntimeError(msg["error"])
        return msg["result"]

    def _ensure_init(self):
        if self._initialized:
            return
        self._initialized = True
        try:
            self._post({"jsonrpc": "2.0", "id": self._next(), "method": "initialize",
                        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "mcp-codemode-cost-test", "version": "0.2"}}})
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_reply=False)
        except Exception:
            self.session_id = None          # server does not do sessions: stay stateless

    def _next(self):
        self._id += 1
        return self._id

    def rpc(self, method, params=None):
        self._ensure_init()
        return self._post({"jsonrpc": "2.0", "id": self._next(), "method": method, "params": params or {}})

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


# ---------- self-hosted Code Mode ----------
PY_TYPES = {"string": "str", "integer": "int", "number": "float", "boolean": "bool",
            "array": "list", "object": "dict"}


def _py_type(schema):
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if not t and "anyOf" in schema:
        t = next((s.get("type") for s in schema["anyOf"] if s.get("type") not in (None, "null")), "string")
    return PY_TYPES.get(t, "object")


def selfcode_tool(base_tools):
    """One `run_python` tool whose description lists every MCP tool as a Python function."""
    sigs = []
    for t in base_tools:
        props = t["input_schema"].get("properties", {})
        req = set(t["input_schema"].get("required", []))
        params = [f"{p}: {_py_type(s)}" for p, s in props.items() if p in req] + \
                 [f"{p}: {_py_type(s)} = {json.dumps(s['default']) if 'default' in s else 'None'}"
                  for p, s in props.items() if p not in req]
        doc = " ".join(t["description"].split())[:600]
        sigs.append(f"def {t['name']}({', '.join(params)}) -> str:\n    \"\"\"{doc}\"\"\"")
    desc = (
        "Run a Python 3 script. These functions are already defined and call the real MCP tools; "
        "each returns the tool's text result as a string (parse JSON results with json.loads when you "
        "request JSON). Use plain Python for all filtering, counting and arithmetic. Only what you print() "
        f"is returned to you, cut at {SELFCODE_OUTPUT_LIMIT} characters, so print just what the answer needs. "
        "The script has no network access except through these functions.\n\n" + "\n\n".join(sigs))
    return {"name": "run_python", "description": desc,
            "input_schema": {"type": "object", "properties": {"code": {"type": "string",
                             "description": "Python 3 source to run"}}, "required": ["code"]}}


PRELUDE = r'''
import sys, json, io, traceback
_out = io.StringIO(); _real_out = sys.stdout; sys.stdout = _out
def _call(name, args):
    _real_out.write("\x00TOOL" + json.dumps({"name": name, "args": args}) + "\n"); _real_out.flush()
    reply = json.loads(sys.stdin.readline())
    if reply.get("error"): raise RuntimeError(reply["text"])
    return reply["text"]
'''


def run_selfcode(code, mcp, tool_names):
    """Run model-written code in a subprocess; broker its tool calls; return (output, calls, errors)."""
    stubs = "\n".join(f"def {n}(**kw):\n    return _call({n!r}, {{k: v for k, v in kw.items() if v is not None}})"
                      for n in tool_names)
    script = PRELUDE + stubs + "\ntry:\n    exec(compile(" + json.dumps(code or "pass") + ", '<model_script>', 'exec'), globals())\n" + \
        "except BaseException:\n    traceback.print_exc(file=_out)\n" + \
        "_real_out.write('\\x00DONE' + json.dumps(_out.getvalue()) + '\\n'); _real_out.flush()\n"
    work = tempfile.mkdtemp(prefix="selfcode-")
    path = os.path.join(work, "script.py")
    open(path, "w").write(script)
    cmd = [sys.executable, "-I", path]
    if sys.platform == "darwin" and shutil.which("sandbox-exec"):
        cmd = ["sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"] + cmd

    def limits():
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (SELFCODE_TIMEOUT, SELFCODE_TIMEOUT))
            if sys.platform != "darwin":
                resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
        except Exception:
            pass

    calls = errors = 0
    proc = subprocess.Popen(cmd, cwd=work, env={"PATH": "/usr/bin:/bin"}, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            preexec_fn=limits if os.name == "posix" else None)
    output, t0 = None, time.time()
    try:
        for line in proc.stdout:
            if line.startswith("\x00TOOL"):
                req = json.loads(line[5:])
                text, is_err = mcp.call(req["name"], req["args"])
                calls += 1
                errors += is_err
                proc.stdin.write(json.dumps({"text": text, "error": is_err}) + "\n")
                proc.stdin.flush()
            elif line.startswith("\x00DONE"):
                output = json.loads(line[5:])
            if time.time() - t0 > SELFCODE_TIMEOUT:
                proc.kill()
                break
        proc.wait(timeout=10)
    except Exception as e:
        proc.kill()
        output = f"Script runner error: {e}"
    if output is None:
        err = proc.stderr.read()[-2000:] if proc.stderr else ""
        output = f"Script did not finish (timeout or crash).\n{err}"
    shutil.rmtree(work, ignore_errors=True)
    if len(output) > SELFCODE_OUTPUT_LIMIT:
        output = output[:SELFCODE_OUTPUT_LIMIT] + f"\n[output cut at {SELFCODE_OUTPUT_LIMIT} characters]"
    return output or "(the script printed nothing)", calls, errors


# ---------- one run ----------
def price_request(model_key, us):
    p = PRICES[model_key]
    prompt = us["inp"] + us["cread"] + us["cwrite"]
    if model_key in LONG_PROMPT and prompt > LONG_PROMPT[model_key][0]:
        p = LONG_PROMPT[model_key][1]
    return (us["inp"] * p["inp"] + us["out"] * p["out"] + us["cread"] * p["cread"] + us["cwrite"] * p["cwrite"]) / 1e6


def run(client, mcp, model_key, mode, prompt, base_tools, max_tokens):
    tools = json.loads(json.dumps(base_tools))
    if mode == "selfcode":
        tools = [selfcode_tool(base_tools)]
        tools[-1]["cache_control"] = {"type": "ephemeral"}
    if mode in ("cached", "codecached"):
        tools[-1]["cache_control"] = {"type": "ephemeral"}       # caches every tool definition
    if mode in ("code", "codecached"):
        for t in tools:
            t["allowed_callers"] = [CODE_TOOL]                   # tools callable only from code
        tools = [{"type": CODE_TOOL, "name": "code_execution"}] + tools
    names = [t["name"] for t in base_tools]

    messages = [{"role": "user", "content": prompt}]
    u = dict(inp=0, out=0, cread=0, cwrite=0)
    cost = 0.0
    container, turns, calls, errors, stop, final = None, 0, 0, 0, "", ""

    while turns < MAX_TURNS:
        turns += 1
        kw = dict(model=MODELS[model_key], max_tokens=max_tokens, tools=tools, messages=messages)
        if container:
            kw["container"] = container
        with client.messages.stream(**kw) as s:           # streaming: needed for long outputs
            resp = s.get_final_message()

        us = resp.usage
        req = dict(inp=us.input_tokens, out=us.output_tokens,
                   cread=getattr(us, "cache_read_input_tokens", 0) or 0,
                   cwrite=getattr(us, "cache_creation_input_tokens", 0) or 0)
        for k in u:
            u[k] += req[k]
        cost += price_request(model_key, req)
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
            if mode == "selfcode" and b.name == "run_python":
                text, n, e = run_selfcode(b.input.get("code", ""), mcp, names)
                calls += n
                errors += e
                is_err = False
            else:
                text, is_err = mcp.call(b.name, b.input)
                calls += 1
                errors += is_err
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": is_err})
        messages.append({"role": "user", "content": results})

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
    return "pass" if all(re.search(p, final, re.I) for p in patterns) else "fail"


def summary(rows, tasks_order, modes):
    """Average cost per run and cost per correct answer, per task and mode."""
    lines = ["", "Cost per run (avg)  |  correct / runs  |  cost per correct answer (USD)"]
    lines.append(f"{'task':6}" + "".join(f"{m:>30}" for m in modes))
    for task in tasks_order:
        line = f"{task:6}"
        for m in modes:
            rs = [r for r in rows if r["task"] == task and r["mode"] == m]
            if not rs:
                line += f"{'-':>30}"
                continue
            total = sum(r["cost"] for r in rs)
            ok = sum(r["check"] == "pass" for r in rs)
            checked = sum(r["check"] in ("pass", "fail", "empty") for r in rs)
            cpc = f"{total / ok:.4f}" if ok else ("none correct" if checked else "manual")
            line += f"{total / len(rs):>9.4f} | {ok}/{len(rs)} | {cpc:>12}"
        lines.append(line)
    return "\n".join(lines)


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=MODELS, default="haiku")
    ap.add_argument("--tasks", default="T2,T4")
    ap.add_argument("--tasks-file", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.json"))
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=16000, help="output token limit per API call")
    ap.add_argument("--budget", type=float, default=2.00, help="stop when total spend reaches this (USD)")
    ap.add_argument("--max-run", type=float, default=0.80, help="stop if a single run costs more (USD)")
    ap.add_argument("--mcp-url", default=None, help="overrides the task file's server")
    ap.add_argument("--header", action="append", default=[], help='extra MCP header, e.g. "Authorization: Bearer X"')
    ap.add_argument("--out-dir", default="runs")
    a = ap.parse_args()

    import anthropic
    tasks = json.load(open(a.tasks_file))
    modes = a.modes.split(",")
    for m in modes:
        if m not in MODES:
            sys.exit(f"Unknown mode {m}. Use: {', '.join(MODES)}")
    task_ids = a.tasks.split(",")
    servers = {a.mcp_url or tasks[t].get("server", DEFAULT_MCP_URL) for t in task_ids}
    if len(servers) > 1:
        sys.exit("Tasks in one run must share a server. Run each server's tasks separately.")
    url = servers.pop()
    headers = {k.strip(): v.strip() for k, v in (h.split(":", 1) for h in a.header)}

    mcp = MCP(url, headers)
    client = anthropic.Anthropic()
    base_tools = mcp.tools()
    os.makedirs(a.out_dir, exist_ok=True)
    print(f"Loaded {len(base_tools)} tools from {url}"
          f"{' (session ' + mcp.session_id[:8] + '…)' if mcp.session_id else ''}. Model: {MODELS[a.model]}\n")

    rows, total, stopped = [], 0.0, False
    with open(os.path.join(a.out_dir, "answers.md"), "a") as ans:
        for task in task_ids:
            spec = tasks[task]
            for mode in modes:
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
                    r.update(model=a.model, task=task, mode=mode, rep=i, max_tokens=a.max_tokens,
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
            "turns", "tool_calls", "tool_errors", "stop_reason", "check", "max_tokens", "seconds"]
    path = os.path.join(a.out_dir, "results.csv")
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        if new:
            w.writeheader()
        w.writerows([{k: r[k] for k in keys} for r in rows])

    print(summary(rows, task_ids, modes))
    print(f"\nTotal spent this session: ${total:.3f}  ({path}, {os.path.join(a.out_dir, 'answers.md')})")


if __name__ == "__main__":
    main()
