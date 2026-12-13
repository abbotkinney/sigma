import json, os, sqlite3, threading, uuid
from datetime import datetime, timezone
from .config import DB_PATH
LOCK=threading.RLock()
def stamp(): return datetime.now(timezone.utc).isoformat()
def dbopen():
    if DB_PATH != ":memory:": os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)),exist_ok=True)
    d=sqlite3.connect(DB_PATH,check_same_thread=False); d.row_factory=sqlite3.Row; return d
def init():
    with LOCK,dbopen() as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,intent TEXT,contract TEXT,status TEXT,result TEXT,created TEXT,updated TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,seq INTEGER,kind TEXT,payload TEXT,created TEXT,UNIQUE(task_id,seq));
        CREATE TABLE IF NOT EXISTS endpoints(id TEXT PRIMARY KEY,name TEXT,url TEXT,auth_env TEXT,roles TEXT,enabled INTEGER,created TEXT);
        CREATE TABLE IF NOT EXISTS agents(role TEXT PRIMARY KEY,config TEXT,updated TEXT);
        """)
        for role in ("builder","reviewer"):
            d.execute("INSERT OR IGNORE INTO agents VALUES(?,?,?)",(role,json.dumps({"role":role,"provider":"test","model":"","base_url":"https://api.openai.com/v1","api_key_env":""}),stamp()))
def save_task(i,intent,contract):
    with LOCK,dbopen() as d:
        t=stamp(); d.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?)",(i,intent,json.dumps(contract),"RUNNING",None,t,t))
def update_task(i,status,result):
    with LOCK,dbopen() as d:d.execute("UPDATE tasks SET status=?,result=?,updated=? WHERE id=?",(status,json.dumps(result),stamp(),i))
def event(i,kind,payload):
    with LOCK,dbopen() as d:
        n=d.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE task_id=?",(i,)).fetchone()[0]
        d.execute("INSERT INTO events(task_id,seq,kind,payload,created) VALUES(?,?,?,?,?)",(i,n,kind,json.dumps(payload,ensure_ascii=False),stamp()))
def get_task(i):
    with LOCK,dbopen() as d:
        r=d.execute("SELECT * FROM tasks WHERE id=?",(i,)).fetchone()
        if not r:return None
        x=dict(r);x["contract"]=json.loads(x["contract"]);x["result"]=json.loads(x["result"]) if x["result"] else None
        x["events"]=[dict(e) for e in d.execute("SELECT * FROM events WHERE task_id=? ORDER BY seq",(i,))]
        for e in x["events"]:e["payload"]=json.loads(e["payload"])
        return x
def list_tasks():
    with LOCK,dbopen() as d:return [dict(x) for x in d.execute("SELECT id,intent,status,created,updated FROM tasks ORDER BY created DESC LIMIT 50")]
def put_endpoint(x):
    i=x.get("id") or str(uuid.uuid4())
    with LOCK,dbopen() as d:d.execute("INSERT OR REPLACE INTO endpoints VALUES(?,?,?,?,?,?,?)",(i,x["name"],x["url"],x.get("auth_env"),json.dumps(x.get("roles",["builder"])),int(x.get("enabled",True)),stamp()))
    return get_endpoint(i)
def get_endpoint(i):
    with LOCK,dbopen() as d:
        r=d.execute("SELECT * FROM endpoints WHERE id=?",(i,)).fetchone()
        if not r:return None
        x=dict(r);x["roles"]=json.loads(x["roles"]);x["enabled"]=bool(x["enabled"]);return x
def endpoints():
    with LOCK,dbopen() as d:
        out=[]
        for r in d.execute("SELECT * FROM endpoints ORDER BY created"):
            x=dict(r);x["roles"]=json.loads(x["roles"]);x["enabled"]=bool(x["enabled"]);out.append(x)
        return out
def delete_endpoint(i):
    with LOCK,dbopen() as d:return d.execute("DELETE FROM endpoints WHERE id=?",(i,)).rowcount>0
def get_agent(role):
    with LOCK,dbopen() as d:
        r=d.execute("SELECT config FROM agents WHERE role=?",(role,)).fetchone()
        return json.loads(r["config"]) if r else None
def put_agent(role,c):
    with LOCK,dbopen() as d:d.execute("INSERT OR REPLACE INTO agents VALUES(?,?,?)",(role,json.dumps(c),stamp()))
    return get_agent(role)
