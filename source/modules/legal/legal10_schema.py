"""Схема, индексы и защитные триггеры юридического контура Part10.

Отдельный модуль хранит только структуру БД. Настройки полномочий, обработка
проектов и бизнес-решения выполняются в профильных модулях.
"""
import app

def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS legal10_narrow_accounts(login TEXT PRIMARY KEY REFERENCES accounts(login),reason TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS legal10_scopes(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id INTEGER NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,issuer TEXT NOT NULL,person_key TEXT NOT NULL,created TEXT NOT NULL,revoked_at TEXT,revoke_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_scope_lookup ON legal10_scopes(login,role,start,end,revoked_at,scope_kind,scope_id);
 CREATE TABLE IF NOT EXISTS legal10_cases(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),contract_id INTEGER REFERENCES entries(id),kind TEXT NOT NULL,title TEXT NOT NULL,subject TEXT NOT NULL,parties TEXT NOT NULL,claim_amount_cents INTEGER,fund TEXT,source TEXT NOT NULL,source_hash TEXT NOT NULL,source_file_id INTEGER,version INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'draft',analysis TEXT,normative_basis TEXT,analysis_evidence TEXT,close_request TEXT,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS legal10_cases_scope ON legal10_cases(org_id,state,id);
 CREATE TABLE IF NOT EXISTS legal10_files(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),kind TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,UNIQUE(case_id,kind,name,sha256));
 CREATE INDEX IF NOT EXISTS legal10_file_scope ON legal10_files(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_mandates(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),action_kind TEXT NOT NULL,action_id INTEGER,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,issuer TEXT NOT NULL,max_amount_cents INTEGER,fund TEXT,created TEXT NOT NULL,revoked_at TEXT,revoke_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_mandate_lookup ON legal10_mandates(login,role,case_id,action_kind,start,end,revoked_at);
 CREATE TABLE IF NOT EXISTS legal10_actions(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),case_version INTEGER NOT NULL,source_hash TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,basis TEXT NOT NULL,evidence TEXT NOT NULL,amount_cents INTEGER,fund TEXT,state TEXT NOT NULL DEFAULT 'draft',version INTEGER NOT NULL DEFAULT 1,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,authorizer TEXT,authorizer_role TEXT,authorizer_person TEXT,mandate_id INTEGER REFERENCES legal10_mandates(id),authorization_reason TEXT,authorized_at TEXT,protocol TEXT,protocol_actor TEXT,protocol_person TEXT,protocol_hash TEXT,protocol_confirmed_by TEXT);
 CREATE INDEX IF NOT EXISTS legal10_actions_scope ON legal10_actions(case_id,state,id);
 CREATE TABLE IF NOT EXISTS legal10_deadlines(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),deadline_type TEXT NOT NULL,normative_basis TEXT NOT NULL,observed_at TEXT NOT NULL,due_at TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',verified_by TEXT,verified_at TEXT,verify_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_deadlines_scope ON legal10_deadlines(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_events(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),event_kind TEXT NOT NULL,observed_at TEXT NOT NULL,reference TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,action_id INTEGER REFERENCES legal10_actions(id),amount_cents INTEGER,actor TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',verified_by TEXT,verified_at TEXT,verify_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_event_scope ON legal10_events(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_history(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),target TEXT NOT NULL,target_id INTEGER,version INTEGER NOT NULL,event TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS legal10_history_scope ON legal10_history(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_notices(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),target_role TEXT NOT NULL,recipient TEXT,state TEXT NOT NULL DEFAULT 'ready',created_at TEXT NOT NULL,sent_at TEXT);
 CREATE INDEX IF NOT EXISTS legal10_notice_scope ON legal10_notices(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_finance_packets(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),account_id INTEGER NOT NULL,source_kind TEXT NOT NULL,source_id INTEGER NOT NULL,source_version INTEGER NOT NULL,as_of TEXT NOT NULL,source_snapshot TEXT NOT NULL,source_hash TEXT NOT NULL,freshness TEXT NOT NULL,evidence_id INTEGER NOT NULL,evidence_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(account_id,source_kind,source_id,source_hash,freshness,evidence_id));
 CREATE INDEX IF NOT EXISTS legal10_fin_scope ON legal10_finance_packets(org_id,account_id,id);
 """)
 for t in ('legal10_files','legal10_history','legal10_finance_packets'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'Immutable local legal evidence'); END")
 for t in ('legal10_cases','legal10_actions','legal10_deadlines','legal10_events','legal10_mandates','legal10_scopes','legal10_notices'):
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_delete BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT,'Immutable legal history'); END")
 c.executescript("""
 CREATE TRIGGER IF NOT EXISTS legal10_action_immutable BEFORE UPDATE ON legal10_actions WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.case_version IS NOT OLD.case_version OR NEW.source_hash IS NOT OLD.source_hash OR NEW.kind IS NOT OLD.kind
 OR NEW.title IS NOT OLD.title OR NEW.body IS NOT OLD.body OR NEW.basis IS NOT OLD.basis OR NEW.evidence IS NOT OLD.evidence
 OR NEW.amount_cents IS NOT OLD.amount_cents OR NEW.fund IS NOT OLD.fund OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.actor_role IS NOT OLD.actor_role OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at OR NEW.version<>OLD.version+1
 OR OLD.state IN ('authorized_local','returned','rejected','council_refused')
 BEGIN SELECT RAISE(ABORT,'Immutable legal project'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_case_identity BEFORE UPDATE ON legal10_cases WHEN
 NEW.org_id IS NOT OLD.org_id OR NEW.contract_id IS NOT OLD.contract_id OR NEW.kind IS NOT OLD.kind OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.actor_role IS NOT OLD.actor_role OR NEW.created_at IS NOT OLD.created_at OR NEW.reason IS NOT OLD.reason OR NEW.version<>OLD.version+1 OR OLD.state='closed'
 BEGIN SELECT RAISE(ABORT,'Immutable legal case identity'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_deadline_fixed BEFORE UPDATE ON legal10_deadlines WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.deadline_type IS NOT OLD.deadline_type OR NEW.normative_basis IS NOT OLD.normative_basis OR NEW.observed_at IS NOT OLD.observed_at OR NEW.due_at IS NOT OLD.due_at OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR OLD.state<>'pending'
 BEGIN SELECT RAISE(ABORT,'Immutable legal deadline'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_event_fixed BEFORE UPDATE ON legal10_events WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.event_kind IS NOT OLD.event_kind OR NEW.observed_at IS NOT OLD.observed_at OR NEW.reference IS NOT OLD.reference OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.action_id IS NOT OLD.action_id OR NEW.amount_cents IS NOT OLD.amount_cents OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR OLD.state<>'pending'
 BEGIN SELECT RAISE(ABORT,'Immutable legal observed event'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_scope_fixed BEFORE UPDATE ON legal10_scopes WHEN
 NEW.login IS NOT OLD.login OR NEW.role IS NOT OLD.role OR NEW.scope_kind IS NOT OLD.scope_kind OR NEW.scope_id IS NOT OLD.scope_id OR NEW.start IS NOT OLD.start OR NEW.end IS NOT OLD.end OR NEW.basis IS NOT OLD.basis OR NEW.issuer IS NOT OLD.issuer OR NEW.person_key IS NOT OLD.person_key OR OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL
 BEGIN SELECT RAISE(ABORT,'Immutable legal appointment'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_mandate_fixed BEFORE UPDATE ON legal10_mandates WHEN
 NEW.login IS NOT OLD.login OR NEW.role IS NOT OLD.role OR NEW.case_id IS NOT OLD.case_id OR NEW.action_kind IS NOT OLD.action_kind OR NEW.action_id IS NOT OLD.action_id OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.start IS NOT OLD.start OR NEW.end IS NOT OLD.end OR NEW.basis IS NOT OLD.basis OR NEW.issuer IS NOT OLD.issuer OR NEW.max_amount_cents IS NOT OLD.max_amount_cents OR NEW.fund IS NOT OLD.fund OR OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL
 BEGIN SELECT RAISE(ABORT,'Immutable legal mandate'); END;
 
 """)

