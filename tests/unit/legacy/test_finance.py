import unittest,tempfile,pathlib,app,finance
class Test(unittest.TestCase):
 def test_finance(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.db';finance.init()
   with app.connect() as c:
    def add(reg,data):return app.create(c,{'registry':reg,'title':'Тест','source':'demo','data':data})
    org=add(1,{'registry_number':'T1','inn':'000'});f=add(17,{'fund_type':'ОДО','as_of':'2026-12-20','balance':'250','required_amount':'261'});l=add(18,{'organization':org,'principal':'20','remaining':'15'});d=add(20,{'organization':org,'period':'2026-12','accrued':'10','paid':'3'})
    a={'role':'accountant','login':'a'};p={'role':'president','login':'p'}
    self.assertEqual(finance.reconcile(c,a,{'id':f,'bank':'250','ledger':'261','source':'demo'}),'-11.00')
    self.assertEqual(finance.installment(c,a,{'id':l,'due':'2020-01-01','amount':'10','paid':'3','source':'demo'}),'7.00')
    with self.assertRaises(PermissionError):finance.reconcile(c,p,{'id':f,'bank':'1','ledger':'1','source':'demo'})
    rows={r['id']:r for r in finance.listing(c,p)};self.assertEqual(rows[f]['shortfall'],'11.00');self.assertEqual(rows[l]['overdue'],'7.00');self.assertEqual(rows[d]['debt'],'7.00')
    self.assertEqual(finance.listing(c,{'role':'agent','login':'x'}),[])
if __name__=='__main__':unittest.main()
