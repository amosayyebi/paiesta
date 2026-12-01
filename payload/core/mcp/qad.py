import os, sqlite3, datetime, json, pathlib
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('qad-memory')
DB=pathlib.Path(os.environ.get('PAYESTA_QAD_DB',r'__PAYESTA_ROOT__\data\qad.sqlite'))

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(str(DB),timeout=15)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, content TEXT NOT NULL, source TEXT, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS job_runs (id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, details TEXT, started_utc TEXT, completed_utc TEXT)')
    c.commit()
    return c

@mcp.tool()
def memory_add(subject:str, content:str, source:str='agent')->str:
    """Save a verified fact or decision (avoid passwords, access tokens and raw private messages)."""
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    with connect() as c:
        cur=c.execute('INSERT INTO memories(subject,content,source,created_utc,updated_utc) VALUES (?,?,?,?,?)',(subject,content,source,now,now))
        return f'Memory saved id={cur.lastrowid}'

@mcp.tool()
def memory_search(query:str, limit:int=10)->str:
    """Search saved operational memories by subject or content."""
    q='%'+query.replace('%','\\%').replace('_','\\_')+'%'
    with connect() as c:
        rows=c.execute("SELECT id,subject,content,source,updated_utc FROM memories WHERE subject LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT ?",(q,q,min(max(limit,1),30))).fetchall()
    return json.dumps([dict(zip(['id','subject','content','source','updated_utc'],r)) for r in rows],ensure_ascii=False)

@mcp.tool()
def memory_update(memory_id:int, content:str)->str:
    """Update a previously saved memory with new verified information."""
    with connect() as c:
        n=c.execute('UPDATE memories SET content=?,updated_utc=? WHERE id=?',(content,datetime.datetime.now(datetime.timezone.utc).isoformat(),memory_id)).rowcount
    return 'Updated' if n else 'Not found'

@mcp.tool()
def latest_jobs(limit:int=10)->str:
    """Show scheduler execution results from SQLite."""
    with connect() as c:
        rows=c.execute('SELECT job_name,status,details,started_utc,completed_utc FROM job_runs ORDER BY id DESC LIMIT ?',(min(max(limit,1),50),)).fetchall()
    return json.dumps([dict(zip(['job_name','status','details','started_utc','completed_utc'],r)) for r in rows],ensure_ascii=False)


from qad_registry_addon import register_registry_tools
register_registry_tools(mcp, connect)

if __name__=='__main__':mcp.run(transport='stdio')
