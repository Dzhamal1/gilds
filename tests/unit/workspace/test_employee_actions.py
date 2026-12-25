"""E1.1: очередь показывает лишь доступные следующие действия и точные сроки."""
import datetime as dt
import unittest
from unittest.mock import patch
import employee_actions as ea

class EmployeeActionsTests(unittest.TestCase):
    def setUp(self):
        self.at=dt.date(2026,12,25)
    def test_deadlines_and_closed_or_read_only_rows(self):
        rule=ea.Rule('tasks6','Поручение','task','/api/tasks6',{'report':'Предоставить отчёт'},'none',deadline={'report':'deadline'})
        rows=[{'id':i,'title':'Учебное поручение','state':'in_progress','deadline':due,'capabilities':{'report':True}} for i,due in enumerate(('2026-12-24','2026-12-25','2027-01-01','2027-01-02','2026-02-31',None),1)]
        rows += [dict(rows[0],id=7,state='closed'),dict(rows[0],id=8,capabilities={'report':False}),dict(rows[0],id=9,capabilities={'report':'true'})]
        got=[ea.action_item(rule,r,self.at) for r in rows]
        self.assertEqual([x['category'] for x in got[:6]],['overdue','today','soon','later','unknown','unknown'])
        self.assertEqual(got[0]['reason'],'Предоставить отчёт')
        self.assertEqual(got[0]['section'],'tasks6')
        self.assertEqual(got[0]['deadline'],'2026-12-24')
        self.assertEqual(got[4]['deadline'],None)
        self.assertEqual(got[6:],[None,None,None])
    def test_shape_does_not_expose_detail_or_unrelated_deadline(self):
        rule=ea.Rule('finance11-review','Сверка','financial','/finance',{'confirm':'Подтвердить'},'none',entity='reconciliations')
        item=ea.action_item(rule,{'id':3,'state':'submitted','capabilities':['confirm','view'],'deadline':'2026-12-01','title':'Доступная сверка','raw_secret':'PRIVATE'},self.at)
        self.assertEqual(set(item),{'section','id','title','state','deadline','category','reason','actions','section_title','initial_filter'})
        self.assertEqual(item['initial_filter'],{'entity':'reconciliations'})
        self.assertEqual(item['deadline'],None)
        self.assertNotIn('PRIVATE',str(item))
    def test_inspection_timestamp_and_notice_stage(self):
        rule=next(x for x in ea.RULES if x.section=='control9-inspections')
        projected={'id':1,'state':'in_progress','end':'2026-12-24T20:00:00+00:00','capabilities':{'complete':True}}
        item=ea.action_item(rule,projected,self.at)
        self.assertEqual(item['deadline'],'2026-12-24')
        self.assertEqual(item['category'],'overdue')
        projected['end']='2026-12-25T01:00:00+03:00'
        self.assertEqual(ea.action_item(rule,projected,self.at)['deadline'],'2026-12-24')
        projected['end']='2026-12-24T20:00:00'
        self.assertEqual(ea.action_item(rule,projected,self.at)['category'],'unknown')
        generic={'id':2,'state':'preparing','program_version':1,'notice':{'state':'queued'},'capabilities':{'notice_prepare':True,'notice_queue':True,'notice_transmit':True,'notice_deliver':True}}
        item=ea.action_item(rule,generic,self.at)
        self.assertEqual(item['actions'],['notice_transmit'])
        generic['notice']['state']='acknowledged'
        self.assertIsNone(ea.action_item(rule,generic,self.at))
    def test_selfcontrol_reassignment_only_when_reviewer_no_longer_valid(self):
        class Module:
            @staticmethod
            def get(c,u,path,q):
                if path=='/api/selfcontrol7':return 200,{'items':[{'id':1,'state':'submitted'}],'next_after':None}
                return 200,{'id':1,'org_id':2,'state':'submitted','capabilities':{'assign':True},'reviewer':{'login':'assigned','role':'apu'}}
            staff_scope=staticmethod(lambda c,u,org_id,approve: False)
        rule=next(x for x in ea.RULES if x.section=='selfcontrol7')
        with patch.object(ea,'import_module',return_value=Module):
            self.assertEqual(list(ea.read_actions(None,{},rule,self.at))[0]['actions'],['assign'])
        Module.staff_scope=staticmethod(lambda c,u,org_id,approve: True)
        with patch.object(ea,'import_module',return_value=Module):
            self.assertEqual(list(ea.read_actions(None,{},rule,self.at)),[])
    def test_monitor_resolve_is_not_queued_without_native_closure_evidence(self):
        rule=next(x for x in ea.RULES if x.section=='monitor13-findings')
        self.assertIsNone(ea.action_item(rule,{'id':1,'state':'in_review','capabilities':{'resolve':True}},self.at))
    def test_scoped_pagination_and_detail_revalidation(self):
        class Module:
            @staticmethod
            def get(c,u,path,q):
                if path=='/items':
                    return 200,{'items':[{'id':1},{'id':2}], 'total':2,'next_cursor':None}
                if path=='/items/1':return 200,{'id':1,'state':'draft','capabilities':{'approve':True}}
                return 404,{'error':'Запись недоступна'}
        rule=ea.Rule('test','Проверка','fake','/items',{'approve':'Проверить'},'cursor',detail=True)
        with patch.object(ea,'import_module',return_value=Module):
            got=list(ea.read_actions(None,{},rule,self.at))
        self.assertEqual([x['id'] for x in got],[1])
    def test_cursor_walk_uses_next_cursor_not_raw_ids(self):
        calls=[]
        class Module:
            @staticmethod
            def get(c,u,path,q):
                calls.append(q)
                return (200,{'items':[{'id':1,'state':'draft','capabilities':{'approve':True}}],'next_cursor':7,'total':2}) if 'cursor' not in q else (200,{'items':[{'id':2,'state':'draft','capabilities':{'approve':True}}],'next_cursor':None,'total':2})
        rule=ea.Rule('test','Проверка','fake','/items',{'approve':'Проверить'},'cursor')
        with patch.object(ea,'import_module',return_value=Module):
            self.assertEqual([x['id'] for x in ea.read_actions(None,{},rule,self.at)],[1,2])
        self.assertEqual(calls[-1]['cursor'],['7'])

