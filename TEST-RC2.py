import unittest,tempfile,zipfile,hashlib,sys
from pathlib import Path
from unittest.mock import patch
import runtime_download as d
class Tests(unittest.TestCase):
 def test_hash_and_resume(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a';p.write_bytes(b'valid');h=hashlib.sha256(b'valid').hexdigest()
   with patch.object(d.subprocess,'run') as run:
    self.assertEqual(d.download('https://example.com',p,h),p);run.assert_not_called()
 def test_bad_digest(self):
  with self.assertRaises(ValueError):d.download('https://example.com',Path('unused'),'bad')
 def test_zip_traversal(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);z=p/'x.zip'
   with zipfile.ZipFile(z,'w') as f:f.writestr('../bad','x')
   (p/'out').mkdir()
   with self.assertRaises(ValueError):d.unpack(z,p/'out')
 def test_backend(self):self.assertEqual(d.backend('vulkan'),'vulkan')
 def test_corrupt_download(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a'
   def fake(args,**kw):Path(args[args.index('--output')+1]).write_bytes(b'bad')
   with patch.object(d.subprocess,'run',side_effect=fake):
    with self.assertRaises(RuntimeError):d.download('https://example.com',p,'a'*64)
   self.assertFalse(p.exists())
 def test_runtime_selection(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);asset='llama-'+d.TAG+'-bin-win-cpu-x64.zip';z=p/'sample.zip'
   with zipfile.ZipFile(z,'w') as f:f.writestr('llama-server.exe',b'sample')
   with patch.object(d,'api',return_value={'tag_name':d.TAG,'assets':[{'name':asset,'digest':'sha256:'+'a'*64,'browser_download_url':'https://example.com'}]}),patch.object(d,'download',return_value=z):
    dest=d.runtime('cpu',p);self.assertTrue((dest/'llama-server.exe').exists())
if __name__=='__main__':unittest.main()
