"""PostgreSQL implementation of Sigma's storage contract.

Connections are short-lived and process-independent. No worker state is kept here.
"""
import json, os, uuid
from datetime import datetime, timezone
import psycopg
from psycopg.rows import dict_row
from .config import agent_config
from .store import PUBLIC_ENDPOINTS

def _conn():
    url=os.getenv("SIGMA_DATABASE_URL","")
    if not url: raise RuntimeError("SIGMA_DATABASE_URL is required for PostgreSQL mode")
    return psycopg.connect(url, row_factory=dict_row)

def stamp(): return datetime.now(timezone.utc).isoformat()

def init():
    # Migration files are applied by deployment tooling; keep runtime initialization
    # limited to application-owned tables and idempotent starter data.
    with _conn() as d:
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_tasks(
          id TEXT PRIMARY KEY,intent TEXT NOT NULL,contract JSONB NOT NULL,status TEXT NOT NULL,
          result JSONB,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_events(
          id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,task_id TEXT NOT NULL,seq BIGINT NOT NULL,
          kind TEXT NOT NULL,payload JSONB NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          UNIQUE(task_id,seq))""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_endpoints(
          id TEXT PRIMARY KEY,name TEXT NOT NULL,url TEXT NOT NULL,auth_env TEXT,roles JSONB NOT NULL,
          enabled BOOLEAN NOT NULL,created_at TIMESTAMPTZ NOT NULL,operator TEXT NOT NULL,
          description TEXT NOT NULL,category TEXT NOT NULL,auth_mode TEXT NOT NULL,status TEXT NOT NULL,
          server_name TEXT NOT NULL DEFAULT '',server_version TEXT NOT NULL DEFAULT '',
          tools JSONB NOT NULL DEFAULT '[]',last_checked TIMESTAMPTZ,builtin BOOLEAN NOT NULL DEFAULT FALSE)""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_agents(
          role TEXT PRIMARY KEY,config JSONB NOT NULL,updated_at TIMESTAMPTZ NOT NULL)""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_idempotency(
          client_key TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES sigma_tasks(id),request_digest TEXT NOT NULL)""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_job_leases(
          task_id TEXT PRIMARY KEY REFERENCES sigma_tasks(id) ON DELETE CASCADE,worker_id TEXT NOT NULL,
          lease_token UUID NOT NULL,lease_until TIMESTAMPTZ NOT NULL,heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          attempt INTEGER NOT NULL DEFAULT 1)""")
        d.execute("""CREATE TABLE IF NOT EXISTS sigma_outbox(
          event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,topic TEXT NOT NULL,aggregate_id TEXT NOT NULL,
          payload JSONB NOT NULL,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          delivered_at TIMESTAMPTZ,attempts INTEGER NOT NULL DEFAULT 0,last_error TEXT)""")
        for role in ("builder","reviewer"):
            d.execute("INSERT INTO sigma_agents(role,config,updated_at) VALUES(%s,%s,%s) ON CONFLICT(role) DO NOTHING",
                      (role,json.dumps(agent_config(role)),stamp()))
        for ep in PUBLIC_ENDPOINTS:
            d.execute("""INSERT INTO sigma_endpoints(id,name,url,roles,enabled,created_at,operator,description,category,auth_mode,status)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Not checked') ON CONFLICT(id) DO NOTHING""",
              (ep["id"],ep["name"],ep["url"],json.dumps(ep["roles"]),True,stamp(),ep["operator"],ep["description"],ep["category"],ep["auth_mode"]))

def save_task(i,intent,contract):
    with _conn() as d:
        d.execute("""INSERT INTO sigma_tasks(id,intent,contract,status) VALUES(%s,%s,%s,'RUNNING')
          ON CONFLICT(id) DO UPDATE SET status='RUNNING',updated_at=now()""",(i,intent,json.dumps(contract)))
def update_task(i,status,result):
    with _conn() as d:d.execute("UPDATE sigma_tasks SET status=%s,result=%s,updated_at=now() WHERE id=%s",(status,json.dumps(result),i))
