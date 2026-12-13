"""Small MCP Streamable HTTP client; secrets are resolved server-side."""
import json, os, uuid, requests
from . import store
class MCPError(RuntimeError): pass
class Client:
    def __init__(self,ep):
        self.ep=ep;self.sid=None;self.headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
        if ep.get("auth_env"):
            token=os.getenv(ep["auth_env"])
            if not token:raise MCPError("Missing server credential environment variable: "+ep["auth_env"])
            self.headers["Authorization"]="Bearer "+token
    def post(self,method,params=None,notify=False):
        body={"jsonrpc":"2.0","method":method,"params":params or {}}
        if not notify:body["id"]=str(uuid.uuid4())
        h=dict(self.headers)
        if self.sid:h["Mcp-Session-Id"]=self.sid
        r=requests.post(self.ep["url"],json=body,headers=h,timeout=20)
        if r.status_code>=400:raise MCPError("MCP HTTP "+str(r.status_code)+": "+r.text[:250])
        self.sid=r.headers.get("Mcp-Session-Id",self.sid)
        if notify or r.status_code==202:return {}
        if "text/event-stream" in r.headers.get("content-type",""):
            payload=None
            for line in r.text.splitlines():
                if line.startswith("data:"):
                    try:payload=json.loads(line[5:].strip())
                    except ValueError:pass
            if payload is None:raise MCPError("No JSON-RPC result in MCP event stream")
        else:payload=r.json()
        if payload.get("error"):raise MCPError(payload["error"].get("message","MCP error"))
        return payload.get("result",{})
    def initialize(self):
        x=self.post("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"Sigma","version":"0.1.0"}})
        self.post("notifications/initialized",notify=True);return x
    def tools(self):return self.post("tools/list").get("tools",[])
    def call(self,name,args):return self.post("tools/call",{"name":name,"arguments":args})
def discover(ep):
    c=Client(ep);x=c.initialize()
    return {"server_info":x.get("serverInfo",{}),"protocol_version":x.get("protocolVersion"),"tools":c.tools()}
def assigned(role,eps):
    out=[]
    for ep in eps:
        if ep["enabled"] and role in ep["roles"]:
            try:
                c=Client(ep);handshake=c.initialize();tools=c.tools()
                ep=store.update_endpoint_check(ep["id"],"Connected",handshake.get("serverInfo",{}),[{"name":t.get("name",""),"description":t.get("description","")} for t in tools])
                for t in tools:out.append({"endpoint":ep,"tool":t})
            except Exception as e:
                store.update_endpoint_check(ep["id"],"Unavailable",{},[])
                out.append({"endpoint":ep,"error":str(e)})
    return out
