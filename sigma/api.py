from urllib.parse import urlparse
import asyncio
import hashlib
import json
import uuid
import os
import hmac
import re

from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import store
from .engine import contract, run
from .mcp import Client, MCPError, discover, validate_endpoint_url
from .providers import make

app = FastAPI(title="Sigma", description="Model-independent mediation runtime", version="0.3.0")
_BOOTSTRAP_TASK = None


def auth_mode():
    """Return the effective API access mode without ever exposing credentials."""
    if os.getenv("SIGMA_ACCESS_TOKEN"):
        return "protected"
    if os.getenv("SIGMA_BUILDER_API_KEY") or os.getenv("SIGMA_REVIEWER_API_KEY") or os.getenv("SIGMA_MODEL_API_KEY"):
        return "misconfigured"
    if any(name.startswith("SIGMA_MCP_") and value for name, value in os.environ.items()):
        return "misconfigured"
    return "open_demo"


@app.middleware("http")
async def protect_api(request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        mode = auth_mode()
        if mode == "protected":
            expected = os.environ["SIGMA_ACCESS_TOKEN"]
            supplied = request.headers.get("x-sigma-token", "")
            if not hmac.compare_digest(expected, supplied):
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "Enter the Sigma preview access code."}, status_code=401)
        elif mode == "misconfigured":
            from fastapi.responses import JSONResponse
            return JSONResponse(
                {"detail": "Sigma has server-side model or MCP credentials but no SIGMA_ACCESS_TOKEN. Configure an access token before enabling those credentials."},
                status_code=503,
            )
        elif mode == "open_demo":
            # A credential-free public preview may simulate tasks and expose
            # status, but must not become an unauthenticated MCP proxy or
            # allow provider/endpoint configuration changes.
            safe_demo_request = (
                request.method == "GET"
                or (request.method == "POST" and request.url.path == "/api/tasks")
            )
            if not safe_demo_request:
                from fastapi.responses import JSONResponse
                return JSONResponse(
                    {"detail": "This public preview is in demo mode. Configure SIGMA_ACCESS_TOKEN before changing agents, connecting MCP servers, or invoking tools."},
                    status_code=403,
                )
    return await call_next(request)


store.init()
app.mount("/static", StaticFiles(directory="sigma/static"), name="static")


def _connect_builtin_endpoint(endpoint):
    try:
        result = discover(endpoint)
        tools = [
            {
                "name": tool.get("name", ""),
                "description": tool.get("description", ""),
                "inputSchema": tool.get("inputSchema", {"type": "object", "properties": {}}),
                "annotations": tool.get("annotations", {}),
            }
            for tool in result.get("tools", [])
        ]
        if not tools:
            raise RuntimeError("MCP server completed initialization but published no tools")
        store.update_endpoint_check(endpoint["id"], "Connected", result.get("server_info", {}), tools)
        print(f"[sigma] MCP {endpoint['name']}: Connected · {len(tools)} tools")
    except Exception as exc:
        store.update_endpoint_check(endpoint["id"], "Unavailable", {}, [])
        print(f"[sigma] MCP {endpoint['name']}: Unavailable · {str(exc)[:180]}")


async def _bootstrap_builtin_endpoints():
    endpoints = [ep for ep in store.endpoints() if ep.get("builtin") and ep.get("enabled")]
    await asyncio.gather(*(asyncio.to_thread(_connect_builtin_endpoint, ep) for ep in endpoints))


@app.on_event("startup")
async def connect_default_endpoints():
    global _BOOTSTRAP_TASK
    # Public, keyless MCP integrations connect automatically. The UI reads
    # their real handshake status; no manual "Check" action is required.
    _BOOTSTRAP_TASK = asyncio.create_task(_bootstrap_builtin_endpoints())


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
    roles: list[str] = Field(default_factory=lambda: ["builder", "reviewer"])
    enabled: bool = True


class MCPToolCall(BaseModel):
    endpoint_id: str = Field(min_length=1, max_length=100)
    tool_name: str = Field(min_length=1, max_length=200)
    arguments: dict = Field(default_factory=dict)
    approved: bool = False


