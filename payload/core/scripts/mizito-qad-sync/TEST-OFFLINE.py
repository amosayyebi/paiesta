"""Offline unit tests; never accesses Mizito or writes QAD."""
import unittest, pathlib, importlib.util
import paiesta_sync_common as c

def load(name):
    spec=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).parent/(name+'.py'))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

daily=load('SYNC-DAILY-TASKS')
class Tests(unittest.TestCase):
    def test_workspace(self):
        act,ws=c.workspace_info({'wid':'one','workspaces':[{'_id':'one','title':'اول','active':True},{'_id':'two','title':'دوم','active':False}]})
        self.assertEqual(act,'one');self.assertEqual(len(ws),2)
    def test_projects(self):
        ps=c.parse_projects({'projects':[{'_id':f'p{i}','title':f'پروژه {i}'} for i in range(133)]})
        self.assertEqual(len(ps),133)
        with self.assertRaises(c.SyncError):c.parse_projects({'projects':[{'_id':'p1','title':'1'}], 'has_more':True})
        with self.assertRaises(c.SyncError):c.parse_projects({'projects':[{'_id':'p1','title':'1'},{'_id':'p1','title':'2'}]})
    def test_task_shape(self):
        self.assertEqual(len(daily.unwrap_tasks({'tasks':[{'_id':'a'}]})[0]),1)
        self.assertEqual(daily.item_project({'project':{'_id':'p1'}}),'p1')
        with self.assertRaises(c.SyncError):daily.unwrap_tasks({'unexpected':[]})
    def test_token_switch(self):
        orig=c.request
        try:
            c.request=lambda token,endpoint,body=None: {'token':'workspace2token'}
            self.assertEqual(c.switch_token('token','workspace2'),'workspace2token')
        finally:c.request=orig
    def test_task_repeated_page_guard(self):
        orig=daily.request
        try:
            daily.request=lambda token,endpoint,body=None: {'tasks':[{'_id':'1','project':'p'}]}
            with self.assertRaises(c.SyncError):daily.page_tasks('token','p',False,3)
        finally:daily.request=orig

if __name__=='__main__':unittest.main(verbosity=2)
