"""Bounded, structured two-agent mediation."""
import json,time,uuid
from . import store
from .config import MAX_HANDOFFS,MAX_ROUNDS,TIMEOUT,MAX_TOOL_CALLS
from .mcp import assigned,Client
from .providers import make

BUILTIN_READ_ONLY_TOOLS = {
    "builtin-deepwiki": {"ask_wiki_question", "ask_question", "read_wiki_contents", "read_wiki_structure"},
    "builtin-ms-learn": {"microsoft_docs_search", "microsoft_docs_fetch", "microsoft_code_sample_search"},
    "builtin-openai-docs": {"search_openai_docs", "fetch_openai_doc"},
}


def is_safe_read_tool(endpoint, tool):
    annotations = tool.get("annotations") or {}
    if annotations.get("readOnlyHint") is True and annotations.get("destructiveHint") is not True:
        return True
    allowed = BUILTIN_READ_ONLY_TOOLS.get(endpoint.get("id"), set()) if endpoint.get("builtin") else set()
    return tool.get("name") in allowed
def contract(intent,constraints,criteria,hops,rounds):
    return {"intent":intent,"constraints":constraints or ["Do not expand scope beyond the original intent.","Do not claim unperformed work is complete."],"acceptance_criteria":criteria or ["Produce a concrete deliverable.","Evaluate the deliverable against the original intent and constraints."],"policy":{"max_handoffs":min(max(1,hops),MAX_HANDOFFS),"max_rounds":min(max(1,rounds),MAX_ROUNDS),"human_approval_required_for_external_side_effects":True}}
def call_agent(role,messages,discovered,task):
    cfg=store.get_agent(role) or {"provider":"test"};provider=make(cfg);specs=[];lookup={};unsafe_lookup=set()
    for item in discovered:
        if "tool" not in item:continue
        ep,t=item["endpoint"],item["tool"]
        fn=("mcp_"+ep["id"].replace("-","")[:8]+"_"+t["name"]).replace(".","_")
        if not is_safe_read_tool(ep, t):
            unsafe_lookup.add(fn)
            continue
        lookup[fn]=(ep,t["name"],t);specs.append({"type":"function","function":{"name":fn,"description":(t.get("description") or "")[:900],"parameters":t.get("inputSchema") or {"type":"object","properties":{}}}})
    count=0
    while True:
        res=provider.complete(role,messages,specs);calls=res.get("tool_calls") or []
        if not calls:return res.get("content","")
        messages.append({"role":"assistant","content":res.get("content") or "","tool_calls":calls})
        for item in calls:
            count+=1
            if count>MAX_TOOL_CALLS:raise RuntimeError("Agent exceeded MCP tool-call budget")
            fn=item.get("function",{});name=fn.get("name")
            if name not in lookup:
                if name in unsafe_lookup:raise RuntimeError("MCP tool requires explicit human approval; only read-only tools are available to autonomous agents")
                raise RuntimeError("Agent requested an unassigned MCP tool")
            ep,remote,tool=lookup[name]
            if not is_safe_read_tool(ep, tool):
                raise RuntimeError("MCP tool requires explicit human approval; only tools explicitly annotated read-only are available to autonomous agents")
            args=json.loads(fn.get("arguments") or "{}")
            store.event(task,"MCP_TOOL_CALL",{"role":role,"endpoint":ep["name"],"tool":remote,"arguments":args})
            c=Client(ep);c.initialize();result=c.call(remote,args)
            messages.append({"role":"tool","tool_call_id":item.get("id"),"content":json.dumps(result,ensure_ascii=False)[:10000]})
