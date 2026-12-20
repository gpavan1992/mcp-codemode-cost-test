"""Draw the README charts from results/2026-12-20-runs.csv."""
import csv, statistics as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = [r for r in csv.DictReader(open("results/2026-12-20-runs.csv")) if r["model"] == "claude-sonnet-5-5"]
MODES = ["plain", "cached", "code", "codecached"]
LABEL = {"plain": "Plain", "cached": "Cached", "code": "Code Mode", "codecached": "Code Mode + cached"}
GREY, BLUE, INK, SOFT = "#B9B8AE", "#2B6FD6", "#222222", "#6B6B6B"
avg = lambda t, m: st.mean(float(r["cost_usd"]) for r in rows if r["task"] == t and r["mode"] == m)
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})

# 1. small tasks
fig, axes = plt.subplots(1, 2, figsize=(13, 3.8))
for ax, (t, title) in zip(axes, [("T2", "8-call fan-out, ~1k tokens of data"), ("T4", "1 call, ~8k tokens of data")]):
    vals = [avg(t, m) for m in MODES]; best = min(vals); plain = vals[0]
    ax.barh([LABEL[m] for m in MODES][::-1], vals[::-1], color=[BLUE if v == best else GREY for v in vals[::-1]])
    ax.axvline(plain, ls="--", lw=1, color=SOFT)
    for y, v in enumerate(vals[::-1]):
        txt = f"${v:.3f}" if v == plain else f"${v:.3f}  ({(v / plain - 1) * 100:+.0f}%)"
        ax.text(0.080, y, txt, va="center", color=INK if v == best else SOFT, fontweight="bold" if v == best else "normal")
    ax.set_title(title, loc="left", fontsize=12); ax.set_xlim(0, 0.115); ax.set_xticks([])
    ax.spines["bottom"].set_visible(False); ax.spines["left"].set_visible(False); ax.tick_params(left=False)
fig.suptitle("On small tasks, Code Mode alone saves little; caching does as well or better", x=0.01, ha="left", fontsize=14)
fig.text(0.01, 0.01, "Average cost per run, USD, Claude Sonnet 5.5, 2 runs per mode. Dashed line = plain.", color=SOFT, fontsize=9)
fig.tight_layout(rect=(0, 0.04, 1, 0.93), w_pad=6); fig.savefig("charts/small-tasks.png", dpi=160); plt.close(fig)

# 2. cost vs data size
x = {"T4": 8, "L5": 40, "L10": 80}
fig, ax = plt.subplots(figsize=(10, 5))
style = {"plain": dict(color=GREY, lw=2), "cached": dict(color=GREY, lw=2, alpha=0.5),
         "code": dict(color=GREY, lw=2, ls="--"), "codecached": dict(color=BLUE, lw=3)}
end_plain = avg("L10", "plain")
for m in MODES:
    ys = [avg(t, m) for t in x]
    ax.plot(list(x.values()), ys, marker="o", **style[m])
    lab = f"{LABEL[m]}  ${ys[-1]:.3f}" + ("" if m == "plain" else f" ({(ys[-1] / end_plain - 1) * 100:+.0f}%)")
    off = {"plain": 0.008, "cached": -0.008, "code": 0.006, "codecached": -0.008}[m]
    ax.text(82, ys[-1] + off, lab, va="center", color=INK if m == "codecached" else SOFT,
            fontweight="bold" if m == "codecached" else "normal")
ax.set_xticks(list(x.values()), ["1 year\n~8k tokens", "5 years\n~40k tokens", "10 years\n~80k tokens"])
ax.set_ylabel("Cost per run (USD)"); ax.set_ylim(0, 0.35); ax.set_xlim(0, 125); ax.grid(axis="y", alpha=0.3)
ax.set_title("Code Mode stays flat at about $0.06 a run; plain tool calling grows with the data", loc="left", fontsize=13)
fig.text(0.01, 0.01, "Raw weather data fetched per task, one MCP call per year. 1 year = 2 runs per mode; 5 and 10 years = 1 run per mode.", color=SOFT, fontsize=9)
fig.tight_layout(rect=(0, 0.04, 1, 1)); fig.savefig("charts/cost-vs-data-size.png", dpi=160); plt.close(fig)
print("charts written")
