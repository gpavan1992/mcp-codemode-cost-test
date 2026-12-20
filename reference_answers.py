"""Recompute every reference answer directly from the MCP servers (no model, no API key).

Run this before a paid run if the published references might be stale: DeepWiki pages can be
regenerated, and weather reanalysis data is occasionally revised.
"""
import json, re, statistics as st
from codemode_test import MCP, DEFAULT_MCP_URL

gp = MCP(DEFAULT_MCP_URL, {})


def wb(code):
    rows = json.loads(gp.call("globalpulse_worldbank_get_indicator",
                              {"country_code": code, "indicator": "NY.GDP.MKTP.KD.ZG", "start_year": 2014,
                               "end_year": 2024, "response_format": "json"})[0])
    rows = rows if isinstance(rows, list) else rows.get("data", [])
    return [r["value"] for r in rows if r.get("value") is not None]


def hot_days(year):
    d = json.loads(gp.call("globalpulse_weather_get_historical",
                           {"latitude": 17.385, "longitude": 78.4867, "start_date": f"{year}-01-01",
                            "end_date": f"{year}-12-31", "response_format": "json"})[0])["daily"]
    tm = d["temperature_2m_max"]
    return sum(1 for x in tm if x is not None and x > 40), max(zip(tm, d["time"]))


countries = {"IN": "India", "CN": "China", "ID": "Indonesia", "US": "United States",
             "GB": "United Kingdom", "DE": "Germany", "BR": "Brazil", "JP": "Japan"}
gdp = sorted(((n, round(st.mean(wb(k)), 2), round(st.pstdev(wb(k)), 2)) for k, n in countries.items()),
             key=lambda x: -x[1])
print("T2:", ", ".join(f"{n} {m:.2f}" for n, m, _ in gdp), "| most volatile:", max(gdp, key=lambda x: x[2])[0])

years = {y: hot_days(y) for y in range(2015, 2025)}
print("T4: 2024 ->", years[2024][0], "days, hottest", years[2024][1])
print("L5: total", sum(years[y][0] for y in range(2020, 2025)))
print("L10:", {y: v[0] for y, v in years.items()}, "total", sum(v[0] for v in years.values()))

dw = MCP("https://mcp.deepwiki.com/mcp", {})
text = dw.call("read_wiki_contents", {"repoName": "modelcontextprotocol/python-sdk"})[0]
pages = re.split(r"(?m)^# Page: ", text)[1:]
hits = sorted(((p.splitlines()[0].strip(), len(re.findall("oauth", p, re.I))) for p in pages), key=lambda x: -x[1])
print(f"D1: {len(pages)} pages ({len(text):,} chars);", "; ".join(f"{t} {n}" for t, n in hits if n >= 10))
