import sys,pathlib,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scheduler'))
import engine
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('paiesta-scheduler')
@mcp.tool()
def task_create(name:str,action:str,interval_seconds:int,max_runs:int=1,subject:str='',content:str='',query:str='')->str:
    """Register a verified user-authorized task. action: memory_add (subject,content), memory_search or web_search (query). max_runs=1 once, 1..100 only; unlimited is disabled. Registration is not execution. No arbitrary code."""
    if action=='memory_add' and not query:
        args={'subject':subject,'content':content}
    elif action in ('memory_search','web_search') and not subject and not content:
        args={'query':query}
    else: raise ValueError('Provide only subject/content for memory_add or query for search')
    return engine.dump(engine.create(name,action,args,interval_seconds,max_runs))
@mcp.tool()
def task_list()->str:
    """List Payesta tasks and actual status."""
    return engine.dump(engine.list_tasks())
@mcp.tool()
def task_history(task_id:str='',limit:int=30)->str:
    """Read actual execution history, results and errors."""
    return engine.dump(engine.history(task_id,limit))
@mcp.tool()
def task_control(task_id:str,operation:str)->str:
    """Pause, resume, delete, run_now. Requires user intent. Running tasks cannot be interrupted by this tool."""
    return engine.dump(engine.change(task_id,operation))
if __name__=='__main__':mcp.run(transport='stdio')