def event(i,kind,payload):
    with _conn() as d:
        d.execute("""INSERT INTO sigma_events(task_id,seq,kind,payload)
          SELECT %s,COALESCE(MAX(seq),0)+1,%s,%s FROM sigma_events WHERE task_id=%s""",(i,kind,json.dumps(payload,ensure_ascii=False),i))
def get_task(i):
    with _conn() as d:
        r=d.execute("SELECT id,intent,contract,status,result,created_at,updated_at FROM sigma_tasks WHERE id=%s",(i,)).fetchone()
        if not r:return None
        x=dict(r);x["contract"]=x["contract"];x["result"]=x["result"]
        x["events"]=[dict(e) for e in d.execute("SELECT id,task_id,seq,kind,payload,created_at AS created FROM sigma_events WHERE task_id=%s ORDER BY seq",(i,)).fetchall()]
        return x
def list_tasks():
    with _conn() as d:return [dict(x) for x in d.execute("SELECT id,intent,status,created_at AS created,updated_at AS updated FROM sigma_tasks ORDER BY created_at DESC LIMIT 50").fetchall()]
def _endpoint(r):
    x=dict(r);x["enabled"]=bool(x["enabled"]);x["builtin"]=bool(x["builtin"]);x["tools"]=x.pop("tools",[]) or [];return x
def put_endpoint(x):
    i=x.get("id") or str(uuid.uuid4())
    with _conn() as d:
        d.execute("""INSERT INTO sigma_endpoints(id,name,url,auth_env,roles,enabled,created_at,operator,description,category,auth_mode,status)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Not checked')
        ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name,url=EXCLUDED.url,auth_env=EXCLUDED.auth_env,roles=EXCLUDED.roles,
        enabled=EXCLUDED.enabled,operator=EXCLUDED.operator,description=EXCLUDED.description,category=EXCLUDED.category,auth_mode=EXCLUDED.auth_mode""",
        (i,x["name"],x["url"],x.get("auth_env"),json.dumps(x.get("roles",["builder"])),bool(x.get("enabled",True)),stamp(),x.get("operator","Custom endpoint"),x.get("description","User-added MCP endpoint"),x.get("category","Custom"),x.get("auth_mode","User configured")))
    return get_endpoint(i)
def get_endpoint(i):
    with _conn() as d:
        r=d.execute("SELECT * FROM sigma_endpoints WHERE id=%s",(i,)).fetchone();return _endpoint(r) if r else None
def endpoints():
    with _conn() as d:return [_endpoint(r) for r in d.execute("SELECT * FROM sigma_endpoints ORDER BY builtin DESC,created_at").fetchall()]
def update_endpoint_check(i,status,server_info=None,tools=None):
    si=server_info or {}
    with _conn() as d:d.execute("""UPDATE sigma_endpoints SET status=%s,server_name=%s,server_version=%s,tools=%s,last_checked=now() WHERE id=%s""",(status,si.get("name",""),si.get("version",""),json.dumps(tools or []),i))
    return get_endpoint(i)
def delete_endpoint(i):
    with _conn() as d:return d.execute("DELETE FROM sigma_endpoints WHERE id=%s",(i,)).rowcount>0
def get_agent(role):
    with _conn() as d:
        r=d.execute("SELECT config FROM sigma_agents WHERE role=%s",(role,)).fetchone();return r["config"] if r else None
def put_agent(role,c):
    with _conn() as d:d.execute("""INSERT INTO sigma_agents VALUES(%s,%s,%s) ON CONFLICT(role) DO UPDATE SET config=EXCLUDED.config,updated_at=EXCLUDED.updated_at""",(role,json.dumps(c),stamp()))
    return get_agent(role)
def list_mcp_events(limit=50):
    limit=min(max(int(limit),1),200)
    with _conn() as d:return [dict(x) for x in d.execute("SELECT task_id,seq,kind,payload,created_at AS created FROM sigma_events WHERE task_id LIKE 'mcp:%' ORDER BY id DESC LIMIT %s",(limit,)).fetchall()]
