import unittest, tempfile, importlib.util
from pathlib import Path
from unittest.mock import patch
import install_core as i, runtime_download as d
spec=importlib.util.spec_from_file_location('precheck',Path(__file__).with_name('PRECHECK-RC26.py'))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
class Tests(unittest.TestCase):
    def test_build(self):
        self.assertTrue(i.build_matches('version: 0.9.0-dev (build 12189, commit 80d2c0c2c)','12189'))
        self.assertTrue(i.build_matches('version: 12708 (abcd)','12708'))
        self.assertTrue(i.build_matches('build: 12708','12708'))
        self.assertFalse(i.build_matches('build 127080','12708'))
        self.assertFalse(i.build_matches('build 12189','12708'))
    def test_cuda_digest_mismatch(self):
        name=f'llama-{d.TAG}-bin-win-cuda-12.4-x64.zip'
        rel={'tag_name':d.TAG,'assets':[{'name':name,'digest':'sha256:'+'a'*64,'browser_download_url':'https://example.com'}]}
        with tempfile.TemporaryDirectory() as t,patch.object(d,'api',return_value=rel),patch.object(d,'download') as download:
            with self.assertRaisesRegex(RuntimeError,'attestation'):d.runtime('cuda',Path(t))
            download.assert_not_called()
    def report(self,url='https://files.pythonhosted.org/test/abc-1-py3-none-any.whl',sha='a'*64):
        return {'install':[{'metadata':{'name':'abc','version':'1'},'download_info':{'url':url,'archive_info':{'hashes':{'sha256':sha}}}}]}
    def test_wheel_hashes(self):
        self.assertEqual(p.summarize(self.report(),'abc==1')['resolved'],1)
    def test_missing_hash(self):
        with self.assertRaises(ValueError):p.summarize(self.report(sha=''),'abc==1')
    def test_untrusted_url(self):
        with self.assertRaises(ValueError):p.summarize(self.report(url='https://example.com/abc.whl'),'abc==1')
    def test_missing_distribution(self):
        with self.assertRaises(ValueError):p.summarize(self.report(),'abc==1\ndef==2')
if __name__=='__main__':unittest.main(verbosity=2)