class Agent(BaseModel):
    provider: str = "test"
    model: str = ""
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = ""


@app.get("/", response_class=HTMLResponse)
def home():
    with open("sigma/static/index.html", encoding="utf8") as file:
        return file.read()


@app.get("/api/health")
def health():
    mode = auth_mode()
    return {
        "ok": True,
        "name": "Sigma",
        "is_model": False,
        "version": "0.3.0",
        "auth_mode": mode,
        "auth_required": mode == "protected",
        "auth_setup_required": mode == "misconfigured",
    }


@app.get("/api/agents")
def agents():
    result = {}
    for role in ("builder", "reviewer"):
        config = store.get_agent(role) or {"role": role, "provider": "test"}
        key_env = config.get("api_key_env") or ""
        key_ready = (bool(os.getenv(key_env)) if key_env else False) or bool(os.getenv("SIGMA_MODEL_API_KEY"))
        result[role] = {**config, "key_configured": key_ready, "shared_key_configured": bool(os.getenv("SIGMA_MODEL_API_KEY"))}
    return result


@app.put("/api/agents/{role}")
def set_agent(role: str, config: Agent):
    if role not in ("builder", "reviewer"):
        raise HTTPException(404, "Unknown role")
    if config.provider not in ("test", "openai_compatible"):
        raise HTTPException(400, "Unsupported adapter")
    if config.provider == "openai_compatible":
        if not config.model:
            raise HTTPException(400, "A model identifier is required")
        if config.api_key_env not in ("SIGMA_" + role.upper() + "_API_KEY", "SIGMA_MODEL_API_KEY"):
            raise HTTPException(400, "Use SIGMA_MODEL_API_KEY (shared) or the dedicated SIGMA_" + role.upper() + "_API_KEY server variable")
        try:
            validate_endpoint_url(config.base_url)
        except MCPError as exc:
            raise HTTPException(400, "Model API base URL rejected: " + str(exc)) from exc
    return store.put_agent(role, {"role": role, **config.model_dump()})


@app.post("/api/agents/{role}/check")
def check_agent(role: str):
    if role not in ("builder", "reviewer"):
        raise HTTPException(404, "Unknown role")
    config = store.get_agent(role)
    if not config:
        raise HTTPException(404, "Agent configuration not found")
    try:
        provider = make(config)
        result = provider.complete(role, [
            {"role": "system", "content": "You are checking a provider connection. Reply with exactly SIGMA_CONNECTED and nothing else."},
            {"role": "user", "content": "Connection check."},
        ])
        response = (result.get("content") or "").strip()
        if not response:
            raise RuntimeError("Provider returned an empty response")
        demo = config.get("provider", "test") == "test"
        return {
            "ok": True,
            "role": role,
            "provider": config.get("provider", "test"),
            "model": config.get("model") or ("Deterministic demo adapter" if demo else "Configured model"),
            "demo": demo,
            "message": "Demo adapter is responding; this is not an AI connection." if demo else "Model provider returned a response.",
        }
    except Exception as exc:
        raise HTTPException(502, "Provider check failed: " + str(exc)[:300]) from exc


@app.get("/api/mcp/endpoints")
def list_endpoints():
    return store.endpoints()


@app.post("/api/mcp/endpoints")
def add_endpoint(config: Endpoint):
    if config.auth_env and not re.fullmatch(r"SIGMA_MCP_[A-Z0-9_]{1,80}", config.auth_env):
        raise HTTPException(400, "MCP credentials must use a SIGMA_MCP_* environment variable")
    try:
        validate_endpoint_url(config.url)
    except MCPError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not config.roles or any(role not in ("builder", "reviewer") for role in config.roles):
        raise HTTPException(400, "Roles must be builder and/or reviewer")
    return store.put_endpoint(config.model_dump())


