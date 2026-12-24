"""Схема локальных источников, сверок и актов; без доступа к банковским системам.
Ограничения SQLite сохраняют неизменность доказательств и финальных версий.
"""

def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS f11_imports(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 source_kind TEXT NOT NULL,format TEXT NOT NULL,source_ref TEXT NOT NULL,source_version INTEGER NOT NULL,
 observed_at TEXT NOT NULL,period_start TEXT NOT NULL,period_end TEXT NOT NULL,coverage TEXT NOT NULL,
 sha256 TEXT NOT NULL,dedupe_key TEXT NOT NULL,manual_raw BLOB,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 mapping TEXT NOT NULL,mapping_version INTEGER NOT NULL,delimiter TEXT,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'preview',version INTEGER NOT NULL DEFAULT 1,
 reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,
 UNIQUE(account_id,source_kind,source_ref,source_version),UNIQUE(account_id,source_kind,dedupe_key));
 CREATE INDEX IF NOT EXISTS f11_import_account ON f11_imports(account_id,state,id);
 CREATE TABLE IF NOT EXISTS f11_import_rows(
 id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES f11_imports(id),
 line INTEGER NOT NULL,raw TEXT NOT NULL,normalized TEXT,state TEXT NOT NULL,diagnostic TEXT,
 duplicate_event_id INTEGER REFERENCES f11_events(id),duplicate_line INTEGER,
 selected INTEGER NOT NULL DEFAULT 0,exclusion_reason TEXT,duplicate_reason TEXT,
 result TEXT,proposal_id INTEGER REFERENCES f11_proposals(id),event_ids TEXT NOT NULL DEFAULT '[]',
 UNIQUE(batch_id,line));
 CREATE INDEX IF NOT EXISTS f11_import_row_batch ON f11_import_rows(batch_id,id);
 CREATE INDEX IF NOT EXISTS f11_import_book_identity ON f11_import_rows(json_extract(normalized,'$.bank_source'),json_extract(normalized,'$.external_id'),batch_id)
 WHERE result IN ('confirmed','duplicate') AND duplicate_line IS NULL;

 CREATE TABLE IF NOT EXISTS f11_import_history(
 id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES f11_imports(id),
 version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
 reason TEXT NOT NULL,stamp TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(batch_id,version));
 CREATE TABLE IF NOT EXISTS f11_reconciliations(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 period TEXT NOT NULL,revision INTEGER NOT NULL,corrects_id INTEGER REFERENCES f11_reconciliations(id),
 snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,inputs TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'draft',version INTEGER NOT NULL DEFAULT 1,
 reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,
 chair TEXT,chair_person TEXT,chair_reason TEXT,chair_at TEXT,
 UNIQUE(account_id,period,revision));
 CREATE INDEX IF NOT EXISTS f11_rec_account ON f11_reconciliations(account_id,state,id);
 CREATE INDEX IF NOT EXISTS f11_rec_period ON f11_reconciliations(account_id,period,revision);
 CREATE TABLE IF NOT EXISTS f11_reconciliation_history(
 id INTEGER PRIMARY KEY,reconciliation_id INTEGER NOT NULL REFERENCES f11_reconciliations(id),
 version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
 reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(reconciliation_id,version));
 CREATE TABLE IF NOT EXISTS f11_fund_acts(
 id INTEGER PRIMARY KEY,fund TEXT NOT NULL CHECK(fund IN ('VV','ODO')),period TEXT NOT NULL,revision INTEGER NOT NULL,
 corrects_id INTEGER REFERENCES f11_fund_acts(id),snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'pending',version INTEGER NOT NULL DEFAULT 1,
 chair TEXT,chair_person TEXT,chair_reason TEXT,chair_at TEXT,UNIQUE(fund,period,revision));
 CREATE INDEX IF NOT EXISTS f11_fund_act_period ON f11_fund_acts(fund,period,revision);
 CREATE TABLE IF NOT EXISTS f11_fund_act_accounts(
 act_id INTEGER NOT NULL REFERENCES f11_fund_acts(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 reconciliation_id INTEGER NOT NULL REFERENCES f11_reconciliations(id),snapshot_hash TEXT NOT NULL,
 PRIMARY KEY(act_id,account_id),UNIQUE(act_id,reconciliation_id));
 CREATE INDEX IF NOT EXISTS f11_fund_act_account_lookup ON f11_fund_act_accounts(account_id,act_id);
 CREATE TABLE IF NOT EXISTS f11_fund_act_history(
 id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES f11_fund_acts(id),version INTEGER NOT NULL,
 action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(act_id,version));

 """)
 for table in ('f11_import_history','f11_reconciliation_history','f11_fund_act_accounts','f11_fund_act_history'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance history'); END")
 for table in ('f11_imports','f11_import_rows','f11_reconciliations','f11_fund_acts'):
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance source'); END")
 c.executescript("""
 CREATE TRIGGER IF NOT EXISTS f11_import_metadata_fixed BEFORE UPDATE ON f11_imports
 WHEN NEW.account_id IS NOT OLD.account_id OR NEW.source_kind IS NOT OLD.source_kind OR NEW.format IS NOT OLD.format
 OR NEW.source_ref IS NOT OLD.source_ref OR NEW.source_version IS NOT OLD.source_version
 OR NEW.observed_at IS NOT OLD.observed_at OR NEW.period_start IS NOT OLD.period_start OR NEW.period_end IS NOT OLD.period_end
 OR NEW.coverage IS NOT OLD.coverage OR NEW.sha256 IS NOT OLD.sha256 OR NEW.dedupe_key IS NOT OLD.dedupe_key OR NEW.manual_raw IS NOT OLD.manual_raw OR NEW.evidence_id IS NOT OLD.evidence_id
 OR NEW.mapping IS NOT OLD.mapping OR NEW.mapping_version IS NOT OLD.mapping_version OR NEW.delimiter IS NOT OLD.delimiter
 OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.created_at IS NOT OLD.created_at OR OLD.state IN ('confirmed','rejected') OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable finance import'); END;
 CREATE TRIGGER IF NOT EXISTS f11_import_rows_fixed BEFORE UPDATE ON f11_import_rows
 WHEN NEW.batch_id IS NOT OLD.batch_id OR NEW.line IS NOT OLD.line OR NEW.raw IS NOT OLD.raw
 OR NEW.normalized IS NOT OLD.normalized OR NEW.state IS NOT OLD.state OR NEW.diagnostic IS NOT OLD.diagnostic
 OR NEW.duplicate_event_id IS NOT OLD.duplicate_event_id OR NEW.duplicate_line IS NOT OLD.duplicate_line
 OR EXISTS(SELECT 1 FROM f11_imports WHERE id=OLD.batch_id AND state IN ('confirmed','rejected'))
 BEGIN SELECT RAISE(ABORT,'Immutable finance source row'); END;
 CREATE TRIGGER IF NOT EXISTS f11_rec_snapshot_fixed BEFORE UPDATE ON f11_reconciliations
 WHEN NEW.account_id IS NOT OLD.account_id OR NEW.period IS NOT OLD.period OR NEW.revision IS NOT OLD.revision
 OR NEW.corrects_id IS NOT OLD.corrects_id OR NEW.snapshot IS NOT OLD.snapshot OR NEW.snapshot_hash IS NOT OLD.snapshot_hash
 OR NEW.inputs IS NOT OLD.inputs OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role
 OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at
 OR OLD.state IN ('act_approved','returned','rejected','superseded') OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable reconciliation snapshot'); END;
 CREATE TRIGGER IF NOT EXISTS f11_fund_act_snapshot_fixed BEFORE UPDATE ON f11_fund_acts
 WHEN NEW.fund IS NOT OLD.fund OR NEW.period IS NOT OLD.period OR NEW.revision IS NOT OLD.revision
 OR NEW.corrects_id IS NOT OLD.corrects_id OR NEW.snapshot IS NOT OLD.snapshot OR NEW.snapshot_hash IS NOT OLD.snapshot_hash
 OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at OR OLD.state<>'pending' OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable fund act snapshot'); END;

 """)