class EmployeeActionsPart13Tests(unittest.TestCase):
    def test_seeded_scope_and_queue_route(self):
        import json, os, pathlib, tempfile, threading
        import app, wizard, suite, portal, workspace5, analytics
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, build_opener, ProxyHandler
        from urllib.error import HTTPError

        old=app.DB
        self.addCleanup(setattr,app,'DB',old)
        with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{},clear=False):
            work=wizard.prepare(pathlib.Path(t));db,creds=wizard.init_part13(work);wizard.bind(db,part13=True)
            users={x['label']:x for x in creds}
            http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            base='http://127.0.0.1:'+str(http.server_port)
            opener=build_opener(ProxyHandler({}))
            def call(path,token='',body=None):
                req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
                try:
                    with opener.open(req,timeout=10) as r:return r.status,json.loads(r.read())
                except HTTPError as e:
                    with e:return e.code,json.loads(e.read())
            def login(label):
                x=users[label];code,result=call('/api/login',body={'login':x['login'],'password':x['password']})
                self.assertEqual(code,200,label)
                return result['token']
            def queue(label):
                token=login(label);code,d=call('/api/workspace5/actions',token)
                self.assertEqual(code,200,(label,d));self.assertEqual(d['total'],len(d['items']))
                code,dash=call('/api/workspace5/dashboard',token)
                self.assertEqual(code,200);self.assertEqual(dash['action_count'],d['total']);self.assertEqual(dash['action_items'],d['items'][:8])
                self.assertIn('action6',{r['section'] for r in dash['registries']})
                code,ana=call('/api/workspace5/analytics?period=current',token)
                self.assertEqual(code,200);self.assertEqual(ana['snapshot']['action_items'],d['items'][:8])
                self.assertIn('employee_actions',ana['snapshot'])
                self.assertEqual(call('/api/workspace5/actions?role=president',token)[0],400)
                return token,d['items']
            try:
                self.assertEqual(call('/api/workspace5/actions')[0],401)
                a,ai=queue('ДК А — секретарь');b,bi=queue('ДК Б — секретарь')
                da={r['id'] for r in ai if r['section']=='discipline10-cases'};dbb={r['id'] for r in bi if r['section']=='discipline10-cases'}
                self.assertTrue(da and dbb and da.isdisjoint(dbb))
                self.assertEqual(call('/api/discipline10/cases/'+str(next(iter(dbb))),a)[0],404)
                self.assertEqual(call('/api/discipline10/cases/'+str(next(iter(da))),b)[0],404)
                _,member=queue('Член А')
                self.assertTrue(any(r['section']=='control9-inspections' and 'notice_acknowledge' in r['actions'] for r in member))
                _,kau=queue('КАУ Б')
                self.assertTrue(any(r['section']=='risks8' and 'verify' in r['actions'] for r in kau))
                _,pres=queue('Президент')
                self.assertTrue(any(r['section']=='monitor13-findings' and 'acknowledge' in r['actions'] for r in pres))
                self.assertTrue(any(r['section']=='finance11-review' and r['initial_filter']=={'entity':'fund-acts'} for r in pres))
                _,apu=queue('АПУ А')
                self.assertTrue(any(r['section']=='selfcontrol7' and 'assign' in r['actions'] for r in apu))
                _,uit=queue('УИТ')
                self.assertTrue(any(r['section']=='monitor13-findings' and 'acknowledge' in r['actions'] for r in uit))
                self.assertTrue({'membership7','documents6','tasks6','governance12-execution'}<={r['section'] for r in apu})
                # В учебном наборе заявка организации А и договор 13
                # подлежат проверке отдельными, а не собственными авторами.
                apu_reviewer,ar=queue('АПУ А — второй проверяющий')
                org_rows=[r for r in ar if r['section']=='organizations']
                self.assertTrue(org_rows)
                for r in org_rows:
                    code,card=call('/api/organizations/'+str(r['id']),apu_reviewer)
                    self.assertEqual(code,200)
                    self.assertTrue(any(x['state']=='pending' and (x['can_review'] or x.get('can_disposition')) for x in card['requests']))
                    self.assertIn('Заявки',r['reason'])
                self.assertFalse(any(r['section']=='organizations' for r in apu))
                _,apu_b=queue('АПУ Б')
                self.assertFalse(any(r['section']=='organizations' and r['id'] in {x['id'] for x in org_rows} for r in apu_b))
                kau_reviewer,kr=queue('КАУ А — второй проверяющий')
                reviews=[r for r in kr if r['section']=='contracts' and 'review' in r['actions']]
                self.assertTrue(reviews)
                for r in reviews:
                    code,card=call('/api/contracts/'+str(r['id']),kau_reviewer)
                    self.assertEqual(code,200)
                    self.assertTrue(card['capabilities']['review'])
                    self.assertEqual(card['workflow'],'submitted')
                _,kau_author=queue('КАУ А')
                self.assertFalse(any(r['section']=='contracts' and r['id'] in {x['id'] for x in reviews} for r in kau_author))
                self.assertFalse(any(r['section']=='contracts' and r['id'] in {x['id'] for x in reviews} for r in kau))
                self.assertFalse(any(r['section'] in {'organizations','contracts','objects'} for r in pres))
                # Автор КАУ создаёт действующее предложение по подтверждённому
                # договору, второй КАУ только после этого получает следующий шаг.
                author_token=login('КАУ А')
                code,card_list=call('/api/contracts',author_token)
                self.assertEqual(code,200)
                candidate=next(r for r in card_list['items'] if r['workflow']=='confirmed')
                path='/api/contracts/'+str(candidate['id'])
                code,card=call(path,author_token);self.assertEqual(code,200)
                price=card['data']['price']
                proposal={'version':card['version'],'kind':'terms','changes':{'price':'1234567.89'},'reason':'Учебное предложение'}
                code,changed=call(path+'/changes',author_token,proposal);self.assertEqual(code,200,changed)
                req=changed['requests'][-1]
                self.assertEqual(changed['data']['price'],price)
                _,author_rows=queue('КАУ А')
                self.assertFalse(any(r['id']==candidate['id'] and r['section']=='contracts' and 'changes_review' in r['actions'] for r in author_rows))
                _,review_rows=queue('КАУ А — второй проверяющий')
                change_row=next(r for r in review_rows if r['id']==candidate['id'] and r['section']=='contracts')
                self.assertIn('changes_review',change_row['actions'])
                self.assertIn('Изменения и допсоглашения',change_row['reason'])
                code,source=call(path,kau_reviewer);self.assertEqual(code,200)
                self.assertTrue(any(x['id']==req['id'] and x['can_review'] for x in source['requests']))
                code,result=call(path+'/changes/'+str(req['id'])+'/review',author_token,{'version':source['version'],'action':'return','reason':'Учебная проверка запрета'})
                self.assertEqual(code,403)
                code,result=call(path+'/changes/'+str(req['id'])+'/review',kau_reviewer,{'version':source['version'],'action':'return','reason':'Учебный возврат'})
                self.assertEqual(code,200,result)
                self.assertEqual(result['data']['price'],price)
                _,review_rows=queue('КАУ А — второй проверяющий')
                self.assertFalse(any(r['id']==candidate['id'] and r['section']=='contracts' and 'changes_review' in r['actions'] for r in review_rows))


            finally:
                http.shutdown();http.server_close();thread.join(timeout=3)
                portal.SESSIONS.clear()
