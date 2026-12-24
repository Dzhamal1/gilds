"""Членство: отдельная схема дел, истории и приложений с additive upgrade."""
import app

def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS membership_cases7(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL,technical_version INTEGER NOT NULL DEFAULT 1,previous_case_id INTEGER REFERENCES membership_cases7(id),copied_fields TEXT NOT NULL DEFAULT '[]',org_id INTEGER REFERENCES entries(id),applicant_login TEXT,created_by TEXT NOT NULL,source TEXT NOT NULL,title TEXT NOT NULL,inn TEXT NOT NULL,ogrn TEXT NOT NULL,subject_type TEXT NOT NULL,representative TEXT NOT NULL,levels TEXT NOT NULL,responsible TEXT,deadline TEXT,registered_at TEXT,template_version INTEGER NOT NULL,requirements TEXT NOT NULL,checks TEXT NOT NULL,payments TEXT NOT NULL,decision TEXT,actors TEXT NOT NULL,acknowledgments TEXT NOT NULL,notified_at TEXT,applied_at TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS membership_cases7_state ON membership_cases7(state,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_inn ON membership_cases7(inn,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_ogrn ON membership_cases7(ogrn,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_org ON membership_cases7(org_id,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_applicant ON membership_cases7(applicant_login,id);
        CREATE UNIQUE INDEX IF NOT EXISTS membership_cases7_open_inn ON membership_cases7(inn) WHERE state NOT IN ('applied','refused','payment_expired');
        CREATE UNIQUE INDEX IF NOT EXISTS membership_cases7_open_ogrn ON membership_cases7(ogrn) WHERE state NOT IN ('applied','refused','payment_expired');
        CREATE TABLE IF NOT EXISTS membership_events7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES membership_cases7(id),version INTEGER NOT NULL,public_version INTEGER,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL,recipient_role TEXT,details TEXT NOT NULL,snapshot TEXT NOT NULL,public INTEGER NOT NULL,UNIQUE(case_id,version));
        CREATE INDEX IF NOT EXISTS membership_events7_public ON membership_events7(case_id,public,version);
        CREATE TABLE IF NOT EXISTS membership_files7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES membership_cases7(id),case_version INTEGER NOT NULL,requirement_id TEXT,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS membership_files7_card ON membership_files7(case_id,id);
        CREATE INDEX IF NOT EXISTS membership_files7_req ON membership_files7(case_id,requirement_id,id);
        ''')
        c.execute('DROP INDEX IF EXISTS membership_cases7_open_inn')
        c.execute('DROP INDEX IF EXISTS membership_cases7_open_ogrn')
        c.execute("CREATE UNIQUE INDEX membership_cases7_open_inn ON membership_cases7(inn) WHERE state NOT IN ('applied','refused','payment_expired')")
        c.execute("CREATE UNIQUE INDEX membership_cases7_open_ogrn ON membership_cases7(ogrn) WHERE state NOT IN ('applied','refused','payment_expired')")
        columns={r['name'] for r in c.execute('PRAGMA table_info(membership_cases7)')}
        for key,definition in [('technical_version','INTEGER NOT NULL DEFAULT 1'),('previous_case_id','INTEGER REFERENCES membership_cases7(id)'),('copied_fields',"TEXT NOT NULL DEFAULT '[]'")]:
            if key not in columns:c.execute('ALTER TABLE membership_cases7 ADD COLUMN '+key+' '+definition)
