"""E1.3: search sees only explicit metadata of scoped projections."""
import unittest
from unittest.mock import patch
import workspace_search as search

class SearchTests(unittest.TestCase):
    def test_scoped_projection_unicode_and_no_implicit_private_text(self):
        def read(mod,path,params):
            self.assertEqual(path,'/api/membership7/cases')
            return 200,{'items':[{'id':7,'title':'Учебное ДЕЛО','inn':'1234567890','private':'сЕКРЕТ','nested':{'title':'тайна'}}],'total':1}
        for q, expected in [('учебное дело',1),('1234567890',1),('секрет',0),('тайна',0)]:
            data=search.extended_search(None,{},q,{'membership7'},read=read)
            self.assertEqual(len(data[0]),expected)
            if expected:self.assertEqual(data[0][0],{'section':'membership7','id':7,'title':'Учебное ДЕЛО','subtitle':'1234567890'})
        self.assertEqual(search.extended_search(None,{},'учебное',set(),read=read)[0],[])
    def test_pagination_depth_and_explicit_limit(self):
        calls=[]
        def read(mod,path,params):
            calls.append(params)
            cursor=int(params.get('cursor',['0'])[0])
            return 200,{'items':[{'id':cursor+1,'title':'Дело '+str(cursor+1)}],'next_cursor':cursor+1}
        with patch.object(search,'PAGE_LIMIT',2):
            data, total, partial, covered=search.extended_search(None,{},'дело',{'membership7'},read=read)
        self.assertEqual(len(data),2);self.assertEqual(total,2);self.assertTrue(partial);self.assertEqual(covered,['membership7'])
        self.assertEqual(calls[1]['cursor'],['1'])
    def test_denial_no_rows_and_no_counts(self):
        def read(mod,path,params):return 403,{'items':[{'id':88,'title':'Секретное дело'}],'total':900}
        rows, total, partial, covered=search.extended_search(None,{},'секретное',{'membership7'},read=read)
        self.assertEqual(rows,[]);self.assertEqual(total,0);self.assertEqual(covered,[]);self.assertFalse(partial)
    def test_first_page_failure_is_incomplete_not_exact_zero(self):
        for response in ((500,{'error':'Ошибка'}),(503,{}),(400,{}),None,(200,{'items':'invalid'})):
            failed=[]
            result=search.extended_search(None,{},'не найдено',{'documents6'},read=lambda *_:response,failed=failed)
            self.assertEqual(result,([],0,True,[]),response)
            self.assertEqual(failed,['documents6'])
    def test_later_page_failure_preserves_visible_matches(self):
        failed=[]
        def read(mod,path,params):
            return (503,{}) if 'cursor' in params else (200,{'items':[{'id':1,'title':'Дело'}],'next_cursor':1})
        rows,total,partial,covered=search.extended_search(None,{},'дело',{'membership7'},read=read,failed=failed)
        self.assertEqual((len(rows),total,partial,covered),(1,1,True,['membership7']))
        self.assertEqual(failed,['membership7'])
    def test_result_cap_preserves_only_visible_matches(self):
        def read(mod,path,params):
            return 200,{'items':[{'id':i,'description':'Поручение'} for i in range(1,201)],'total':200}
        rows,total,partial,covered=search.extended_search(None,{},'ПОРУЧЕНИЕ',{'tasks6'},read=read)
        self.assertEqual(len(rows),100);self.assertEqual(total,200);self.assertFalse(partial);self.assertEqual(covered,['tasks6'])
        self.assertTrue(all(x['section']=='tasks6' and x['id'] for x in rows))
    def test_workspace_total_preserves_legacy_visible_count(self):
        import workspace5
        visible=[(None,{'id':i,'title':'Договор TEST','data':{}}) for i in range(1,201)]
        def projected(c,u,section):
            if section!='contracts':return []
            return visible if u['role']=='president' else visible[:7]
        with patch.dict('os.environ',{'GUILD_PART07':'0','GUILD_PART06':'0'}), patch.object(workspace5,'projected',side_effect=projected), patch.object(workspace5,'section_available',return_value=True):
            all_visible=workspace5.search(None,{'role':'president'},'TEST')
            limited=workspace5.search(None,{'role':'member'},'TEST')
        self.assertEqual((all_visible['total'],len(all_visible['items'])),(200,100))
        self.assertTrue(all_visible['total_exact']);self.assertTrue(all_visible['partial'])
        self.assertEqual((limited['total'],len(limited['items'])),(7,7))
        self.assertTrue(limited['total_exact']);self.assertFalse(limited['partial'])
    def test_mixed_narrow_route_filter_blocks_domain_get(self):
        # Even if the dashboard advertises extra sections, the aggregate
        # must not bypass the suite HTTP route-family restriction.
        modes={i:True for i in range(2,14)}
        visible={'membership7','selfcontrol7','control9-inspections','control9-plans',
                 'finance11-obligations','legal10-cases','reference13-documents'}
        u={'role':'applicant','login':'mixed'}
        with patch.dict('os.environ',{'GUILD_PART10':'1','GUILD_PART13':'1'}), patch('control9_schedule.function',return_value=False):
            limited=search.narrow_visible(None,u,visible,modes,True,True,False,True)
        self.assertEqual(limited,{'control9-inspections','control9-plans','legal10-cases','reference13-documents'})
        seen=[]
        def read(mod,path,params):
            seen.append(path);return 200,{'items':[{'id':1,'title':'Учебное дело'}],'total':1}
        search.extended_search(None,u,'учебное',limited,read=read)
        self.assertFalse(any(p.startswith(('/api/membership7','/api/selfcontrol7','/api/finance11')) for p in seen))
    def test_shared_predicate_equivalent_to_existing_http_guard(self):
        import itertools,core_routes
        for kind,role,flags in itertools.product(
                ('case7','control9','finance11','specialist','organization','task6','workspace5'),
                ('applicant','cc'),itertools.product((False,True),repeat=6)):
            n7,nc,nf,nn,pr,dash=flags
            expected=not (n7 or nc or nf or nn) or bool(dash or kind=='specialist' or pr
                or kind=='case7' and n7 and not nc and not nf and not nn
                or kind=='control9' and nc or kind=='finance11' and not nn
                and (nf or n7 and not nc and role=='applicant'))
            self.assertEqual(core_routes.narrow_route_allowed(kind,role,narrow7=n7,narrow_control=nc,
                narrow_finance=nf,narrow_new=nn,plan_reader=pr,dash_access=dash),expected)
    def test_narrow_plan_reader_and_applicant_finance_exception(self):
        modes={i:True for i in range(2,14)}
        visible={'membership7','control9-plans','control9-inspections','finance11-obligations'}
        with patch('control9_schedule.function',return_value=True):
            actual=search.narrow_visible(None,{'role':'applicant','login':'a'},visible,modes,True,False,False,False)
        self.assertEqual(actual,{'membership7','control9-plans','finance11-obligations'})
    def test_empty_query(self):
        def fail(*args):self.fail('Empty query must not load projections')
        self.assertEqual(search.extended_search(None,{},'',{'membership7'},read=fail),([],0,False,[]))
