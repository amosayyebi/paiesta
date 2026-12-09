"""Read-only verification of a marker created by an actual agent tool call."""
import argparse, sqlite3
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('marker');p.add_argument('--other',type=Path,default=Path.home()/'Payesta'/'data'/'qad.sqlite');a=p.parse_args()
root=Path(__file__).resolve().parents[1]
local=root/'data'/'qad.sqlite'
def query(path):
    if not path.is_file(): return None
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        return db.execute('SELECT id FROM memories WHERE subject=? OR content=?',(a.marker,a.marker)).fetchall()
new=query(local);old=query(a.other)
print('Paiesta DB:',local,'matching IDs:',new)
print('Other DB:',a.other,'matching IDs:',old)
if not new or old is None or old:
    raise SystemExit('NOT VERIFIED (other DB absent, marker missing from Paiesta, or present in other DB).')
print('PASS: marker present only in Paiesta among the two checked databases.')
