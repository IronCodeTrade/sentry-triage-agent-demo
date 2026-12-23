# Triage Agent: Sentry Agent Tracing demo

A small tool-calling on-call SRE agent (open-weight model `openai/gpt-oss-120b` via an OpenAI-compatible API), traced with **Sentry Agent Tracing** (`gen_ai.invoke_agent`, `gen_ai.chat`, `gen_ai.execute_tool` spans with token usage).

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest -q                                # 8 tests, offline, scripted fake model
export SENTRY_DSN=...                     # from Sentry project settings (Client Keys)
export OPENROUTER_API_KEY=...             # or LLM_BASE_URL + key for any OpenAI-compatible endpoint
python run_demo.py v1 && python run_demo.py v2
python bench.py 5                         # benchmark, writes results/benchmark.json
```

Without `SENTRY_DSN` the SDK writes the same transactions and AI spans to `traces/*.jsonl` (local transport).
Then in Sentry: **Dashboards → AI Agents** (Overview, Models, Tools), **AI Spans** in a trace, **Conversations**.

- `triage_agent/agent.py` — agent loop + manual invoke_agent / execute_tool spans
- `triage_agent/tools.py` — v1 (naive) and v2 (after reading the traces) tools
- `triage_agent/fixtures.py` — seeded synthetic incident (deploy lowered DB pool 20 -> 5)
- `results/` — measured results (summary.json, benchmark.json, charts)

Requires `sentry-sdk>=2.40,<3`. MIT license.
