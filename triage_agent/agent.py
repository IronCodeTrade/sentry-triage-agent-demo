"""A small tool-calling incident triage agent, instrumented with Sentry Agent Tracing.

Model calls are traced automatically by sentry_sdk's OpenAIIntegration (gen_ai.chat spans
with tokens). The agent run and every tool call get manual gen_ai.invoke_agent /
gen_ai.execute_tool spans, following Sentry's AI agent span conventions.
"""
from __future__ import annotations
import json, os, time, uuid
import sentry_sdk
from .tools import TOOLSETS, tool_schemas

SYSTEM = ("You are an on-call SRE triage agent. Find the root cause of the incident using the tools, "
          "then answer with: ROOT CAUSE, EVIDENCE, FIX. Be concise.")
QUESTION = "checkout-api has been returning HTTP 502 since this morning (2026-12-22). What is the root cause and what should we do?"
DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "openai/gpt-oss-120b")


def make_client():
    from openai import OpenAI
    return OpenAI(base_url=os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1"),
                  api_key=os.environ["OPENROUTER_API_KEY"])


def run(version: str = "v2", client=None, model: str = DEFAULT_MODEL, max_steps: int = 8,
        question: str = QUESTION) -> dict:
    client = client or make_client()
    tools = TOOLSETS[version]
    schemas = tool_schemas(version)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    cache: dict[str, str] = {}
    stats = {"version": version, "model": model, "steps": 0, "tool_calls": [], "errors": 0,
             "duplicate_calls": 0, "answer": None, "conversation_id": str(uuid.uuid4())}
    steps = max_steps if version == "v2" else 25
    t0 = time.perf_counter()
    with sentry_sdk.start_transaction(op="gen_ai.invoke_agent", name=f"invoke_agent triage-{version}") as tx, \
            sentry_sdk.start_span(op="gen_ai.invoke_agent", name=f"invoke_agent triage-{version}") as agent_span:
        for sp in (tx, agent_span):
            sp.set_data("gen_ai.operation.name", "invoke_agent")
            sp.set_data("gen_ai.agent.name", f"triage-{version}")
            sp.set_data("gen_ai.request.model", model)
            sp.set_data("gen_ai.conversation.id", stats["conversation_id"])
        tx.set_tag("agent.version", version)
        for _ in range(steps):
            stats["steps"] += 1
            resp = client.chat.completions.create(model=model, messages=messages, tools=schemas, temperature=0)
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            messages.append({"role": "assistant", "content": msg.content or "",
                             **({"tool_calls": [c.model_dump() if hasattr(c, "model_dump") else c for c in calls]} if calls else {})})
            if not calls:
                stats["answer"] = msg.content
                break
            for c in calls:
                name, raw = c.function.name, c.function.arguments or "{}"
                key = f"{name}:{raw}"
                with sentry_sdk.start_span(op="gen_ai.execute_tool", name=f"execute_tool {name}") as ts:
                    ts.set_data("gen_ai.operation.name", "execute_tool")
                    ts.set_data("gen_ai.tool.name", name)
                    ts.set_data("gen_ai.tool.type", "function")
                    ts.set_data("gen_ai.tool.input", raw)
                    dup = key in cache
                    ts.set_data("tool.duplicate", dup)
                    if dup:
                        stats["duplicate_calls"] += 1
                    try:
                        if version == "v2" and dup:
                            out = cache[key]
                            ts.set_data("tool.cache_hit", True)
                        else:
                            out = tools[name](**json.loads(raw))
                        ts.set_status("ok")
                    except Exception as e:  # noqa: BLE001 - surfaced to Sentry and to the model
                        stats["errors"] += 1
                        ts.set_status("internal_error")
                        sentry_sdk.capture_exception(e)
                        out = f"TOOL ERROR: {type(e).__name__}: {e}"
                    cache[key] = out
                    ts.set_data("gen_ai.tool.output", out[:2000])
                    ts.set_data("tool.output_chars", len(out))
                stats["tool_calls"].append({"name": name, "args": raw, "chars": len(out), "duplicate": dup})
                messages.append({"role": "tool", "tool_call_id": c.id, "content": out})
        agent_span.set_data("gen_ai.response.text", stats["answer"] or "")
    stats["latency_s"] = round(time.perf_counter() - t0, 2)
    sentry_sdk.flush()
    return stats