@app.post("/api/mcp/endpoints/{eid}/discover")
def discover_endpoint(eid: str):
    endpoint = store.get_endpoint(eid)
    if not endpoint:
        raise HTTPException(404, "Endpoint not found")
    try:
        result = discover(endpoint)
        tools = [{"name": tool.get("name", ""), "description": tool.get("description", ""), "inputSchema": tool.get("inputSchema", {"type": "object", "properties": {}}), "annotations": tool.get("annotations", {})} for tool in result.get("tools", [])]
        return store.update_endpoint_check(eid, "Connected", result.get("server_info", {}), tools)
    except Exception as exc:
        store.update_endpoint_check(eid, "Unavailable", {}, [])
        raise HTTPException(502, "Handshake failed: " + str(exc)[:300]) from exc


@app.get("/api/mcp/audit")
def mcp_audit():
    return store.list_mcp_events(100)


@app.post("/api/mcp/call")
def call_mcp_tool(request: MCPToolCall):
    if not request.approved:
        raise HTTPException(400, "Explicit human approval is required before invoking an MCP tool")
    endpoint = store.get_endpoint(request.endpoint_id)
    if not endpoint or not endpoint["enabled"]:
        raise HTTPException(404, "Enabled MCP endpoint not found")
    try:
        client = Client(endpoint)
        handshake = client.initialize()
        available = client.tools()
        if not any(tool.get("name") == request.tool_name for tool in available):
            raise HTTPException(404, "Tool is not currently published by this MCP server")
        result = client.call(request.tool_name, request.arguments)
        audit_id = "mcp:" + store.stamp() + ":" + request.endpoint_id
        store.event(audit_id, "MCP_MANUAL_TOOL_CALL", {
            "endpoint_id": endpoint["id"],
            "endpoint": endpoint["name"],
            "operator": endpoint["operator"],
            "server": handshake.get("serverInfo", {}),
            "tool": request.tool_name,
            "arguments": request.arguments,
            "result": result,
            "approved": True,
        })
        return {"ok": not bool(result.get("isError", False)), "endpoint": endpoint["name"], "server": handshake.get("serverInfo", {}),
                "tool": request.tool_name, "result": result, "audit_id": audit_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "MCP tool invocation failed: " + str(exc)[:400]) from exc


@app.delete("/api/mcp/endpoints/{eid}")
def delete_endpoint(eid: str):
    if not store.delete_endpoint(eid):
        raise HTTPException(404, "Endpoint not found")
    return {"deleted": True}


def execute_local_task(task_id, config, contract_data):
    run(config.intent, config.constraints, config.acceptance_criteria,
        config.max_handoffs, config.max_rounds, task_id=task_id, contract_data=contract_data)


@app.post("/api/tasks")
def create_task(config: Task, request: Request, background_tasks: BackgroundTasks):
    if os.getenv("SIGMA_DATABASE_URL"):
        contract_data = contract(config.intent, config.constraints, config.acceptance_criteria, config.max_handoffs, config.max_rounds)
        canonical = json.dumps(config.model_dump(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        key = request.headers.get("idempotency-key")
        if key and (len(key) > 200 or not key.strip()):
            raise HTTPException(400, "Idempotency-Key must be 1-200 nonblank characters")
        result = store.enqueue_task(str(uuid.uuid4()), config.intent, contract_data, digest, key)
        if result.get("conflict"):
            raise HTTPException(409, "Idempotency-Key was already used for a different task request")
        return JSONResponse(result, status_code=202 if result["status"] == "QUEUED" else 200)
    contract_data = contract(config.intent, config.constraints, config.acceptance_criteria, config.max_handoffs, config.max_rounds)
    task_id = str(uuid.uuid4())
    store.queue_local_task(task_id, config.intent, contract_data)
    background_tasks.add_task(execute_local_task, task_id, config, contract_data)
    return JSONResponse({"task_id": task_id, "status": "QUEUED"}, status_code=202)


@app.get("/api/tasks")
def tasks():
    return store.list_tasks()


@app.get("/api/tasks/{tid}")
def task(tid: str):
    result = store.get_task(tid)
    if not result:
        raise HTTPException(404, "Task not found")
    return result
