import json
from types import SimpleNamespace as NS
import pytest
from triage_agent import telemetry, tools
from triage_agent.agent import run
from triage_agent.report import summarize


class FakeClient:
    """Scripted OpenAI-compatible client: returns tool calls, then an answer."""
    def __init__(self, script):
        self.script = list(script)
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw):
        step = self.script.pop(0)
        calls = [NS(id=f"c{i}", type="function", function=NS(name=n, arguments=json.dumps(a)),
                    model_dump=lambda n=n, a=a, i=i: {"id": f"c{i}", "type": "function",
                                                       "function": {"name": n, "arguments": json.dumps(a)}})
                 for i, (n, a) in enumerate(step)] if isinstance(step, list) else None
        msg = NS(content=None if calls else step, tool_calls=calls)
        return NS(choices=[NS(message=msg)], usage=None)


SCRIPT = [[("search_logs", {"service": "checkout-api", "query": "error"})],
          [("search_logs", {"service": "checkout-api", "query": "error"}), ("get_runbook", {"name": "db-pool"})],
          [("list_deploys", {"service": "checkout-api"})],
          "ROOT CAUSE: DB_POOL_SIZE lowered to 5 in v2.14.0"]


@pytest.fixture(scope="module")
def transport(tmp_path_factory):
    return telemetry.init(local_path=str(tmp_path_factory.mktemp("t") / "t.jsonl"))


def test_v1_search_is_unbounded():
    out = tools.v1_search_logs("checkout-api", "error")
    assert out.count("\n") > 50  # hundreds of lines go straight into the prompt


def test_v2_search_is_compact_and_keeps_signal():
    data = json.loads(tools.v2_search_logs("checkout-api", "error"))
    assert data["total_matches"] > 50
    assert "QueuePool limit of size 5" in json.dumps(data)
    assert len(json.dumps(data)) < len(tools.v1_search_logs("checkout-api", "error")) / 10


def test_v1_runbook_raises_v2_recovers():
    with pytest.raises(KeyError):
        tools.v1_get_runbook("db-pool")
    assert "available" in tools.v2_get_runbook("db-pool")


def test_v2_empty_result_explains_itself():
    assert tools.v1_search_logs("checkout-api", "error|pool") == ""  # what the model saw in v1
    data = json.loads(tools.v2_search_logs("checkout-api", "error|pool"))
    assert data["total_matches"] == 0 and "not" not in data.get("x", "") and "regex" in data["hint"]


def test_v2_schema_lists_runbook_names():
    s = json.dumps(tools.tool_schemas("v2"))
    assert "db-pool-exhausted" in s and "limit" in s


@pytest.mark.parametrize("version,errors", [("v1", 1), ("v2", 0)])
def test_agent_emits_gen_ai_spans(transport, version, errors):
    before = len(transport.events)
    stats = run(version, client=FakeClient(SCRIPT), model="fake")
    assert stats["answer"].startswith("ROOT CAUSE")
    assert stats["errors"] == errors and stats["duplicate_calls"] == 1
    tx = transport.events[before]
    assert tx["contexts"]["trace"]["op"] == "gen_ai.invoke_agent"
    ops = [s["op"] for s in tx["spans"]]
    assert ops.count("gen_ai.execute_tool") == 4 and "gen_ai.invoke_agent" in ops
    tool_spans = [s for s in tx["spans"] if s["op"] == "gen_ai.execute_tool"]
    assert all(s["data"]["gen_ai.tool.name"] for s in tool_spans)
    assert sum(1 for s in tool_spans if s["data"]["tool.duplicate"]) == 1
    summ = summarize(tx)
    assert summ["tool_calls"] == 4 and summ["duplicate_tool_calls"] == 1 and summ["tool_errors"] == errors


def test_v2_duplicate_served_from_cache(transport):
    before = len(transport.events)
    run("v2", client=FakeClient(SCRIPT), model="fake")
    spans = [s for s in transport.events[before]["spans"] if s["op"] == "gen_ai.execute_tool"]
    assert any(s["data"].get("tool.cache_hit") for s in spans)
