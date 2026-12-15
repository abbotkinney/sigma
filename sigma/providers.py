"""Replaceable model adapters. Sigma itself is not a model."""
import json, os, requests
from .mcp import validate_endpoint_url
class TestProvider:
    def complete(self,role,messages,tools=None):
        latest=messages[-1].get("content","")
        if role=="builder":
            return {"content":json.dumps({"status":"ARTIFACT_READY","artifact":{"kind":"text","content":"Sigma test artifact.\nTask received:\n"+str(latest)[:2500]},"summary":"Test artifact created by the replaceable test agent."}),"tool_calls":[]}
        return {"content":json.dumps({"status":"VERIFIED","decision":"PASS","findings":[],"summary":"Test reviewer accepted the test artifact. This validates mediation plumbing, not external implementation correctness."}),"tool_calls":[]}
class OpenAICompatible:
    def __init__(self,c):self.c=c
    def complete(self,role,messages,tools=None):
        env=self.c.get("api_key_env","");key=(os.getenv(env) if env else None) or os.getenv("SIGMA_MODEL_API_KEY")
        if not key:raise RuntimeError("Provider key environment variable is not configured: "+str(env))
        body={"model":self.c.get("model"),"messages":messages,"temperature":0.1}
        if tools:body["tools"]=tools;body["tool_choice"]="auto"
        base=self.c.get("base_url","").rstrip("/")
        validate_endpoint_url(base)
        session=requests.Session();session.trust_env=False
        r=session.post(base+"/chat/completions",headers={"Authorization":"Bearer "+key},json=body,timeout=90,allow_redirects=False)
        if 300 <= r.status_code < 400:raise RuntimeError("Model provider redirects are blocked for safety")
        if r.status_code>=400:raise RuntimeError("Model provider HTTP "+str(r.status_code)+": "+r.text[:400])
        m=r.json()["choices"][0]["message"]
        return {"content":m.get("content") or "","tool_calls":m.get("tool_calls") or []}
def make(c):
    if c.get("provider","test")=="test":return TestProvider()
    if c.get("provider")=="openai_compatible":return OpenAICompatible(c)
    raise RuntimeError("Unknown provider adapter")
