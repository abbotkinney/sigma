from urllib.parse import urlparse
import os, hmac
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import store
from .engine import run
from .mcp import discover

app = FastAPI(title="Sigma", description="Model-independent mediation runtime", version="0.1.0")

@app.middleware("http")
async def protect_api(request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        expected = os.getenv("SIGMA_ACCESS_TOKEN", "")
        supplied = request.headers.get("x-sigma-token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail":"Enter the Sigma preview access code."}, status_code=401)
    return await call_next(request)

store.init()
app.mount("/static", StaticFiles(directory="sigma/static"), name="static")

class Task(BaseModel):
    intent: str = Field(min_length=3, max_length=12000)
    constraints: list[str] = Field(default_factory=list, max_length=30)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=30)
    max_handoffs: int = Field(default=4, ge=1, le=12)
    max_rounds: int = Field(default=3, ge=1, le=8)

class Endpoint(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=8, max_length=2048)
    auth_env: str | None = None
    operator: str = Field(default="Custom endpoint", max_length=120)
    description: str = Field(default="User-added MCP endpoint", max_length=500)
    category: str = Field(default="Custom", max_length=80)
    auth_mode: str = Field(default="User configured", max_length=100)
    roles: list[str] = Field(default_factory=lambda:["builder","reviewer"])
    enabled: bool = True

class Agent(BaseModel):
    provider: str = "test"
    model: str = ""
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = ""

@app.get("/", response_class=HTMLResponse)
def home():
    with open("sigma/static/index.html", encoding="utf8") as f:
        return f.read()

@app.get("/api/health")
def health():
    return {"ok":True,"name":"Sigma","is_model":False,"version":"0.1.0"}

@app.get("/api/agents")
def agents():
    return {r:store.get_agent(r) for r in ("builder","reviewer")}

@app.put("/api/agents/{role}")
def set_agent(role: str, x: Agent):
    if role not in ("builder","reviewer"):
        raise HTTPException(404, "Unknown role")
    if x.provider not in ("test","openai_compatible"):
        raise HTTPException(400, "Unsupported adapter")
    return store.put_agent(role, {"role":role,**x.model_dump()})

@app.get("/api/mcp/endpoints")
def list_endpoints():
    return store.endpoints()

@app.post("/api/mcp/endpoints")
def add_endpoint(x: Endpoint):
    p = urlparse(x.url)
    if p.scheme not in ("http","https") or not p.netloc:
        raise HTTPException(400, "MCP endpoint must be HTTP(S)")
    if p.scheme != "https" and p.hostname not in ("localhost","127.0.0.1"):
        raise HTTPException(400, "Remote MCP endpoints must use HTTPS")
    if not x.roles or any(r not in ("builder","reviewer") for r in x.roles):
        raise HTTPException(400, "Roles must be builder and/or reviewer")
    return store.put_endpoint(x.model_dump())

@app.post("/api/mcp/endpoints/{eid}/discover")
def discover_endpoint(eid: str):
    ep = store.get_endpoint(eid)
    if not ep:
        raise HTTPException(404, "Endpoint not found")
    try:
        result = discover(ep)
        tools = [{"name":t.get("name",""),"description":t.get("description","")} for t in result.get("tools",[])]
        return store.update_endpoint_check(eid, "Connected", result.get("server_info",{}), tools)
    except Exception as e:
        store.update_endpoint_check(eid, "Unavailable", {}, [])
        raise HTTPException(502, "Handshake failed: " + str(e)[:300])

@app.delete("/api/mcp/endpoints/{eid}")
def delete_endpoint(eid: str):
    if not store.delete_endpoint(eid):
        raise HTTPException(404, "Endpoint not found")
    return {"deleted":True}

@app.post("/api/tasks")
def create_task(x: Task):
    return run(x.intent,x.constraints,x.acceptance_criteria,x.max_handoffs,x.max_rounds)

@app.get("/api/tasks")
def tasks():
    return store.list_tasks()

@app.get("/api/tasks/{tid}")
def task(tid: str):
    x = store.get_task(tid)
    if not x:
        raise HTTPException(404, "Task not found")
    return x
