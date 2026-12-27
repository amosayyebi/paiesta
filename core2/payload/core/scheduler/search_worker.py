import sys,json,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'mcp'))
from searxng_mcp import web_search
args=json.load(sys.stdin)
print(web_search(query=args['query'],max_results=5))
