import base64,datetime,hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,portal,organization as org,access,membership7_access as policy,documents6,tasks6,authority_r
try:import selfcontrol7 as sc
except ImportError:sc=None

class Selfcontrol7Test(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(sc,'selfcontrol7 backend missing')
        self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'synthetic.sqlite'
        self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
        e=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART06':'1','GUILD_PART07':'0'});e.start();self.addCleanup(e.stop)
        access.init();documents6.init();tasks6.init();self.u={}
        for login,role in [('m1','member'),('m2','member'),('ro','member'),('apu','apu'),('review','apu'),('foreign','apu'),('kau','kau'),('pres','president'),('uit','uit')]:
            portal.add_user(login,role,'synthetic-password-'+login);self.u[login]={'login':login,'role':role}
        with app.connect() as c:
            self.a=org.seed(c,'SYNTH-A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено','member_status':'Действующий','member_since':'2026-01-01','member_decision':'Учебное-A','level_vv':1,'level_odo':1})
            self.b=org.seed(c,'SYNTH-B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','quality':'подтверждено','member_status':'Действующий','member_since':'2026-01-01','member_decision':'Учебное-B','level_vv':1,'level_odo':1})
            for login,id,write in [('m1',self.a,1),('m2',self.b,1),('ro',self.a,0)]:c.execute('INSERT INTO member_accounts VALUES(?,?,?)',(login,id,write))
            for login,id in [('m1',self.a),('m2',self.b),('ro',self.a),('apu',self.a),('review',self.a),('foreign',self.b),('kau',self.a)]:
                access.seed_assignment(c,login,self.u[login]['role'],'organization',id,approve=login=='review')
            for login in ('pres','uit'):access.seed_assignment(c,login,self.u[login]['role'],'global',None)
            authority_r.seed(c,'review','apu','tasks_issue','organization',self.a,basis='Учебная компетенция выдачи поручений по самоконтролю')
        os.environ['GUILD_PART07']='1';policy.init();sc.init()
        with app.connect() as c:policy.seed_existing(c)
    def call(self,who,path='',d=None,q=None,status=200):
        with app.connect() as c:
            result=sc.get(c,self.u[who],'/api/selfcontrol7'+path,q or {}) if d is None else sc.post(c,self.u[who],'/api/selfcontrol7'+path,d)
        self.assertEqual(result[0],status,result[1]);return result[1]
    def create(self,who='m1',org_id=None,v=None,status=201):
        return self.call(who,d={'org_id':org_id or self.a,'period_start':'2026-01-01','period_end':'2026-12-31','deadline':'2027-01-31','template_version':v or self.call(who,'/templates')['current_version']},status=status)
    def action(self,who,r,a,status=200,**fields):
        return self.call(who,f'/{r["id"]}/action',{'action':a,'version':r['version'],'reason':'Учебное основание',**fields},status=status)
    def attach(self,who,r,qid=None,name='proof.txt',content=b'SYNTHETIC-EVIDENCE',status=200):
        return self.call(who,f'/{r["id"]}/files',{'version':r['version'],'question_id':qid or r['questions'][0]['id'],'name':name,'mime':'text/plain','content_b64':base64.b64encode(content).decode(),'reason':'Учебное основание'},status=status)
    def answers(self,r,proof=None):
        return {q['id']:{'answer':'no' if i==0 else 'unknown','reason':'Учебный комментарий','evidence_ids':[proof] if i==0 and proof else []} for i,q in enumerate(r['questions'])}
    def submitted(self):
        r=self.attach('m1',self.create());r=self.action('m1',r,'save',answers=self.answers(r,r['files'][0]['id']));return self.action('m1',r,'submit')
    def assigned(self):
        r=self.submitted();return self.action('apu',self.call('apu',f'/{r["id"]}'),'assign',reviewer=self.u['review'])
    def test_scope_and_current_revocation(self):
        a=self.create();b=self.create('m2',self.b);self.create('m1',self.b,status=404);self.create('ro',status=403)
        self.call('m1',f'/{b["id"]}',status=404);self.call('foreign',f'/{a["id"]}',status=404)
        self.assertEqual(self.call('m1')['total'],1);self.assertEqual(self.call('ro')['total'],1);self.assertEqual(self.call('pres')['total'],2)
        self.call('uit',status=403);self.action('ro',a,'save',status=403,answers={})
        with app.connect() as c:c.execute("UPDATE membership_representatives7 SET revoked_at=? WHERE login='m1'",(access.now(),))
        self.call('m1',f'/{a["id"]}',status=403)
        with app.connect() as c:c.execute("UPDATE membership_current7 SET active=0 WHERE org_id=?",(self.a,))
        self.call('ro',f'/{a["id"]}',status=403);self.assertEqual(self.call('m2')['total'],1)
    def test_snapshot_return_and_resubmit(self):
        r=self.create();v=r['version'];self.action('m1',r,'submit',status=409)
        r=self.attach('m1',r);f=r['files'][0];self.action('m1',{'id':r['id'],'version':v},'save',status=409,answers={})
        r=self.action('m1',r,'save',answers=self.answers(r,f['id']));r=self.action('m1',r,'submit')
        old=r['submissions'][0];self.assertEqual(old['answers'][r['questions'][0]['id']]['answer'],'no');self.assertEqual(old['files'][0]['sha256'],hashlib.sha256(b'SYNTHETIC-EVIDENCE').hexdigest())
        self.action('m1',r,'save',status=403,answers={});self.action('m1',r,'submit',status=403)
        a=self.action('apu',self.call('apu',f'/{r["id"]}'),'assign',reviewer=self.u['review'])
        self.action('apu',a,'review',status=403);a=self.action('review',a,'return')
        r=self.call('m1',f'/{a["id"]}');self.assertEqual(r['state'],'returned')
        answers=self.answers(r);answers[r['questions'][0]['id']]['answer']='yes'
        r=self.action('m1',r,'save',answers=answers);r=self.action('m1',r,'submit')
        self.assertEqual(r['submissions'][0],old);self.assertEqual(len(r['submissions']),2)
        a=self.action('review',self.call('review',f'/{r["id"]}'),'review');self.assertEqual(a['state'],'reviewed')
    def test_template_revision_and_invalid_answers(self):
        templates=self.call('m1','/templates');versions=templates['items'];self.assertGreaterEqual(len(versions),2)
        old=self.create(v=versions[0]['version']);other=self.create(v=templates['current_version'],org_id=self.a,status=409)
        q=old['questions'][0]['id'];self.action('m1',old,'save',status=400,answers={q:{'answer':'not_applicable','reason':'','evidence_ids':[]}})
        self.action('m1',old,'save',status=400,answers={'FAKE':{'answer':'yes','reason':'','evidence_ids':[]}})
        self.assertEqual(self.call('m1',f'/{old["id"]}')['questions'],old['questions'])
    def test_evidence_cross_id_and_integrity(self):
        a=self.attach('m1',self.create());b=self.attach('m2',self.create('m2',self.b));id=b['files'][0]['id']
        self.call('m1',f'/{a["id"]}/files/{id}',status=404)
        self.action('m1',a,'save',status=404,answers=self.answers(a,id));self.attach('m1',a,name='../bad.txt',status=400)
        self.assertEqual(self.call('m1',f'/{a["id"]}/files/{a["files"][0]["id"]}'),b'SYNTHETIC-EVIDENCE')
        with app.connect() as c:c.execute('UPDATE selfcontrol_files7 SET content=? WHERE id=?',(b'tampered',a['files'][0]['id']))
        self.call('m1',f'/{a["id"]}/files/{a["files"][0]["id"]}',status=409)
    def test_manual_referral_narrow_and_no_sanction(self):
        r=self.assigned();r=self.action('review',r,'review');q=r['questions'][0]['id'];fid=r['files'][0]['id']
        self.assertEqual(r['referrals'],[]);self.assertEqual(self.call('kau','/referrals')['items'],[])
        self.action('apu',r,'refer',question_id=q,evidence_ids=[fid],specialist=self.u['kau'],status=403)
        self.action('review',r,'refer',question_id=q,evidence_ids=[fid],specialist=self.u['foreign'],status=403)
        a=self.action('review',r,'refer',question_id=q,evidence_ids=[fid],specialist=self.u['kau'])
        self.assertEqual(a['state'],'reviewed');self.assertEqual(a['referrals'][0]['state'],'prepared')
        self.assertEqual(len(self.call('kau','/referrals')['items']),1);self.call('kau',f'/{r["id"]}',status=404)
        self.assertEqual(self.call('kau',f'/{r["id"]}/files/{fid}'),b'SYNTHETIC-EVIDENCE')
        self.assertEqual(self.call('m1',f'/{r["id"]}')['referrals'],[])
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM business_tasks6').fetchone()[0],0)
            c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='kau'",(access.now(),))
        self.call('kau','/referrals',status=403)
    def test_referral_only_selected_proof_and_task_later(self):
        r=self.attach('m1',self.create());r=self.attach('m1',r,name='second.txt',content=b'SECOND-PROOF')
        first,second=[f['id'] for f in r['files']];q=r['questions'][0]['id'];answers=self.answers(r,first);answers[q]['evidence_ids'].append(second)
        r=self.action('m1',r,'save',answers=answers);r=self.action('m1',r,'submit')
        candidates=self.call('apu',f'/{r["id"]}/candidates');self.assertIn(self.u['review'],candidates['reviewers']);self.assertNotIn(self.u['foreign'],candidates['specialists'])
        r=self.action('apu',self.call('apu',f'/{r["id"]}'),'assign',reviewer=self.u['review'])
        r=self.action('review',r,'review');public=self.call('m1',f'/{r["id"]}')['version']
        r=self.action('review',r,'refer',question_id=q,evidence_ids=[first],specialist=self.u['kau'])
        ref=r['referrals'][0]
        self.assertEqual(self.call('m1',f'/{r["id"]}')['version'],public)
        specialist=self.call('kau','/referrals')['items'][0];self.assertEqual(specialist['answer']['evidence_ids'],[first])
        self.call('kau',f'/{r["id"]}/files/{second}',status=404)
        n=self.call('kau','/notices');self.assertEqual(n['unread'],1);self.assertEqual(self.call('kau',f'/notices/{n["items"][0]["id"]}/read',{})['unread'],0)
        self.action('review',r,'link_task',referral_id=ref['id'],task_id=99,status=404)
        with app.connect() as c:
            code,d=documents6.post(c,self.u['review'],'/api/documents6',{'kind':'internal','template':'instruction','service':'apu','title':'Учебное поручение','body':'Рассмотреть предоставленное замечание','deadline':'2027-01-31','links':[{'registry':1,'entry_id':self.a}]});self.assertEqual(code,201,d)
            code,d=documents6.post(c,self.u['review'],f'/api/documents6/{d["id"]}/action',{'action':'register','version':d['version'],'reason':'Учебное основание'});self.assertEqual(code,200,d)
            code,t=tasks6.post(c,self.u['review'],'/api/tasks6',{'doc_id':d['id'],'executor':self.u['kau'],'controller':self.u['apu'],'coexecutors':[],'deadline':'2027-01-31','description':'Рассмотреть доказательство самоконтроля','reason':'Учебное основание'});self.assertEqual(code,201,t)
        r=self.action('review',r,'link_task',referral_id=ref['id'],task_id=t['id']);self.assertEqual(r['referrals'][0]['task_id'],t['id'])
        self.assertEqual(self.call('kau','/referrals')['items'][0]['state'],'task_linked')
    def test_sealed_proof_and_returned_draft_privacy(self):
        r=self.assigned();r=self.action('review',r,'return')
        m=self.call('m1',f'/{r["id"]}');m=self.attach('m1',m,name='private.txt',content=b'PRIVATE-DRAFT-EVIDENCE')
        pid=m['files'][-1]['id'];a=self.call('apu',f'/{r["id"]}')
        self.assertNotIn('private.txt',json.dumps(a,ensure_ascii=False))
        self.assertNotIn(pid,[f['id'] for f in a['files']]);self.call('apu',f'/{r["id"]}/files/{pid}',status=404)
        fid=m['submissions'][0]['files'][0]['id'];other=b'REPLACED'
        with app.connect() as c:c.execute('UPDATE selfcontrol_files7 SET content=?,size=?,sha256=? WHERE id=?',(other,len(other),hashlib.sha256(other).hexdigest(),fid))
        self.call('m1',f'/{r["id"]}/files/{fid}',status=409)
        self.call('apu',f'/{r["id"]}/files/{fid}',status=409)
    def test_old_marker_denies(self):
        with patch.dict(os.environ,{'GUILD_PART07':'0'}):self.call('pres',status=403)

if __name__=='__main__':unittest.main()
