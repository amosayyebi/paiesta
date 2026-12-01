"""Additive, persistent project/role/task-history tools for Payesta QAD.
No Mizito network calls. All writes go to the existing QAD SQLite database.
"""
import datetime
import json


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def register_registry_tools(mcp, connect):
    def init():
        with connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS payesta_projects (
                project_id TEXT PRIMARY KEY, project_name TEXT NOT NULL,
                workspace_id TEXT, source TEXT NOT NULL, updated_utc TEXT NOT NULL
            )''')
            db.execute('''CREATE TABLE IF NOT EXISTS payesta_project_roles (
                project_id TEXT NOT NULL, person_id TEXT NOT NULL,
                person_name TEXT NOT NULL, role TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending','confirmed','rejected')),
                source TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '',
                updated_utc TEXT NOT NULL, reviewed_utc TEXT,
                PRIMARY KEY(project_id,person_id,role)
            )''')
            db.execute('''CREATE TABLE IF NOT EXISTS payesta_task_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL, fetched_utc TEXT NOT NULL,
                total_tasks INTEGER, in_progress INTEGER, completed INTEGER,
                overdue INTEGER, complete INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '',
                UNIQUE(project_id, fetched_utc, source)
            )''')
            db.execute('CREATE INDEX IF NOT EXISTS idx_payesta_roles_pending ON payesta_project_roles(status,project_id)')
            db.execute('CREATE INDEX IF NOT EXISTS idx_payesta_snapshots_project ON payesta_task_snapshots(project_id,fetched_utc)')
    init()

    @mcp.tool()
    def qad_project_register(project_id: str, project_name: str, workspace_id: str = '', source: str = 'mizito') -> str:
        """Upsert a project identity verified against Mizito. Does NOT infer its member roster."""
        if not project_id.strip() or not project_name.strip():
            raise ValueError('project_id and project_name required')
        with connect() as db:
            db.execute('''INSERT INTO payesta_projects VALUES(?,?,?,?,?)
                ON CONFLICT(project_id) DO UPDATE SET project_name=excluded.project_name,
                workspace_id=excluded.workspace_id,source=excluded.source,
                updated_utc=excluded.updated_utc''',
                (project_id.strip(),project_name.strip(),workspace_id.strip(),source,now()))
        return json.dumps({'saved':True,'project_id':project_id},ensure_ascii=False)

    @mcp.tool()
    def qad_role_propose(project_id: str, person_id: str, person_name: str, role: str,
                         source: str = 'mizito', evidence: str = '') -> str:
        """Store a PROVISIONAL project-specific role. Never treat it as confirmed by the user."""
        vals=(project_id,person_id,person_name,role)
        if any(not isinstance(v,str) or not v.strip() for v in vals):
            raise ValueError('project_id, person_id, person_name, role required')
        with connect() as db:
            exists=db.execute('''SELECT status FROM payesta_project_roles
                WHERE project_id=? AND person_id=? AND role=?''',(project_id,person_id,role)).fetchone()
            if exists and exists[0]=='confirmed':
                return json.dumps({'status':'confirmed','unchanged':True,'note':'Existing confirmed role not overwritten'})
            db.execute('''INSERT INTO payesta_project_roles
                (project_id,person_id,person_name,role,status,source,evidence,updated_utc,reviewed_utc)
                VALUES (?,?,?,?,?,?,?,?,NULL)
                ON CONFLICT(project_id,person_id,role) DO UPDATE SET
                person_name=excluded.person_name,status='pending',source=excluded.source,
                evidence=excluded.evidence,updated_utc=excluded.updated_utc,reviewed_utc=NULL''',
                (project_id,person_id,person_name,role,'pending',source,evidence[:2000],now()))
        return json.dumps({'status':'pending','project_id':project_id,'person_id':person_id,'role':role},ensure_ascii=False)

    @mcp.tool()
    def qad_role_review(project_id: str, person_id: str, role: str, decision: str) -> str:
        """Record USER'S explicit decision for ONE member-role pair. decision=confirm or reject.
        Call only after asking the user and receiving an unambiguous approval/rejection.
        """
        decision=decision.lower().strip()
        if decision not in ('confirm','reject'):
            raise ValueError('decision must be confirm or reject')
        with connect() as db:
            cur=db.execute('''UPDATE payesta_project_roles SET status=?, reviewed_utc=?,updated_utc=?
                WHERE project_id=? AND person_id=? AND role=? AND status='pending' ''',
                ('confirmed' if decision=='confirm' else 'rejected',now(),now(),project_id,person_id,role))
        return json.dumps({'changed':cur.rowcount==1,'status':'confirmed' if decision=='confirm' else 'rejected'},ensure_ascii=False)

    @mcp.tool()
    def qad_roles_page(project_id: str = '', status: str = 'pending', offset: int = 0, limit: int = 10) -> str:
        """Page through QAD's persistent per-project roles, pending or confirmed or all; no model-side JSON bulk parsing."""
        if status not in ('pending','confirmed','rejected','all'):
            raise ValueError('status must be pending, confirmed, rejected or all')
        where=[];args=[]
        if project_id:
            where.append('project_id=?');args.append(project_id)
        if status!='all':
            where.append('status=?');args.append(status)
        sql=(' WHERE '+' AND '.join(where)) if where else ''
        size=max(1,min(25,int(limit)));start=max(0,int(offset))
        with connect() as db:
            total=db.execute('SELECT COUNT(*) FROM payesta_project_roles'+sql,args).fetchone()[0]
            rows=db.execute('''SELECT project_id,person_id,person_name,role,status,source,evidence,updated_utc,reviewed_utc
                FROM payesta_project_roles'''+sql+' ORDER BY project_id,person_name,role LIMIT ? OFFSET ?',args+[size,start]).fetchall()
        keys=['project_id','person_id','person_name','role','status','source','evidence','updated_utc','reviewed_utc']
        return json.dumps({'total':total,'offset':start,'has_more':start+len(rows)<total,
            'records':[dict(zip(keys,row)) for row in rows]},ensure_ascii=False)

    @mcp.tool()
    def qad_task_snapshot_save(project_id: str, fetched_utc: str, total_tasks: int | None = None,
           in_progress: int | None = None, completed: int | None = None, overdue: int | None = None,
           complete: bool = False, source: str = 'mizito', evidence: str = '') -> str:
        """Save a timestamped tasks-count snapshot in persistent QAD. complete=True ONLY if all projects/pages/tasks were actually fetched. Never invent missing counts."""
        import datetime as _dt
        _dt.datetime.fromisoformat(fetched_utc.replace('Z','+00:00'))
        values=(total_tasks,in_progress,completed,overdue)
        if any(v is not None and (not isinstance(v,int) or isinstance(v,bool) or v<0) for v in values):
            raise ValueError('Counts must be nonnegative integers or null')
        if complete and any(v is None for v in values):
            raise ValueError('complete snapshots must include all four counts')
        with connect() as db:
            cur=db.execute('''INSERT OR IGNORE INTO payesta_task_snapshots
                (project_id,fetched_utc,total_tasks,in_progress,completed,overdue,complete,source,evidence)
                VALUES (?,?,?,?,?,?,?,?,?)''',
                (project_id,fetched_utc,total_tasks,in_progress,completed,overdue,int(complete),source,evidence[:2000]))
        return json.dumps({'saved':cur.rowcount==1,'project_id':project_id,'complete':complete},ensure_ascii=False)

    @mcp.tool()
    def qad_task_snapshots_page(project_id: str = '', limit: int = 10) -> str:
        """Read persistent latest task snapshots. Includes completeness and timestamp; avoids using partial counts as facts."""
        with connect() as db:
            if project_id:
                rows=db.execute('''SELECT project_id,fetched_utc,total_tasks,in_progress,completed,overdue,complete,source,evidence
                    FROM payesta_task_snapshots WHERE project_id=? ORDER BY fetched_utc DESC LIMIT ?''',
                    (project_id,max(1,min(50,int(limit))))).fetchall()
            else:
                rows=db.execute('''SELECT project_id,fetched_utc,total_tasks,in_progress,completed,overdue,complete,source,evidence
                    FROM payesta_task_snapshots ORDER BY fetched_utc DESC LIMIT ?''',
                    (max(1,min(50,int(limit))),)).fetchall()
        keys=['project_id','fetched_utc','total_tasks','in_progress','completed','overdue','complete','source','evidence']
        return json.dumps({'records':[dict(zip(keys,r)) for r in rows]},ensure_ascii=False)

    # Workspace-first hierarchy: workspaces > projects > people/roles and task snapshots.
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS payesta_workspaces (
            workspace_id TEXT PRIMARY KEY, workspace_name TEXT NOT NULL,
            source TEXT NOT NULL, updated_utc TEXT NOT NULL
        )''')
        db.execute('CREATE INDEX IF NOT EXISTS idx_payesta_projects_workspace ON payesta_projects(workspace_id)')

    @mcp.tool()
    def qad_workspace_register(workspace_id: str, workspace_name: str, source: str = 'mizito') -> str:
        """Persist a verified Mizito workspace identity; workspace is TOP level of QAD hierarchy."""
        if not workspace_id.strip() or not workspace_name.strip():
            raise ValueError('workspace_id and workspace_name required')
        with connect() as db:
            db.execute('''INSERT INTO payesta_workspaces(workspace_id,workspace_name,source,updated_utc)
                VALUES (?,?,?,?) ON CONFLICT(workspace_id) DO UPDATE SET
                workspace_name=excluded.workspace_name,source=excluded.source,
                updated_utc=excluded.updated_utc''',
                (workspace_id.strip(),workspace_name.strip(),source,now()))
        return json.dumps({'saved':True,'workspace_id':workspace_id},ensure_ascii=False)

    @mcp.tool()
    def qad_workspaces_page(offset: int = 0, limit: int = 20) -> str:
        """List registered workspaces, top level of the persistent QAD hierarchy."""
        start=max(0,int(offset)); size=max(1,min(50,int(limit)))
        with connect() as db:
            total=db.execute('SELECT count(*) FROM payesta_workspaces').fetchone()[0]
            rows=db.execute('''SELECT w.workspace_id,w.workspace_name,w.source,w.updated_utc,
                (SELECT count(*) FROM payesta_projects p WHERE p.workspace_id=w.workspace_id)
                FROM payesta_workspaces w ORDER BY w.workspace_name LIMIT ? OFFSET ?''',
                (size,start)).fetchall()
        return json.dumps({'total':total,'offset':start,'has_more':start+len(rows)<total,
            'records':[dict(zip(['workspace_id','workspace_name','source','updated_utc','registered_project_count'],r)) for r in rows]},ensure_ascii=False)

    @mcp.tool()
    def qad_workspace_projects_page(workspace_id: str, offset: int = 0, limit: int = 20) -> str:
        """List ONLY projects registered under an exact workspace ID; counts are registry counts, not API totals."""
        if not workspace_id.strip(): raise ValueError('workspace_id is required')
        start=max(0,int(offset));size=max(1,min(50,int(limit)))
        with connect() as db:
            exists=db.execute('SELECT workspace_name FROM payesta_workspaces WHERE workspace_id=?',(workspace_id,)).fetchone()
            if not exists: raise ValueError('Workspace not registered: '+workspace_id)
            total=db.execute('SELECT count(*) FROM payesta_projects WHERE workspace_id=?',(workspace_id,)).fetchone()[0]
            rows=db.execute('''SELECT project_id,project_name,source,updated_utc FROM payesta_projects
                WHERE workspace_id=? ORDER BY project_name,project_id LIMIT ? OFFSET ?''',
                (workspace_id,size,start)).fetchall()
        return json.dumps({'workspace_id':workspace_id,'workspace_name':exists[0],
            'registered_count':total,'offset':start,'has_more':start+len(rows)<total,
            'records':[dict(zip(['project_id','project_name','source','updated_utc'],r)) for r in rows]},ensure_ascii=False)

    @mcp.tool()
    def qad_workspace_roles_page(workspace_id: str, status: str = 'pending', offset: int = 0, limit: int = 10) -> str:
        """Review members and project-specific roles for ONE workspace; proposed roles never count as confirmed."""
        if status not in ('pending','confirmed','rejected','all'): raise ValueError('Invalid status')
        start=max(0,int(offset));size=max(1,min(25,int(limit)))
        clause='AND r.status=?' if status!='all' else ''
        args=[workspace_id]+([status] if status!='all' else [])
        with connect() as db:
            count=db.execute('''SELECT count(*) FROM payesta_project_roles r
                JOIN payesta_projects p ON p.project_id=r.project_id
                WHERE p.workspace_id=? '''+clause,args).fetchone()[0]
            rows=db.execute('''SELECT p.project_id,p.project_name,r.person_id,r.person_name,
                r.role,r.status,r.source,r.evidence,r.updated_utc,r.reviewed_utc
                FROM payesta_project_roles r JOIN payesta_projects p ON p.project_id=r.project_id
                WHERE p.workspace_id=? '''+clause+''' ORDER BY p.project_name,r.person_name,r.role
                LIMIT ? OFFSET ?''',args+[size,start]).fetchall()
        return json.dumps({'workspace_id':workspace_id,'total':count,'offset':start,
            'has_more':start+len(rows)<count,'records':[dict(zip(
            ['project_id','project_name','person_id','person_name','role','status','source','evidence','updated_utc','reviewed_utc'],r)) for r in rows]},ensure_ascii=False)

    @mcp.tool()
    def qad_workspace_task_latest(workspace_id: str, limit: int = 50) -> str:
        """Latest persisted task snapshots per registered project in a workspace; preserve complete flag and timestamp."""
        size=max(1,min(100,int(limit)))
        with connect() as db:
            rows=db.execute('''SELECT p.project_id,p.project_name,s.fetched_utc,s.total_tasks,
                s.in_progress,s.completed,s.overdue,s.complete,s.source
                FROM payesta_projects p LEFT JOIN payesta_task_snapshots s ON s.id=(
                    SELECT s2.id FROM payesta_task_snapshots s2 WHERE s2.project_id=p.project_id
                    ORDER BY s2.fetched_utc DESC,s2.id DESC LIMIT 1)
                WHERE p.workspace_id=? ORDER BY p.project_name LIMIT ?''',
                (workspace_id,size)).fetchall()
        return json.dumps({'workspace_id':workspace_id,'returned':len(rows),
            'records':[dict(zip(['project_id','project_name','fetched_utc','total_tasks',
                'in_progress','completed','overdue','complete','source'],r)) for r in rows],
            'warning':'No workspace-wide totals are claimed; project snapshots may be missing or incomplete.'},ensure_ascii=False)
