"""Offline checks, run in CI. No network, no API key.

1. codemode_test.py parses and exposes the expected modes and helpers.
2. tasks.json is well formed: every task has a prompt, a reference and a check list.
3. Each task's check regexes pass on its reference answer and fail on an empty answer.
4. The published results CSV has the expected columns and sane values.
5. No API keys are committed anywhere in the repository.
"""
import ast, csv, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# 1. script
src = open(os.path.join(ROOT, "codemode_test.py")).read()
ast.parse(src)
import codemode_test as c  # noqa: E402  (requests and anthropic are installed in CI)
check(c.MODES == ("plain", "cached", "code", "codecached", "selfcode"), "MODES changed")
check(callable(c.run_selfcode) and callable(c.summary), "missing selfcode runner or summary")
check(set(c.PRICES) == set(c.MODELS), "every model needs a price")

# 2-3. tasks
tasks = json.load(open(os.path.join(ROOT, "tasks.json")))
for tid, t in tasks.items():
    if tid.startswith("_"):
        continue
    for key in ("prompt", "reference", "check"):
        check(key in t, f"{tid}: missing {key}")
    for pat in t.get("check", []):
        try:
            re.compile(pat)
        except re.error as e:
            failures.append(f"{tid}: bad regex {pat!r}: {e}")
    if t.get("check"):
        check(c.auto_check(t["reference"], t["check"]) == "pass", f"{tid}: checks do not pass on the reference answer")
        check(c.auto_check("", t["check"]) == "empty", f"{tid}: empty answer not reported as empty")

# 4. results (two schemas: v0.1 hand-assembled, v0.2 written by the script)
import glob
rows = []
for path in sorted(glob.glob(os.path.join(ROOT, "results", "*.csv"))):
    rs = list(csv.DictReader(open(path)))
    check(rs, f"{os.path.basename(path)} is empty")
    for r in rs:
        cost = float(r.get("cost_usd") or r.get("cost"))
        label = r.get("answer") or r.get("check")
        check(r["mode"] in c.MODES, f"{os.path.basename(path)}: unknown mode {r['mode']}")
        check(r["task"] in tasks, f"{os.path.basename(path)}: unknown task {r['task']}")
        check(0 < cost < 1, f"{os.path.basename(path)}: odd cost {cost}")
        check(label in {"correct", "empty", "wrong", "not_checked", "pass", "fail", "manual", "upstream_error"},
              f"{os.path.basename(path)}: odd answer label {label}")
    rows += rs

# 5. secrets
key_pattern = re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")
for base, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in {".git", ".venv", "runs", "__pycache__"}]
    for f in files:
        if f.endswith((".png", ".gif", ".jpg")):
            continue
        text = open(os.path.join(base, f), errors="ignore").read()
        check(not key_pattern.search(text), f"possible API key in {os.path.relpath(os.path.join(base, f), ROOT)}")

if failures:
    print("FAILED")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print(f"OK: script, {len(tasks) - 1} tasks, {len(rows)} result rows, no secrets")
