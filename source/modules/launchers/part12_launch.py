"""Fresh cumulative synthetic fixture, including Parts 10 and 11."""
import part2_launch
DB_NAME='pilot-part12.sqlite3'
MARKER=part2_launch.PART12_MARKER
def seed(c,credentials):
 import part10_launch,governance12_core,governance12_services,governance12_execution,control9_schedule
 if {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'part[0-9]*_training'")}!={'part12_training'} or [r[0] for r in c.execute('SELECT marker FROM part12_training')]!=[MARKER]:
  raise RuntimeError('Требуется новая учебная база части 12')
 credentials=part10_launch.seed(c,credentials)
 credentials=governance12_core.seed_training(c,credentials)
 # Only the actual registrar's explicitly assigned read-only plan function.
 for x in c.execute("SELECT login FROM g12_grants WHERE organ='council' AND role='council_secretary'"):
  import access
  control9_schedule.seed_mandate(c,x['login'],'council_secretary','council_reader','process','control9',end=access.future(3650),basis='Учебная компетенция чтения плана для регистрации решения')
 credentials=list(credentials)+governance12_execution.seed_training(c,credentials)
 return governance12_services.seed(c,credentials)
