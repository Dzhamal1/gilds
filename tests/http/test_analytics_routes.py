"""Loopback HTTP analytics access and legacy-mode compatibility."""
import json
import os
import unittest

import app, part6_launch, test_part06_routes


class AnalyticsRoutes(unittest.TestCase):
    def setUp(self):
        self.fixture=test_part06_routes.Part06Routes()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.call=self.fixture.call
        self.ok=self.fixture.ok

    def test_local_chart_asset_exact_whitelist(self):
        import hashlib
        path='/vendor/echarts.common-6.1.0.min.js'
        code, data=self.call(path)
        self.assertEqual(code, 200)
        self.assertEqual(hashlib.sha256(data).hexdigest(), '61f13280aba3161f77fc801bf5f9c786f55f10432153a0683fc5cc0700b013d5')
        self.assertEqual(self.call('/design.css')[0],200)
        self.assertEqual(self.call('/vendor/unknown.js')[0],404)
        self.assertEqual(self.call('/vendor/echarts.common-5.6.0.min.js')[0],404)
        self.assertEqual(self.call('/vendor/echarts-LICENSE.txt')[0],404)

    def test_scoped_http_surface_and_old_mode(self):
        path='/api/workspace5/analytics'
        self.assertEqual(self.call(path)[0],401)
        self.assertEqual(self.call(path,body={})[0],404)
        with app.connect() as c:
            rows={x['label']:x for x in part6_launch.seed(c)}
        row=rows['АПУ А / КАУ Б']
        token=self.ok('/api/login',body={'login':row['login'],'password':row['password']})['token']
        self.assertEqual(self.ok(path+'?period=7',token)['role'],'apu')
        for q in ('period=', 'period=7&period=', 'direction=', 'role=president', 'id=1', 'period=31', 'direction=bogus'):
            self.assertEqual(self.call(path+'?'+q,token)[0],400,q)
        next_token=self.ok('/api/access/switch',token,{'role':'kau'})['token']
        self.assertEqual(self.call(path,token)[0],401)
        self.assertEqual(self.ok(path+'?period=30',next_token)['role'],'kau')
        self.assertEqual(self.call('/api/workspace5/dashboard',next_token)[0],200)
        os.environ.pop('GUILD_PART06',None)
        os.environ['GUILD_PART05']='1'
        self.assertEqual(self.call(path,next_token)[0],404)
        self.assertEqual(self.call('/api/workspace5/dashboard',next_token)[0],200)


if __name__=='__main__':
    unittest.main()