def run(intent,constraints=None,criteria=None,hops=4,rounds=3,task_id=None,contract_data=None):
    tid=task_id or str(uuid.uuid4())
    ct=contract_data or contract(intent,constraints,criteria,hops,rounds)
    if task_id is not None:
        store.update_task(tid,"RUNNING",None)
        store.event(tid,"RUNNING",{"stage":"Builder preparing the task contract"})
    if task_id is None:
        store.save_task(tid,intent,ct);store.event(tid,"INTAKE",{"contract":ct})
    start=time.monotonic();used=0;artifacts=[];reviews=[]
    try:
        # The deterministic test adapter is fully offline; only real model
        # adapters are given remote MCP connections and trigger live handshakes.
        bc=store.get_agent("builder") or {"provider":"test"}
        rc=store.get_agent("reviewer") or {"provider":"test"}
        eps=store.endpoints()
        bt=assigned("builder",eps) if bc.get("provider")!="test" else []
        rt=assigned("reviewer",eps) if rc.get("provider")!="test" else []
        for n in range(1,ct["policy"]["max_rounds"]+1):
            if time.monotonic()-start>TIMEOUT:raise TimeoutError("Task deadline exceeded")
            if n>1:
                if used>=ct["policy"]["max_handoffs"]:break
                used+=1;store.event(tid,"HANDOFF",{"from":"reviewer","to":"builder","count":used,"round":n})
            bm=[{"role":"system","content":"You are Sigma's Builder agent, not the human-facing interface. Follow the contract exactly; no scope expansion, follow-up questions or unsolicited suggestions. Return JSON: status ARTIFACT_READY with artifact and summary, or status BLOCKED."},{"role":"user","content":json.dumps({"contract":ct,"prior_review":reviews[-1] if reviews else None})}]
            store.event(tid,"BUILDER_STARTED",{"round":n,"stage":"Builder is producing the deliverable"})
            raw=call_agent("builder",bm,bt,tid)
            try:b=json.loads(raw)
            except ValueError:b={"status":"BLOCKED","summary":"Builder output did not satisfy the JSON contract."}
            store.event(tid,"ARTIFACT",{"round":n,"result":b})
            if b.get("status")!="ARTIFACT_READY" or not b.get("artifact"):
                out={"status":"BLOCKED","reason":b.get("summary","No valid artifact"),"handoffs":used,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"BLOCKED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
            artifact=b["artifact"];artifacts.append(artifact)
            rm=[{"role":"system","content":"You are Sigma's independent Reviewer. Do not modify the artifact. Check only original acceptance criteria and constraints. Do not expand scope or ask the human questions. Return JSON status VERIFIED with decision PASS, REVISION_REQUIRED, or BLOCKED; include findings and summary. Never claim tests ran unless you ran them."},{"role":"user","content":json.dumps({"contract":ct,"artifact":artifact})}]
            store.event(tid,"REVIEW_STARTED",{"round":n,"stage":"Independent Reviewer is checking the deliverable"})
            raw=call_agent("reviewer",rm,rt,tid)
            try:r=json.loads(raw)
            except ValueError:r={"status":"BLOCKED","decision":"INVALID_REVIEW","findings":["Reviewer output was not valid JSON"],"summary":"Review contract rejected"}
            reviews.append(r);store.event(tid,"REVIEW",{"round":n,"result":r})
            if r.get("status")=="VERIFIED" and r.get("decision")=="PASS":
                out={"status":"COMPLETED","closure":"ACCEPTED","artifact":artifact,"review":r,"handoffs":used,"rounds":n,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"COMPLETED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
            if r.get("status")=="BLOCKED":
                out={"status":"BLOCKED","reason":r.get("summary","Reviewer blocked task"),"artifact":artifact,"review":r,"handoffs":used,"rounds":n,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"BLOCKED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
            if used>=ct["policy"]["max_handoffs"] or n>=ct["policy"]["max_rounds"]:
                out={"status":"REJECTED","closure":"LIMIT_REACHED","artifact":artifact,"review":r,"handoffs":used,"rounds":n,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"REJECTED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
        out={"status":"REJECTED","closure":"LIMIT_REACHED","handoffs":used,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"REJECTED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
    except Exception as e:
        out={"status":"BLOCKED","reason":str(e),"handoffs":used,"artifacts":artifacts,"reviews":reviews};store.update_task(tid,"BLOCKED",out);store.event(tid,"CLOSED",out);return {"task_id":tid,**out}
