"""Summarise captured transactions (latency, tokens, tool calls) from traces/*.jsonl."""
from __future__ import annotations
import json, sys
from datetime import datetime


def _ts(v):
    return v if isinstance(v, (int, float)) else datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()


def summarize(tx: dict) -> dict:
    spans = tx.get("spans", [])
    chat = [s for s in spans if str(s.get("op", "")).startswith("gen_ai.chat")]
    tools = [s for s in spans if s.get("op") == "gen_ai.execute_tool"]
    def tok(s, k):
        d = s.get("data", {})
        return int(d.get(k) or 0)
    return {
        "name": tx.get("transaction"),
        "duration_s": round(_ts(tx["timestamp"]) - _ts(tx["start_timestamp"]), 2),
        "llm_calls": len(chat),
        "input_tokens": sum(tok(s, "gen_ai.usage.input_tokens") for s in chat),
        "output_tokens": sum(tok(s, "gen_ai.usage.output_tokens") for s in chat),
        "total_tokens": sum(tok(s, "gen_ai.usage.total_tokens") for s in chat),
        "max_input_tokens_single_call": max([tok(s, "gen_ai.usage.input_tokens") for s in chat] or [0]),
        "tool_calls": len(tools),
        "tool_errors": sum(1 for s in tools if s.get("status") not in (None, "ok")),
        "duplicate_tool_calls": sum(1 for s in tools if s.get("data", {}).get("tool.duplicate")),
        "largest_tool_output_chars": max([int(s.get("data", {}).get("tool.output_chars") or 0) for s in tools] or [0]),
    }


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


if __name__ == "__main__":
    for tx in load(sys.argv[1]):
        print(json.dumps(summarize(tx), indent=2))
