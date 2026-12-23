"""Run the agent: python run_demo.py v1|v2  (set SENTRY_DSN to send traces to Sentry)."""
import json, sys
from triage_agent import telemetry
from triage_agent.agent import run

if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else "v2"
    out = sys.argv[2] if len(sys.argv) > 2 else f"traces/{version}.jsonl"
    telemetry.init(local_path=out, release=f"triage-agent@{version}")
    stats = run(version)
    print(json.dumps(stats, indent=2, ensure_ascii=False))
