"""Combine benchmark + extra runs into results/summary.json (15 real runs per version)."""
import json, statistics as st
from triage_agent.report import load, summarize
out = {}
for v in ("v1", "v2"):
    txs = [t for t in load("traces/bench.jsonl") if t["transaction"].endswith(v)] + load(f"traces/extra-{v}.jsonl")
    rows = [summarize(t) for t in txs]
    empty = sum(1 for t in txs for s in t["spans"] if s["op"] == "gen_ai.execute_tool" and not s["data"].get("tool.output_chars"))
    d = sorted(r["duration_s"] for r in rows)
    out[v] = {"runs": len(rows), "mean_total_tokens": round(st.mean(r["total_tokens"] for r in rows)),
              "mean_input_tokens": round(st.mean(r["input_tokens"] for r in rows)),
              "max_input_tokens_single_llm_call": max(r["max_input_tokens_single_call"] for r in rows),
              "mean_llm_calls": round(st.mean(r["llm_calls"] for r in rows), 2),
              "mean_tool_calls": round(st.mean(r["tool_calls"] for r in rows), 2),
              "runs_with_extra_tool_calls": sum(r["tool_calls"] > 2 for r in rows),
              "tool_calls_with_empty_output": empty,
              "largest_tool_output_chars": max(r["largest_tool_output_chars"] for r in rows),
              "p50_duration_s": round(st.median(d), 2), "p90_duration_s": d[int(0.9 * (len(d) - 1))]}
json.dump(out, open("results/summary.json", "w"), indent=2)
print(json.dumps(out, indent=2))
