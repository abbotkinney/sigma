import json, os, sqlite3, threading, uuid
from datetime import datetime, timezone
from .config import DB_PATH, agent_config

LOCK = threading.RLock()

# Curated public endpoints. These are preloaded as candidates; Sigma only labels
# a server connected after a successful MCP initialize + tools/list handshake.
PUBLIC_ENDPOINTS = [
    {
        "id": "builtin-context7",
        "name": "Context7",
        "url": "https://mcp.context7.com/mcp",
        "operator": "Upstash",
        "description": "Current documentation and examples for programming libraries.",
        "category": "Developer documentation",
        "auth_mode": "Optional — may require API key or OAuth; not a no-signup default",
        "roles": ["builder", "reviewer"],
        "enabled": False,
    },
    {
        "id": "builtin-deepwiki",
        "name": "DeepWiki",
        "url": "https://mcp.deepwiki.com/mcp",
        "operator": "Cognition",
        "description": "Explore and ask questions about public GitHub repositories.",
        "category": "Repository research",
        "auth_mode": "Public endpoint",
        "roles": ["builder", "reviewer"],
    },
    {
        "id": "builtin-ms-learn",
        "name": "Microsoft Learn",
        "url": "https://learn.microsoft.com/api/mcp",
        "operator": "Microsoft",
        "description": "Search official Microsoft technical documentation and code samples.",
        "category": "Technical reference",
        "auth_mode": "Public endpoint — no authentication required",
        "roles": ["builder", "reviewer"],
    },
    {
        "id": "builtin-openai-docs",
        "name": "OpenAI Developer Docs",
        "url": "https://developers.openai.com/mcp",
        "operator": "OpenAI",
        "description": "Search and read official OpenAI API, MCP, Codex, and developer documentation.",
        "category": "Technical reference",
        "auth_mode": "Public endpoint — no authentication required",
        "roles": ["builder", "reviewer"],
    },
    {
        "id": "builtin-cloudflare-docs",
        "name": "Cloudflare Docs",
        "url": "https://docs.mcp.cloudflare.com/mcp",
        "operator": "Cloudflare",
        "description": "Search and read Cloudflare developer documentation for Workers, networking, security, and edge services.",
        "category": "Technical reference",
        "auth_mode": "Public documentation endpoint — live handshake verifies access",
        "roles": ["builder", "reviewer"],
    },
    {
        "id": "builtin-communicate-docs",
        "name": "Communicate Developer Docs",
        "url": "https://communicate.so/mcp",
        "operator": "Communicate",
        "description": "Read the public developer guide, API overview, and support documentation.",
        "category": "API reference",
        "auth_mode": "Public endpoint — no account or API key listed",
        "roles": ["builder", "reviewer"],
    },
]

def stamp():
    return datetime.now(timezone.utc).isoformat()

def dbopen():
    if DB_PATH != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    d = sqlite3.connect(DB_PATH, check_same_thread=False)
    d.row_factory = sqlite3.Row
    return d

def init():
    with LOCK, dbopen() as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,intent TEXT,contract TEXT,status TEXT,result TEXT,created TEXT,updated TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,seq INTEGER,kind TEXT,payload TEXT,created TEXT,UNIQUE(task_id,seq));
        CREATE TABLE IF NOT EXISTS endpoints(id TEXT PRIMARY KEY,name TEXT,url TEXT,auth_env TEXT,roles TEXT,enabled INTEGER,created TEXT);
        CREATE TABLE IF NOT EXISTS agents(role TEXT PRIMARY KEY,config TEXT,updated TEXT);
        """)
        columns = {r["name"] for r in d.execute("PRAGMA table_info(endpoints)")}
        additions = {
            "operator": "TEXT NOT NULL DEFAULT 'Unknown operator'",
            "description": "TEXT NOT NULL DEFAULT ''",
            "category": "TEXT NOT NULL DEFAULT 'Custom'",
            "auth_mode": "TEXT NOT NULL DEFAULT 'Not specified'",
            "status": "TEXT NOT NULL DEFAULT 'Not checked'",
            "server_name": "TEXT NOT NULL DEFAULT ''",
            "server_version": "TEXT NOT NULL DEFAULT ''",
            "tools_json": "TEXT NOT NULL DEFAULT '[]'",
            "last_checked": "TEXT",
            "builtin": "INTEGER NOT NULL DEFAULT 0",
        }
        for name, decl in additions.items():
            if name not in columns:
                d.execute(f"ALTER TABLE endpoints ADD COLUMN {name} {decl}")
        for role in ("builder", "reviewer"):
            d.execute("INSERT OR IGNORE INTO agents VALUES(?,?,?)", (role, json.dumps(agent_config(role)), stamp()))
        # Existing preview databases may already contain Context7 as enabled.
        d.execute("UPDATE endpoints SET enabled=0, auth_mode=? WHERE id='builtin-context7'",
                  ("Optional — may require API key or OAuth; not a no-signup default",))
        for ep in PUBLIC_ENDPOINTS:
            d.execute(
                """INSERT OR IGNORE INTO endpoints
                (id,name,url,auth_env,roles,enabled,created,operator,description,category,auth_mode,status,tools_json,builtin)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (ep["id"], ep["name"], ep["url"], None, json.dumps(ep["roles"]), int(ep.get("enabled", True)),
                 stamp(), ep["operator"], ep["description"], ep["category"], ep["auth_mode"],
                 "Not checked", "[]")
            )

