import os,json,unittest
import app,access
from unittest.mock import patch
import test_selfcontrol7 as fixtures
try:import cabinet7 as cab
except ImportError:cab=None

class CabinetTest(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(cab,'cabinet7 missing')
        self.f=fixtures.Selfcontrol7Test();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def get(self,who,status=200,q=None):
        with app.connect() as c:code,data=cab.get(c,self.f.u[who],'/api/cabinet7',q or {})
        self.assertEqual(code,status,data);return data
    def test_scoped_profile_and_other_member(self):
        a=self.f.create();self.f.create('m2',self.f.b)
        data=self.get('m1');o=data['organizations'][0];self.assertEqual(o['id'],self.f.a);self.assertEqual(o['title'],'SYNTH-A')
        self.assertNotIn('SYNTH-B',json.dumps(data));self.assertTrue(o['membership']['active']);self.assertEqual([x['id'] for x in data['actions']],[a['id']])
        self.assertEqual(self.get('ro')['actions'],[]);self.get('apu',403)
    def test_partial_scope_no_profile_finances_or_former_rep(self):
        with app.connect() as c:
            c.execute("UPDATE membership_representatives7 SET scopes='[\"selfcontrol\"]' WHERE login='m1'")
            c.execute("UPDATE membership_representatives7 SET revoked_at=? WHERE login='ro'",(access.now(),))
        o=self.get('m1')['organizations'][0];self.assertEqual(o['title'],f'Организация №{self.f.a}');self.assertIsNone(o['profile']);self.assertIsNone(o['membership']);self.assertIsNone(o['financial']);self.assertEqual(o['representatives'],[])
        self.assertNotIn('SYNTH-A',json.dumps(o))
        with app.connect() as c:c.execute("UPDATE membership_current7 SET active=0 WHERE org_id=?",(self.f.a,))
        self.get('m1',403)
    def test_confirmed_only_finance_and_nrs(self):
        with app.connect() as c:
            for reg,owner,confirmed,data in [(20,self.f.a,True,{'period':'2027','accrued':'10','paid':'5'}),(20,self.f.a,False,{'period':'HIDDEN-UNVERIFIED','paid':'99'}),(20,self.f.b,True,{'period':'PRIVATE-B','paid':'77'}),(9,self.f.a,True,{'nrs_number':'NRS-1','specialty':'Учебная'})]:
                rid=app.create(c,{'registry':reg,'title':'Учебный факт','source':'PRIVATE-SOURCE','data':{'organization':owner,**data}})
                if confirmed:c.execute("UPDATE entries SET status='Подтверждено' WHERE id=?",(rid,))
        d=self.get('m1');o=d['organizations'][0];self.assertEqual(o['financial']['dues'][0]['paid'],'5.00');self.assertEqual(o['profile']['nrs'][0]['nrs_number'],'NRS-1')
        for s in ('HIDDEN-UNVERIFIED','PRIVATE-B','PRIVATE-SOURCE'):self.assertNotIn(s,json.dumps(d))
    def test_current_representatives_only_and_old_mode(self):
        self.assertIn('ro',[r['login'] for r in self.get('m1')['organizations'][0]['representatives']])
        with app.connect() as c:c.execute("UPDATE membership_representatives7 SET revoked_at=? WHERE login='ro'",(access.now(),))
        self.assertNotIn('ro',[r['login'] for r in self.get('m1')['organizations'][0]['representatives']])
        with patch.dict(os.environ,{'GUILD_PART07':'0'}):self.get('m1',403)

if __name__=='__main__':unittest.main()
