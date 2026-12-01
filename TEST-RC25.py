"""Offline regression tests; temporary database, simulated network, no user data."""
import pathlib, sqlite3, sys, tempfile, time, unittest, socket
from unittest.mock import patch, Mock
ROOT=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'payload/core/scheduler'),str(ROOT/'payload/core/mcp')]
import engine as e, public_https as h
class Scheduler(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
  self.p=pathlib.Path(self.tmp.name)/'qad.sqlite'; self.p.touch()
  self.addCleanup(setattr,e,'DB',e.DB);e.DB=self.p
  with e.db() as c:c.execute('CREATE TABLE memories(id INTEGER PRIMARY KEY, subject TEXT NOT NULL, content TEXT NOT NULL, source TEXT, created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL)')
 def make(self,n=3,content='test'):return e.create('test','memory_add',{'subject':'test','content':content},30,n)['id']
 def due(self,i):
  with e.db() as c:c.execute('UPDATE scheduler_tasks SET next_due=0 WHERE id=?',(i,))
 def count(self,table):
  with e.db() as c:return c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
 def test_limit(self):
  for n in (0,-1,101,True,3.0):
   with self.assertRaises(ValueError):self.make(n)
  self.assertEqual(self.count('scheduler_tasks'),0)
 def test_quota_duplicate(self):
  i=self.make();e.change(i,'pause')
  with self.assertRaises(ValueError):self.make()
  for n in range(9):self.make(content=str(n))
  with self.assertRaises(ValueError):self.make(content='overflow')
 def test_three_pause_resume(self):
  i=self.make();self.due(i);self.assertTrue(e.tick());e.change(i,'pause');self.due(i);self.assertFalse(e.tick());e.change(i,'resume')
  for _ in range(2):self.due(i);self.assertTrue(e.tick())
  self.due(i);self.assertFalse(e.tick());self.assertEqual(e.list_tasks()[0]['state'],'completed');self.assertEqual(self.count('memories'),3);self.assertEqual(self.count('job_runs'),3);self.assertEqual(len(e.history(i)),3)
 def test_atomic_rollback(self):
  i=self.make();self.due(i)
  with e.db() as c:c.execute("CREATE TRIGGER fail_success BEFORE INSERT ON job_runs WHEN NEW.status='success' BEGIN SELECT RAISE(ABORT,'test error'); END")
  e.tick();self.assertEqual(self.count('memories'),0);self.assertEqual(e.list_tasks()[0]['state'],'paused');self.assertEqual(e.history(i)[0]['status'],'failed')
 def test_legacy_policy(self):
  i=self.make();self.due(i)
  with e.db() as c:c.execute('UPDATE scheduler_tasks SET max_runs=0 WHERE id=?',(i,))
  self.assertFalse(e.tick());self.assertEqual(e.list_tasks()[0]['last_status'],'policy_blocked');self.assertEqual(self.count('memories'),0)
  with self.assertRaises(ValueError):e.change(i,'resume')
 def test_recover(self):
  i=self.make();
  with e.db() as c:
   c.execute("INSERT INTO scheduler_runs(id,task_id,started,status) VALUES('test',?,?,'running')",(i,e.utc()));c.execute('UPDATE scheduler_tasks SET attempts=1 WHERE id=?',(i,))
  e.recover();self.assertEqual(e.history(i)[0]['status'],'uncertain');self.assertFalse(e.tick())
  with self.assertRaises(ValueError):e.change(i,'resume')
 def test_error_field(self):
  with self.assertRaisesRegex(ValueError,'content:'):self.make(content='')
class Network(unittest.TestCase):
 def test_url(self):
  for u in ('http://example.org','https://localhost','https://foo.local','https://user@example.org','https://example.org:444'):
   with self.assertRaises(ValueError):h.public_url(u)
  self.assertEqual(h.public_url('https://example.org').hostname,'example.org')
 def test_nonpublic(self):
  for a in ('127.0.0.1','10.0.0.1','169.254.169.254','192.168.1.1','100.64.0.1','::1','::ffff:8.8.8.8','64:ff9b::808:808','224.0.0.1'):
   self.assertFalse(h.public_ip(a),a)
  self.assertTrue(h.public_ip('8.8.8.8'))
 def test_mixed_dns_rejected_before_socket(self):
  rows=[(socket.AF_INET,socket.SOCK_STREAM,6,'',(ip,443)) for ip in ('8.8.8.8','127.0.0.1')]
  with patch.object(h.socket,'getaddrinfo',return_value=rows),patch.object(h.socket,'socket') as s:
   with self.assertRaises(ValueError):h.connect_public(('example.org',443));s.assert_not_called()
   s.assert_not_called()
 def test_numeric_connection(self):
  row=(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))
  with patch.object(h.socket,'getaddrinfo',return_value=[row]) as dns,patch.object(h.socket,'socket') as s:
   h.connect_public(('example.org',443),3);dns.assert_called_once();s.return_value.connect.assert_called_once_with(('8.8.8.8',443))
 def test_redirect(self):self.assertIsNone(h.NoRedirect().redirect_request(None,None,302,None,None,'https://localhost'))
if __name__=='__main__':unittest.main(verbosity=2)
