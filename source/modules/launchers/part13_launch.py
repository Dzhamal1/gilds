"""Fresh cumulative local training mode, reference source files are read-only."""
import part2_launch
DB_NAME='pilot-part13.sqlite3'
MARKER=part2_launch.PART13_MARKER
def seed(c,credentials):
 import exchange13,assistants13,monitor13,bulletin13
 if {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'part[0-9]*_training'")}!={'part13_training'} or [r[0] for r in c.execute('SELECT marker FROM part13_training')]!=[MARKER]:
  raise RuntimeError('Требуется новый локальный учебный стенд части 13')
 credentials=exchange13.seed_training(c,credentials)
 credentials=assistants13.seed(c,credentials)
 credentials=bulletin13.seed_training(c,credentials)
 return list(credentials)+monitor13.seed_training(c,credentials)