def queue_local_task(i, intent, contract):
    """Persist a visible queued task before FastAPI hands it to a background runner."""
    with LOCK, dbopen() as d:
        t = stamp()
        d.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?)", (i,intent,json.dumps(contract),"QUEUED",None,t,t))
        d.execute("INSERT INTO events(task_id,seq,kind,payload,created) VALUES(?,?,?,?,?)",
                  (i,1,"INTAKE",json.dumps({"contract":contract},ensure_ascii=False),t))


def save_task(i, intent, contract):
    with LOCK, dbopen() as d:
        t = stamp()
        d.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?)", (i,intent,json.dumps(contract),"RUNNING",None,t,t))

def update_task(i, status, result):
    with LOCK, dbopen() as d:
        d.execute("UPDATE tasks SET status=?,result=?,updated=? WHERE id=?", (status,json.dumps(result),stamp(),i))

def event(i, kind, payload):
    with LOCK, dbopen() as d:
        n = d.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE task_id=?", (i,)).fetchone()[0]
        d.execute("INSERT INTO events(task_id,seq,kind,payload,created) VALUES(?,?,?,?,?)", (i,n,kind,json.dumps(payload,ensure_ascii=False),stamp()))

def get_task(i):
    with LOCK, dbopen() as d:
        r = d.execute("SELECT * FROM tasks WHERE id=?", (i,)).fetchone()
        if not r:
            return None
        x = dict(r)
        x["contract"] = json.loads(x["contract"])
        x["result"] = json.loads(x["result"]) if x["result"] else None
        x["events"] = [dict(e) for e in d.execute("SELECT * FROM events WHERE task_id=? ORDER BY seq", (i,))]
        for e in x["events"]:
            e["payload"] = json.loads(e["payload"])
        return x

def list_tasks():
    with LOCK, dbopen() as d:
        return [dict(x) for x in d.execute("SELECT id,intent,status,created,updated FROM tasks ORDER BY created DESC LIMIT 50")]

def _endpoint_row(r):
    x = dict(r)
    x["roles"] = json.loads(x["roles"])
    x["enabled"] = bool(x["enabled"])
    x["builtin"] = bool(x.get("builtin", 0))
    x["tools"] = json.loads(x.pop("tools_json", "[]"))
    return x

def put_endpoint(x):
    i = x.get("id") or str(uuid.uuid4())
    with LOCK, dbopen() as d:
        d.execute(
            """INSERT OR REPLACE INTO endpoints
            (id,name,url,auth_env,roles,enabled,created,operator,description,category,auth_mode,status,server_name,server_version,tools_json,last_checked,builtin)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (i,x["name"],x["url"],x.get("auth_env"),json.dumps(x.get("roles",["builder"])),
             int(x.get("enabled",True)),stamp(),x.get("operator","Custom endpoint"),
             x.get("description","User-added MCP endpoint"),x.get("category","Custom"),
             x.get("auth_mode","User configured"),"Not checked","","","[]",None,0)
        )
    return get_endpoint(i)

def get_endpoint(i):
    with LOCK, dbopen() as d:
        r = d.execute("SELECT * FROM endpoints WHERE id=?", (i,)).fetchone()
        return _endpoint_row(r) if r else None

def endpoints():
    with LOCK, dbopen() as d:
        return [_endpoint_row(r) for r in d.execute("SELECT * FROM endpoints ORDER BY builtin DESC,created")]

def update_endpoint_check(i, status, server_info=None, tools=None):
    server_info = server_info or {}
    tools = tools or []
    with LOCK, dbopen() as d:
        d.execute(
            """UPDATE endpoints SET status=?,server_name=?,server_version=?,tools_json=?,last_checked=?
            WHERE id=?""",
            (status,server_info.get("name",""),server_info.get("version",""),
             json.dumps(tools,ensure_ascii=False),stamp(),i)
        )
    return get_endpoint(i)

def delete_endpoint(i):
    with LOCK, dbopen() as d:
        return d.execute("DELETE FROM endpoints WHERE id=?", (i,)).rowcount > 0

def get_agent(role):
    with LOCK, dbopen() as d:
        r = d.execute("SELECT config FROM agents WHERE role=?", (role,)).fetchone()
        return json.loads(r["config"]) if r else None

def put_agent(role, c):
    with LOCK, dbopen() as d:
        d.execute("INSERT OR REPLACE INTO agents VALUES(?,?,?)", (role,json.dumps(c),stamp()))
    return get_agent(role)


def list_mcp_events(limit=50):
    limit = min(max(int(limit), 1), 200)
    with LOCK, dbopen() as d:
        rows = d.execute(
            "SELECT task_id,seq,kind,payload,created FROM events WHERE task_id LIKE 'mcp:%' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item["payload"])
            result.append(item)
        return result

# Select the shared PostgreSQL adapter when configured. SQLite remains a local,
# single-process development fallback; it is never presented as multi-worker storage.
if os.getenv("SIGMA_DATABASE_URL"):
    from . import pg_store as _pg
    for _name in ("init","stamp","save_task","update_task","event","get_task","list_tasks",
                  "put_endpoint","get_endpoint","endpoints","update_endpoint_check","delete_endpoint",
                  "get_agent","put_agent","list_mcp_events","enqueue_task","claim_task",
                  "heartbeat_task","release_task","set_worker_lease","clear_worker_lease"):
        globals()[_name] = getattr(_pg, _name)
