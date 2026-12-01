"""Tests against installed (or staged) source with synthetic files only."""
import pathlib, tempfile, os, sys, json, argparse, unittest, importlib, types
ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path.home()/'Payesta-Core-RC26-LlamaTest');ap.add_argument('--mock-mcp',action='store_true');args=ap.parse_args()
if args.mock_mcp:
    class FastMCP:
        def __init__(self,*a):pass
        def tool(self):return lambda f:f
    for n in ('mcp','mcp.server','mcp.server.fastmcp'):sys.modules[n]=types.ModuleType(n)
    sys.modules['mcp.server.fastmcp'].FastMCP=FastMCP
sys.path.insert(0,str(args.root.resolve()/'mcp'))
class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="payesta-rc27-test-", dir=pathlib.Path.home());self.addCleanup(self.tmp.cleanup);self.home=pathlib.Path(self.tmp.name).resolve(); self.root=self.home/'Payesta';self.out=self.root/'outputs';self.out.mkdir(parents=True);self.docs=self.home/'Documents';self.docs.mkdir();self.desktop=self.home/'Desktop';self.desktop.mkdir();self.secret=self.home/'.ssh';self.secret.mkdir();(self.secret/'dummy').write_text('synthetic');(self.out/'ok.txt').write_text('ok');(self.docs/'ok.txt').write_text('ok')
        self.g=importlib.import_module('general');self.o=importlib.import_module('office');self.u=importlib.import_module('user_documents');self.g.ROOT=self.o.ROOT=self.u.ROOT=self.root;self.u._home_root=lambda:self.home;self.u._known_folders=lambda:{'documents':self.docs,'desktop':self.desktop}
    def test_allowed(self):
        self.assertEqual(self.g.read_text('outputs/ok.txt'),'ok');self.assertEqual(self.u.home_read_text('Documents/ok.txt'),'ok');self.assertEqual(self.o.path('outputs/ok.txt'),self.out/'ok.txt');self.assertEqual(self.u._doc_path('report.docx'),self.docs/'report.docx')
    def test_create(self):
        self.u.home_write_text('Desktop/test.txt','سلام');self.assertEqual((self.desktop/'test.txt').read_text(encoding='utf-8'),'سلام')
    def test_sensitive(self):
        for f in ('.ssh/dummy','AppData/test','Documents/.env','Documents/.git/config'):
            with self.assertRaises(ValueError):self.u._home_path(f)
    def test_workspace(self):
        for m in (self.g.safe,self.o.path):
            with self.assertRaises(ValueError):m('data/qad.sqlite')
    def test_traversal(self):
        with self.assertRaises(ValueError):self.u._home_path('Documents/../.ssh/dummy')
    def test_overwrite(self):
        with self.assertRaises(ValueError):self.u.home_write_text('Documents/ok.txt','bad',True)
        self.assertEqual((self.docs/'ok.txt').read_text(),'ok')
    def test_symlink(self):
        link=self.out/'link'
        try:link.symlink_to(self.secret/'dummy')
        except OSError:self.skipTest('Symlink permission unavailable')
        with self.assertRaises(ValueError):self.g.safe(link)
        self.assertNotIn('link',[x['name'] for x in json.loads(self.g.list_files())])
    def test_hardlink(self):
        link=self.docs/'hard.txt'
        try:os.link(self.secret/'dummy',link)
        except OSError:self.skipTest('Hardlink unavailable')
        with self.assertRaises(ValueError):self.u._home_path(link)
    def test_device_names(self):
        for name in ('NUL.txt','COM1.txt','x:stream','file.','file ','CONIN$','CONOUT$'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):self.u._home_path(self.docs/name)
    def test_output_import(self):
        self.assertEqual(self.u._output_path('ok.txt'),self.out/'ok.txt')
        with self.assertRaises(ValueError):self.u._output_path('../data/qad.sqlite')
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
