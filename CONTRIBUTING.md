# Contributing

Thanks for helping. The most useful contributions, in order:

1. **A break-even report.** Run the test against another MCP server and open an issue with the *Break-even report* template. Include tasks with known answers and at least one that pulls a lot of data.
2. **A new task** for `tasks.json`, with a reference answer fetched directly from the server and `check` regexes that pass on that answer. Note the tool-data size.
3. **Support for another setup**: session-based MCP servers, other Code Mode runtimes, other model providers. Keep the five modes comparable.

## Ground rules

- **Never commit API keys, tokens or `runs/`.** `.gitignore` covers `runs/`; `tests/static_check.py` fails on anything that looks like an Anthropic key.
- **Published numbers stay as measured.** Add new result files with the date in the name; don't edit old ones.
- **Every claim in the README needs a row in a results CSV.**

## Before a pull request

```bash
pip install -r requirements.txt
python tests/static_check.py
```

If you change `codemode_test.py`, also do one cheap live run:

```bash
python codemode_test.py --model haiku --tasks T2 --repeats 1
```
