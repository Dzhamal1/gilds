"""Only fresh synthetic discipline/legal fixture, from a private previous-mode copy."""
import part2_launch
DB_NAME='pilot-part10.sqlite3'
MARKER=part2_launch.PART10_MARKER
def seed(c,credentials):
 import discipline10,legal10
 markers={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'part[0-9]*_training'")}
 if markers not in ({'part10_training'},{'part12_training'}):raise RuntimeError('Требуется новый учебный стенд ДК')
 n=10 if 'part10_training' in markers else 12
 if [x[0] for x in c.execute(f'SELECT marker FROM part{n}_training')]!=[part2_launch._MODE_MARKERS[n]]:raise RuntimeError('Неверная учебная метка')
 credentials=discipline10.seed(c,credentials)
 return legal10.seed(c,credentials)
