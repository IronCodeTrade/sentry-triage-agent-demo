import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
def ts(v): return v if isinstance(v,(int,float)) else datetime.fromisoformat(str(v).replace("Z","+00:00")).timestamp()
d=json.load(open("results/benchmark.json"))
runs=d["runs"]; v1=[r for r in runs if r["name"].endswith("v1")]; v2=[r for r in runs if r["name"].endswith("v2")]
fig,ax=plt.subplots(1,2,figsize=(12,4.5),dpi=130)
x=range(1,len(v1)+1)
ax[0].bar([i-0.2 for i in x],[r["total_tokens"] for r in v1],0.4,label="v1 (raw log dump)",color="#e1567c")
ax[0].bar([i+0.2 for i in x],[r["total_tokens"] for r in v2],0.4,label="v2 (aggregated tool output)",color="#6c5fc7")
ax[0].set_title("Total tokens per agent run (gpt-oss-120b, 5 runs each)"); ax[0].set_xlabel("run"); ax[0].legend()
ax[1].bar([i-0.2 for i in x],[r["tool_calls"] for r in v1],0.4,color="#e1567c",label="v1")
ax[1].bar([i+0.2 for i in x],[r["tool_calls"] for r in v2],0.4,color="#6c5fc7",label="v2")
ax[1].set_title("Tool calls per run"); ax[1].set_xlabel("run"); ax[1].legend()
plt.tight_layout(); plt.savefig("results/tokens-and-tool-calls.png")
# waterfall of the worst v1 run (local capture)
txs=[json.loads(l) for f in ("traces/bench.jsonl","traces/extra-v1.jsonl") for l in open(f)]
worst=max([t for t in txs if t["transaction"].endswith("v1")],key=lambda t:len(t["spans"]))
t0=ts(worst["start_timestamp"]); sp=[s for s in worst["spans"] if s["op"] and s["op"].startswith("gen_ai")]
sp.sort(key=lambda s:ts(s["start_timestamp"]))
fig,ax=plt.subplots(figsize=(12,0.45*len(sp)+1.2),dpi=130)
for i,s in enumerate(sp):
    a=ts(s["start_timestamp"])-t0; b=ts(s["timestamp"])-t0; dd=s["data"]
    lab=s["op"].replace("gen_ai.","")+(" "+dd.get("gen_ai.tool.name","") if dd.get("gen_ai.tool.name") else "")
    if dd.get("gen_ai.usage.input_tokens"): lab+=f"  in={dd['gen_ai.usage.input_tokens']} out={dd['gen_ai.usage.output_tokens']}"
    if dd.get("gen_ai.tool.input"): lab+="  "+str(dd["gen_ai.tool.input"])[:60]
    ax.barh(i,max(b-a,0.05),left=a,color={"gen_ai.chat":"#6c5fc7","gen_ai.execute_tool":"#f1b71c"}.get(s["op"],"#e1567c"))
    ax.text(a+max(b-a,0.05)+0.1,i,lab,va="center",fontsize=7)
ax.invert_yaxis(); ax.set_yticks([]); ax.set_xlabel("seconds since agent start"); ax.set_xlim(0,(ts(worst["timestamp"])-t0)*1.6)
ax.set_title("Worst v1 run: search_logs returns '' and the agent retries (local capture of the same spans sent to Sentry)")
plt.tight_layout(); plt.savefig("results/v1-worst-run-waterfall.png")
print("ok", len(sp))
