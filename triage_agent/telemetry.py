"""Sentry setup. Real DSN -> traces go to Sentry. No DSN -> traces are captured
locally (traces/*.jsonl) with the very same SDK, so tests and offline runs work."""
from __future__ import annotations
import json, os, pathlib
import sentry_sdk
from sentry_sdk.transport import Transport
from sentry_sdk.integrations.openai import OpenAIIntegration


class LocalCaptureTransport(Transport):
    def __init__(self, options=None, path: str | None = None):
        super().__init__(options)
        self.path = pathlib.Path(path or "traces/local-traces.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.events: list[dict] = []

    def capture_envelope(self, envelope):
        # sentry-sdk >= 2.4x sends gen_ai.* spans as separate "span" (v2) items
        # next to the transaction, so we merge them back into one trace record.
        txs, extra = [], []
        for item in envelope.items:
            if item.type == "transaction":
                txs.append(item.payload.json)
            elif item.type == "span":
                for s in (item.payload.json or {}).get("items", []):
                    attrs = {k: v.get("value") for k, v in s.get("attributes", {}).items()}
                    extra.append({"op": attrs.get("sentry.op"), "description": s.get("name"), "status": s.get("status"),
                                  "trace_id": s.get("trace_id"), "span_id": s.get("span_id"),
                                  "parent_span_id": s.get("parent_span_id"), "start_timestamp": s.get("start_timestamp"),
                                  "timestamp": s.get("end_timestamp"), "data": attrs})
        for ev in txs:
            tid = ev.get("contexts", {}).get("trace", {}).get("trace_id")
            ev.setdefault("spans", []).extend(s for s in extra if s["trace_id"] == tid)
            self.events.append(ev)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(ev, default=str) + "\n")


def init(local_path: str | None = None, release: str | None = None) -> LocalCaptureTransport | None:
    dsn = os.environ.get("SENTRY_DSN")
    common = dict(traces_sample_rate=1.0, send_default_pii=True,  # include prompts/outputs in AI spans
                  integrations=[OpenAIIntegration()], release=release, environment=os.environ.get("SENTRY_ENV", "demo"))
    if dsn:
        sentry_sdk.init(dsn=dsn, **common)
        return None
    t = LocalCaptureTransport(path=local_path)
    sentry_sdk.init(dsn="https://public@localhost/0", transport=t, **common)
    return t
