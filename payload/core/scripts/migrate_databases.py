"""Private, opt-in SQLite backup from an existing Payesta installation. No SHM/WAL copying."""
from pathlib import Path
import argparse, sqlite3, datetime, os, sys
ROOT=Path(__file__).resolve().parents[1]
def backup(src,dst):
    if not src.is_file(): raise FileNotFoundError(src)
    if dst.exists(): raise FileExistsError(dst)
    with sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True,timeout=30) as a, sqlite3.connect(dst) as b:
        a.backup(b)
        if b.execute('pragma integrity_check').fetchone()!=('ok',): raise RuntimeError('Invalid SQLite backup')

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--apply',action='store_true');p.add_argument('--include-mizito-buffer',action='store_true');a=p.parse_args()
    source=a.source.resolve(); dest=(ROOT/'data').resolve()
    if source==ROOT: raise ValueError('Source and target must differ')
    names=['qad.sqlite']+(['mizito-buffer.sqlite'] if a.include_mizito_buffer else [])
    for n in names: print(source/'data'/n,'->',dest/n)
    if not a.apply: print('Preview only. Close Payesta/OpenCode and scheduled jobs before --apply.');return
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'); stage=dest/('migration-'+stamp);stage.mkdir()
    for n in names:
        for suffix in ('-wal','-shm'):
            if (dest/(n+suffix)).exists(): raise RuntimeError('Target SQLite may be open; close all Core processes before migration')
        backup(source/'data'/n,stage/n)
    for n in names:
        target=dest/n
        if target.exists(): backup(target,stage/(n+'.before'))
    # Only publish after every requested source has a verified snapshot and every old target is backed up.
    for n in names: os.replace(stage/n,dest/n)
    print('Migrated verified SQLite snapshots. Prior target backups:',stage)
if __name__=='__main__':main()
