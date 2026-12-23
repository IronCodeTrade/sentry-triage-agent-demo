"""Benchmark: N runs of v1 and v2, real model calls, traces captured locally (or sent to Sentry)."""
import json, statistics as st, sys, urllib.request, os
from triage_agent import telemetry
from triage_agent.agent import run, DEFAULT_MODEL
from triage_agent.report import load, summarize

N = int(sys.argv[1]) if len(sys.argv) > 1 else 5


def pricing(model):
    try:
        with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=20) as r:
            for m in json.load(r)["data"]:
                if m["id"] == model:
                    return float(m["pricing"]["prompt"]), float(m["pricing"]["completion"])
    except Exception:
        pass
    return None


if __name__ == "__main__":
    os.makedirs("results", exist_ok=True)
    path = "traces/bench.jsonl"
    if os.path.exists(path):
        os.remove(path)
    t = telemetry.init(local_path=path, release="triage-agent@bench")
    answers = []
    for v in ("v1", "v2"):
        for i in range(N):
            s = run(v)
            answers.append({"version": v, "run": i + 1, "correct": "pool" in (s["answer"] or "").lower(), "steps": s["steps"]})
    rows = [summarize(tx) for tx in load(path)]
    price = pricing(DEFAULT_MODEL)
    out = {"model": DEFAULT_MODEL, "runs_per_version": N, "price_per_token": price, "per_version": {}}
    for v in ("v1", "v2"):
        rs = [r for r in rows if r["name"].endswith(v)]
        agg = {k: round(st.mean(r[k] for r in rs), 1) for k in rs[0] if k != "name"}
        agg["median_duration_s"] = round(st.median(r["duration_s"] for r in rs), 2)
        agg["root_cause_found"] = f"{sum(a['correct'] for a in answers if a['version']==v)}/{N}"
        if price:
            agg["mean_cost_usd"] = round(st.mean(r["input_tokens"] * price[0] + r["output_tokens"] * price[1] for r in rs), 6)
        out["per_version"][v] = agg
    out["runs"] = rows
    json.dump(out, open("results/benchmark.json", "w"), indent=2)
    print(json.dumps(out["per_version"], indent=2))
