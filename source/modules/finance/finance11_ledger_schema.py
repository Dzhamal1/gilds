"""Схема журнала денежных фактов. Триггеры защищают историю независимо от API.
При изменении схемы сохранить существующие таблицы, ключи и данные.
"""

def init_schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS f11_accounts(
      id INTEGER PRIMARY KEY,fund TEXT NOT NULL CHECK(fund IN ('VV','ODO','OPERATING')),
      alias TEXT NOT NULL UNIQUE,currency TEXT NOT NULL CHECK(currency='RUB'),
      created_at TEXT NOT NULL,basis TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_people(login TEXT PRIMARY KEY REFERENCES accounts(login),person_key TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_scopes(
      id INTEGER PRIMARY KEY, login TEXT NOT NULL REFERENCES f11_people(login),role TEXT NOT NULL,
      scope_kind TEXT NOT NULL CHECK(scope_kind IN ('fund','account')),scope_id TEXT NOT NULL,
      start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,issuer TEXT NOT NULL,
      revoked_at TEXT, UNIQUE(login,role,scope_kind,scope_id,start,end));
    CREATE INDEX IF NOT EXISTS f11_scope_lookup ON f11_scopes(login,role,start,end,revoked_at);
    CREATE TABLE IF NOT EXISTS f11_evidence(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      source_kind TEXT NOT NULL,source_ref TEXT NOT NULL,source_version INTEGER NOT NULL,
      observed_at TEXT NOT NULL,document_ref TEXT,sha256 TEXT NOT NULL,size INTEGER NOT NULL,
      content BLOB NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL,
      UNIQUE(account_id,source_kind,source_ref,source_version));
    CREATE INDEX IF NOT EXISTS f11_ev_account ON f11_evidence(account_id,id);
    CREATE TABLE IF NOT EXISTS f11_proposals(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      to_account_id INTEGER REFERENCES f11_accounts(id),
      kind TEXT NOT NULL CHECK(kind IN ('opening','movement','reversal','transfer')),
      payload TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,actor_person TEXT NOT NULL,
      actor_role TEXT NOT NULL,created_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
      state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','confirmed','duplicate','returned','rejected')),
      reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,event_ids TEXT NOT NULL DEFAULT '[]');
    CREATE INDEX IF NOT EXISTS f11_prop_account ON f11_proposals(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_prop_state ON f11_proposals(account_id,state,id);
    CREATE TABLE IF NOT EXISTS f11_events(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      kind TEXT NOT NULL CHECK(kind IN ('opening','movement','reversal')),
      direction TEXT NOT NULL CHECK(direction IN ('credit','debit')),
      amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>=0 AND amount_cents<=99999999999999),
      booking_date TEXT NOT NULL,bank_source TEXT,external_id TEXT,payer_ref TEXT,purpose TEXT,
      fingerprint TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
      reverses_id INTEGER UNIQUE REFERENCES f11_events(id),replaces_id INTEGER UNIQUE REFERENCES f11_events(id),transfer_id INTEGER,
      proposal_id INTEGER NOT NULL REFERENCES f11_proposals(id), actor TEXT NOT NULL,reviewer TEXT NOT NULL,
      approved_at TEXT NOT NULL,CHECK(amount_cents>0 OR kind IN ('opening','reversal')),
      CHECK((kind='reversal')=(reverses_id IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS f11_event_external ON f11_events(account_id,bank_source,external_id) WHERE external_id IS NOT NULL AND kind='movement' AND replaces_id IS NULL;
    CREATE INDEX IF NOT EXISTS f11_event_external_history ON f11_events(account_id,bank_source,external_id,id) WHERE external_id IS NOT NULL AND kind='movement';
    CREATE INDEX IF NOT EXISTS f11_event_fingerprint ON f11_events(account_id,fingerprint);
    CREATE INDEX IF NOT EXISTS f11_event_dates ON f11_events(account_id,booking_date,id);
    CREATE INDEX IF NOT EXISTS f11_event_account ON f11_events(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_event_proposal ON f11_events(proposal_id);
    CREATE INDEX IF NOT EXISTS f11_event_pair ON f11_events(transfer_id);
    CREATE TABLE IF NOT EXISTS f11_history(
      id INTEGER PRIMARY KEY,proposal_id INTEGER NOT NULL REFERENCES f11_proposals(id),
      version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
      reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(proposal_id,version));
    """)
    # Запрет изменения фактов обеспечен на уровне БД, а не только HTTP.
    for table in ('f11_accounts','f11_people','f11_evidence','f11_events','f11_history'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance fact'); END")
    c.execute("""CREATE TRIGGER IF NOT EXISTS f11_proposals_final BEFORE UPDATE ON f11_proposals
      WHEN OLD.state<>'pending' OR NEW.account_id<>OLD.account_id OR NEW.kind<>OLD.kind
        OR NEW.payload<>OLD.payload OR NEW.actor<>OLD.actor OR NEW.actor_person<>OLD.actor_person
        OR NEW.reason<>OLD.reason OR NEW.version<>OLD.version+1
      BEGIN SELECT RAISE(ABORT,'Immutable proposal version'); END""")
    c.execute("CREATE TRIGGER IF NOT EXISTS f11_proposals_no_delete BEFORE DELETE ON f11_proposals BEGIN SELECT RAISE(ABORT,'Immutable proposal'); END")
