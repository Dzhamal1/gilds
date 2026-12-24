"""Isolation regression for Parts 9 and 11 before integration."""
import os,pathlib,sqlite3,tempfile,unittest,sys
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).parent/'source'))
import part2_launch as p
class ModeTests(unittest.TestCase):
 def test_new_markers_are_exclusive_and_legacy_denied(self):
  with tempfile.TemporaryDirectory() as t:
   for n,m in [(9,'gilds-part09-synthetic-v1'),(11,'gilds-part11-synthetic-v1')]:
    db=pathlib.Path(t)/f'{n}.sqlite3'
    with sqlite3.connect(db) as c:
     c.execute(f'CREATE TABLE part{n}_training(marker TEXT PRIMARY KEY NOT NULL)');c.execute(f'INSERT INTO part{n}_training VALUES(?)',(m,))
    with self.assertRaises(RuntimeError):p.validate_database(db)
    with self.assertRaises(RuntimeError):p.validate_database(db,part8=True)
    kwargs={f'part{n}':True}
    p.validate_database(db,**kwargs)
    with patch.dict(os.environ,{'GUILD_TOKEN':'fake','GUILD_AI_KEY':'fake'}):
     p.configure_offline(db,**kwargs)
     self.assertEqual(os.environ['GUILD_PILOT_OFFLINE'],'1')
     for i in range(2,10):self.assertEqual(os.environ[f'GUILD_PART{i:02}'],'1')
     self.assertEqual(os.environ.get('GUILD_PART11'),'1' if n==11 else None)
     self.assertNotIn('GUILD_PART10',os.environ)
     self.assertNotIn('GUILD_TOKEN',os.environ)
     p.configure_offline(db,part8=True);self.assertNotIn('GUILD_PART09',os.environ);self.assertNotIn('GUILD_PART11',os.environ)
    with sqlite3.connect(db) as c:c.execute(f'INSERT INTO part{n}_training VALUES("bad")')
    with self.assertRaises(RuntimeError):p.validate_database(db,**kwargs)

 def test_unknown_training_marker_cannot_be_opened_in_legacy(self):
  with tempfile.TemporaryDirectory() as t:
   db=pathlib.Path(t)/'unknown.sqlite'
   with sqlite3.connect(db) as c:c.execute('CREATE TABLE part10_training(marker TEXT)')
   with self.assertRaises(RuntimeError):p.validate_database(db)
 def test_part9_actual_mode_isolation_and_restore(self):
  import wizard as w
  import app,portal
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t))
    prior,_=w.init_part8(work);before=prior.read_bytes()
    db,creds=w.init_part9(work);self.assertEqual(db.name,'pilot-part09.sqlite3');self.assertEqual(len(creds),39)
    self.assertEqual(prior.read_bytes(),before)
    with self.assertRaises(RuntimeError):w.bind(db,part8=True)
    with self.assertRaises(RuntimeError):w.init_part9(work)
    copy=w.restore_training_check(work,db,part9=True);self.assertEqual(w.health(copy),w.health(db))
    w.bind(copy,part9=True)
    with app.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM control9_inspections').fetchone()[0],2)
  finally:app.DB=old;portal.SESSIONS.clear()
 def test_part9_technical_cannot_reset_narrow_control_mandate(self):
  import wizard as w,app,portal,access
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    db,creds=w.init_part9(w.prepare(pathlib.Path(t)))
    tech=next(x for x in creds if x['label']=='УИТ')
    target=next(x for x in creds if x['label']=='КАУ — направление 4')
    u={'login':tech['login'],'role':'uit'}
    with app.connect() as c:
     before=tuple(c.execute('SELECT salt,hash,active FROM accounts WHERE login=?',(target['login'],)).fetchone())
     status,out=access.post(c,u,access.BASE+'accounts/action',{'login':target['login'],'action':'reset','reason':'Учебная атака'})
     self.assertEqual(status,403,out)
     after=tuple(c.execute('SELECT salt,hash,active FROM accounts WHERE login=?',(target['login'],)).fetchone())
     self.assertEqual(before,after)
     self.assertTrue(next(x for x in access.projection(c,u['login'],u['role'],True)['accounts'] if x['login']==target['login'])['credential_protected'])
  finally:app.DB=old;portal.SESSIONS.clear()
