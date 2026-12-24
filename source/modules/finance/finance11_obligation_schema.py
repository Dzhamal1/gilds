"""Схема обязательств, распределений и компенсаций учебных начислений.
Исторические записи и независимые проверки неизменяемы.
"""

def init_schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS f11_rules(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),kind TEXT NOT NULL,level INTEGER,rule_key TEXT NOT NULL,rule_version INTEGER NOT NULL,valid_from TEXT NOT NULL,valid_to TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),period_type TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(account_id,rule_key,rule_version));
    CREATE TABLE IF NOT EXISTS f11_obligations(
      id INTEGER PRIMARY KEY,rule_id INTEGER NOT NULL REFERENCES f11_rules(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),kind TEXT NOT NULL,level INTEGER,org_id INTEGER,episode INTEGER,case_id INTEGER,case_version INTEGER,decision_hash TEXT,subject_key TEXT NOT NULL,reference TEXT NOT NULL,payer_ref TEXT NOT NULL,charge_date TEXT NOT NULL,due TEXT NOT NULL,period TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_ob_account ON f11_obligations(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_ob_ref ON f11_obligations(account_id,reference);
    CREATE INDEX IF NOT EXISTS f11_ob_subject ON f11_obligations(subject_key);
    CREATE INDEX IF NOT EXISTS f11_ob_case ON f11_obligations(case_id,case_version);
    CREATE INDEX IF NOT EXISTS f11_ob_org ON f11_obligations(org_id,episode);
    CREATE TABLE IF NOT EXISTS f11_allocations(
      id INTEGER PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES f11_events(id),obligation_id INTEGER NOT NULL REFERENCES f11_obligations(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),amount_cents INTEGER NOT NULL CHECK(amount_cents>0),reverses_id INTEGER REFERENCES f11_allocations(id),exception_kind TEXT,evidence_id INTEGER REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_alloc_event ON f11_allocations(event_id,id);
    CREATE INDEX IF NOT EXISTS f11_alloc_ob ON f11_allocations(obligation_id,id);
    CREATE INDEX IF NOT EXISTS f11_alloc_reverse ON f11_allocations(reverses_id);
    CREATE TABLE IF NOT EXISTS f11_charge_corrections(
      id INTEGER PRIMARY KEY,obligation_id INTEGER NOT NULL REFERENCES f11_obligations(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_corr_ob ON f11_charge_corrections(obligation_id);
    CREATE TABLE IF NOT EXISTS f11_markers(
      id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL,case_version INTEGER NOT NULL,decision_hash TEXT NOT NULL,snapshot TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_marker_case ON f11_markers(case_id,case_version,id);
    CREATE TABLE IF NOT EXISTS f11_member_acts(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),org_id INTEGER NOT NULL,episode INTEGER NOT NULL,as_of TEXT NOT NULL,snapshot TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_member_act_acks(act_id INTEGER NOT NULL REFERENCES f11_member_acts(id),login TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(act_id,login));
    CREATE INDEX IF NOT EXISTS f11_member_act_org ON f11_member_acts(org_id,episode,id);
    CREATE TABLE IF NOT EXISTS f11_ob_reviews(
      entity TEXT NOT NULL,item_id INTEGER NOT NULL,version INTEGER NOT NULL CHECK(version=2),state TEXT NOT NULL CHECK(state IN ('confirmed','returned','rejected')),reviewer TEXT NOT NULL,reviewer_person TEXT NOT NULL,reason TEXT NOT NULL,reviewed_at TEXT NOT NULL,PRIMARY KEY(entity,item_id));
    """)
    rule_cols={x['name'] for x in c.execute('PRAGMA table_info(f11_rules)')}
    if 'basis_method' not in rule_cols:c.execute("ALTER TABLE f11_rules ADD COLUMN basis_method TEXT NOT NULL DEFAULT 'synthetic-full-v1'")
    if 'prior_level' not in rule_cols:c.execute('ALTER TABLE f11_rules ADD COLUMN prior_level INTEGER')
    for name in ('f11_rules','f11_obligations','f11_allocations','f11_charge_corrections','f11_markers','f11_member_acts','f11_member_act_acks','f11_ob_reviews'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {name}_no_{op.lower()} BEFORE {op} ON {name} BEGIN SELECT RAISE(ABORT,'Immutable obligations fact'); END")
