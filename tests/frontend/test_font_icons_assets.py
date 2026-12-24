"""Pinned offline font/icon assets, exact static routes and independent byte hashes."""
import hashlib,json,re,unittest,os,threading,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from frontend_paths import FRONTEND_ROOT, web_file
import suite
class FontIconAssets(unittest.TestCase):
 def test_assets_and_whitelist(self):
  p=web_file('vendor/font-icons-provenance.json');data=json.loads(p.read_text(encoding='utf-8'));self.assertEqual(data['sources']['golos']['version'],'5.3.1');self.assertEqual(data['sources']['tabler']['version'],'3.61.0');self.assertEqual(data['sources']['golos']['license'],'OFL-1.1');self.assertEqual(data['sources']['tabler']['license'],'MIT')
  for name,meta in data['files'].items():
   b=web_file('vendor/'+name).read_bytes();self.assertEqual(len(b),meta['bytes']);self.assertEqual(hashlib.sha256(b).hexdigest(),meta['sha256'])
  fonts=[n for n in data['files'] if n.endswith('.woff2')];self.assertEqual(len(fonts),4)
  for name in fonts:
   self.assertEqual(web_file('vendor/'+name).read_bytes()[:4],b'wOF2');self.assertEqual(suite.PART02_ASSETS['/vendor/'+name],('vendor/'+name,'font/woff2'))
  self.assertEqual(suite.PART02_ASSETS['/vendor/tabler-icons-3.61.0.js'][0],'vendor/tabler-icons-3.61.0.js')
  self.assertNotIn('/vendor/*',suite.PART02_ASSETS);self.assertNotIn('/vendor/../suite.py',suite.PART02_ASSETS)
  self.assertIn('SIL OPEN FONT LICENSE',web_file('vendor/golos-text-OFL.txt').read_text(encoding='utf-8').upper());self.assertIn('MIT License',web_file('vendor/tabler-icons-LICENSE.txt').read_text(encoding='utf-8'))
  self.assertGreaterEqual(len(data['icons']),20);self.assertLess(len(data['icons']),60)
 def test_loopback_exact_asset_bytes_and_headers(self):
  # No database/authentication or public network: the real handler serves local static assets.
  with patch.dict(os.environ,{'GUILD_PART05':'1'}):
   server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   base='http://127.0.0.1:'+str(server.server_port)
   try:
    for name in sorted((FRONTEND_ROOT/'vendor').glob('golos-*.woff2')):
     with urllib.request.urlopen(base+'/vendor/'+name.name,timeout=5) as r:self.assertEqual(r.headers.get_content_type(),'font/woff2');self.assertEqual(r.read(),name.read_bytes())
    with urllib.request.urlopen(base+'/vendor/tabler-icons-3.61.0.js',timeout=5) as r:self.assertEqual(r.headers.get_content_type(),'application/javascript');self.assertEqual(r.read(),web_file('vendor/tabler-icons-3.61.0.js').read_bytes())
    for missing in ('/vendor/not-allowed.woff2','/vendor/font-icons-provenance.json','/vendor/../suite.py'):
     with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(base+missing,timeout=5)
     self.assertEqual(err.exception.code,404)
   finally:server.shutdown();server.server_close();thread.join(timeout=5)
if __name__=='__main__':unittest.main()
