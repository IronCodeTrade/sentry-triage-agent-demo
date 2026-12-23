"""Extra v1 runs to measure how often the empty-result retry loop happens."""
import json, sys
from triage_agent import telemetry
from triage_agent.agent import run
from triage_agent.report import load, summarize
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
for v in sys.argv[2:] or ["v1"]:
    p = f"traces/extra-{v}.jsonl"
    open(p, "w").close()
    telemetry.init(local_path=p, release=f"triage-agent@{v}")
    for _ in range(N):
        run(v)
    rows = [summarize(t) for t in load(p)]
    json.dump(rows, open(f"results/extra-{v}.json", "w"), indent=2)
    print(v, [(r["tool_calls"], r["total_tokens"], r["duration_s"]) for r in rows])
