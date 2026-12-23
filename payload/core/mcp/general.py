import os, json, urllib.request, urllib.parse, pathlib, subprocess
from mcp.server.fastmcp import FastMCP
from file_policy import guarded
mcp=FastMCP('general-tools')
ROOT=pathlib.Path(os.environ.get('PAYESTA_ROOT',r'__PAYESTA_ROOT__')).resolve()

def safe(p):
    x=pathlib.Path(p)
    if not x.is_absolute(): x=ROOT/x
    return guarded(x, [ROOT/'outputs'])

@mcp.tool()
def list_files(path: str='outputs', max_items:int=100)->str:
    """List files under Payesta outputs only."""
    x=safe(path)
    items=[]
    for p in x.iterdir():
        try: safe(p)
        except (ValueError, OSError): continue
        items.append({'name':p.name,'directory':p.is_dir(),'bytes':p.stat().st_size if p.is_file() else None})
        if len(items)>=max(1,min(max_items,300)): break
    return json.dumps(items,ensure_ascii=False)

@mcp.tool()
def read_text(path:str, max_chars:int=15000)->str:
    """Read UTF-8 text from Payesta outputs."""
    with safe(path).open(encoding='utf-8') as f: return f.read(max(1,min(max_chars,100000)))

@mcp.tool()
def write_text(path:str, text:str)->str:
    """Write UTF-8 plain text inside outputs/ only; does not overwrite existing files.

    Structured Office/PDF extensions are rejected: use office-documents MCP instead.
    """
    requested = pathlib.Path(path)
    if requested.suffix.lower() in {'.docx', '.xlsx', '.pptx', '.pdf'}:
        raise ValueError('Structured Office/PDF formats cannot be created by write_text; use office-documents MCP')
    x=safe(path)
    if ROOT/'outputs' not in x.parents: raise ValueError('Only outputs directory is writable')
    x.parent.mkdir(parents=True,exist_ok=True)
    with x.open('x',encoding='utf-8') as f: f.write(text)
    return str(x)

@mcp.tool()
def fetch_web(url:str, max_chars:int=15000)->str:
    """Fetch public HTTPS web content; local addresses and redirects blocked."""
    from public_https import public_url, opener
    public_url(url)
    req=urllib.request.Request(url,headers={'User-Agent':'Payesta-Agent/1.0'})
    with opener().open(req,timeout=15) as r:
        b=r.read(100000)
        return b.decode('utf-8',errors='replace')[:min(max_chars,50000)]

@mcp.tool()
def python_version()->str:
    """Check Python runtime version. For code execution use OpenCode built-in bash with explicit approval."""
    import sys
    return sys.version

if __name__=='__main__':
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport='stdio')
