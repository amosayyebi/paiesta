import sys,pathlib,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scheduler'))
import engine
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('paiesta-scheduler')
@mcp.tool()
def task_create(name:str,action:str,interval_seconds:int,max_runs:int=1,subject:str='',content:str='',query:str='',max_episodes:int=0)->str:
    """Register a verified user-authorized task. action: memory_add (subject,content), memory_search or web_search (query), consolidate (max_episodes 1..100), reflect (weekly). max_runs=1 once, 1..100 only; unlimited is disabled. Registration is not execution. No arbitrary code."""
    if action=='memory_add' and not query and not max_episodes:
        args={'subject':subject,'content':content}
    elif action in ('memory_search','web_search') and not subject and not content and not max_episodes:
        args={'query':query}
    elif action=='consolidate' and not subject and not content and not query:
        args={'max_episodes':max_episodes or 20}
    elif action=='reflect' and not subject and not content and not query and not max_episodes:
        args={'period':'week'}
    else: raise ValueError('Provide only subject/content for memory_add, query for search, max_episodes for consolidate, or nothing for reflect')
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
if __name__=='__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')
