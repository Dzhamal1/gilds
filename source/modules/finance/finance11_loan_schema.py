"""Хранилище исторических наблюдений займов, размещений и обеспечения.
Здесь только создание схемы и инварианты SQLite, без бизнес-переходов.
"""

TYPES={'loan':'f11_loans','terms':'f11_loan_terms','placement':'f11_placements','placement_terms':'f11_placement_terms','allocation':'f11_loan_allocations','security':'f11_loan_security','handoff':'f11_loan_handoffs','void':'f11_loan_voids'}

def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS f11_loans(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),org_id INTEGER NOT NULL,episode INTEGER NOT NULL,
 contract_number TEXT NOT NULL,contract_date TEXT NOT NULL,issued_at TEXT NOT NULL,principal_cents INTEGER NOT NULL CHECK(principal_cents>0),
 disbursement_event_id INTEGER NOT NULL REFERENCES f11_events(id),contract_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 decision_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),payer_ref TEXT NOT NULL,usage_evidence_id INTEGER REFERENCES f11_evidence(id),usage_quality TEXT NOT NULL DEFAULT 'unknown',
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_loan_account ON f11_loans(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_org ON f11_loans(org_id,episode,id);
 CREATE INDEX IF NOT EXISTS f11_loan_contract ON f11_loans(account_id,contract_number);
 CREATE INDEX IF NOT EXISTS f11_loan_debit ON f11_loans(disbursement_event_id);
 CREATE TABLE IF NOT EXISTS f11_loan_terms(
 id INTEGER PRIMARY KEY,loan_id INTEGER NOT NULL REFERENCES f11_loans(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 terms_version INTEGER NOT NULL,previous_terms_id INTEGER REFERENCES f11_loan_terms(id),effective_from TEXT NOT NULL,maturity_date TEXT NOT NULL,
 interest_basis TEXT,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,
 actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(loan_id,terms_version));
 CREATE INDEX IF NOT EXISTS f11_loan_terms_by ON f11_loan_terms(loan_id,terms_version);
 CREATE TABLE IF NOT EXISTS f11_loan_schedule(
 id INTEGER PRIMARY KEY,terms_id INTEGER NOT NULL REFERENCES f11_loan_terms(id),slot_key TEXT NOT NULL,due_at TEXT NOT NULL,
 principal_due_cents INTEGER NOT NULL CHECK(principal_due_cents>=0),interest_due_cents INTEGER CHECK(interest_due_cents>=0),
 UNIQUE(terms_id,slot_key));
 CREATE INDEX IF NOT EXISTS f11_loan_schedule_by ON f11_loan_schedule(terms_id,due_at,id);
 CREATE TABLE IF NOT EXISTS f11_placements(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),contract_number TEXT NOT NULL,placed_at TEXT NOT NULL,
 nominal_cents INTEGER NOT NULL CHECK(nominal_cents>0),debit_event_id INTEGER NOT NULL REFERENCES f11_events(id),
 contract_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),decision_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),payer_ref TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_placements_account ON f11_placements(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_placements_debit ON f11_placements(debit_event_id);
 CREATE TABLE IF NOT EXISTS f11_placement_terms(
 id INTEGER PRIMARY KEY,placement_id INTEGER NOT NULL REFERENCES f11_placements(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 terms_version INTEGER NOT NULL,previous_terms_id INTEGER REFERENCES f11_placement_terms(id),effective_from TEXT NOT NULL,maturity_date TEXT NOT NULL,
 planned_interest_cents INTEGER CHECK(planned_interest_cents>=0),interest_basis TEXT,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(placement_id,terms_version));
 CREATE TABLE IF NOT EXISTS f11_loan_allocations(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER REFERENCES f11_loans(id),
 placement_id INTEGER REFERENCES f11_placements(id),terms_id INTEGER REFERENCES f11_loan_terms(id),
 placement_terms_id INTEGER REFERENCES f11_placement_terms(id),slot_key TEXT,component TEXT NOT NULL CHECK(component IN ('principal','interest')),
 event_id INTEGER NOT NULL REFERENCES f11_events(id),amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
 reverses_id INTEGER REFERENCES f11_loan_allocations(id),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 CHECK((loan_id IS NOT NULL AND placement_id IS NULL AND terms_id IS NOT NULL AND placement_terms_id IS NULL AND slot_key IS NOT NULL)
 OR (loan_id IS NULL AND placement_id IS NOT NULL AND terms_id IS NULL AND placement_terms_id IS NOT NULL AND slot_key IS NULL)));
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_event ON f11_loan_allocations(event_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_loan ON f11_loan_allocations(loan_id,slot_key,component);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_placement ON f11_loan_allocations(placement_id,component);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_reverse ON f11_loan_allocations(reverses_id);
 CREATE TABLE IF NOT EXISTS f11_loan_security(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),security_key TEXT NOT NULL,security_version INTEGER NOT NULL,
 previous_id INTEGER REFERENCES f11_loan_security(id),kind TEXT NOT NULL,document_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 assessment_evidence_id INTEGER REFERENCES f11_evidence(id),limit_cents INTEGER NOT NULL CHECK(limit_cents>0),expires_at TEXT,
 valuation_cents INTEGER CHECK(valuation_cents>=0),valuation_date TEXT,valuation_valid_until TEXT,quality TEXT NOT NULL,responsible_login TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 UNIQUE(account_id,security_key,security_version));
 CREATE INDEX IF NOT EXISTS f11_loan_security_account ON f11_loan_security(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_security_evidence ON f11_loan_security(account_id,document_evidence_id);
 CREATE TABLE IF NOT EXISTS f11_loan_security_links(
 security_id INTEGER NOT NULL REFERENCES f11_loan_security(id),loan_id INTEGER NOT NULL REFERENCES f11_loans(id),limit_cents INTEGER NOT NULL CHECK(limit_cents>0),PRIMARY KEY(security_id,loan_id));
 CREATE INDEX IF NOT EXISTS f11_loan_security_link ON f11_loan_security_links(loan_id,security_id);
 CREATE TABLE IF NOT EXISTS f11_loan_handoffs(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER NOT NULL REFERENCES f11_loans(id),
 evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_loan_handoff_loan ON f11_loan_handoffs(loan_id,id);
 CREATE TABLE IF NOT EXISTS f11_loan_voids(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER REFERENCES f11_loans(id),placement_id INTEGER REFERENCES f11_placements(id),
 evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 CHECK((loan_id IS NULL)<>(placement_id IS NULL)));
 CREATE INDEX IF NOT EXISTS f11_loan_void_loan ON f11_loan_voids(loan_id);
 CREATE INDEX IF NOT EXISTS f11_loan_void_placement ON f11_loan_voids(placement_id);
 CREATE TABLE IF NOT EXISTS f11_loan_reviews(
 entity TEXT NOT NULL,item_id INTEGER NOT NULL,version INTEGER NOT NULL CHECK(version=2),state TEXT NOT NULL CHECK(state IN ('confirmed','returned','rejected')),
 reviewer TEXT NOT NULL,reviewer_person TEXT NOT NULL,reason TEXT NOT NULL,reviewed_at TEXT NOT NULL,PRIMARY KEY(entity,item_id));
 """)
 for table in set(TYPES.values())|{'f11_loan_schedule','f11_loan_security_links','f11_loan_reviews'}:
  for op in ('UPDATE','DELETE'):
   c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable historical finance observation'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS f11_loan_schedule_final_no_insert BEFORE INSERT ON f11_loan_schedule WHEN EXISTS(SELECT 1 FROM f11_loan_reviews WHERE entity='terms' AND item_id=NEW.terms_id) BEGIN SELECT RAISE(ABORT,'Reviewed schedule is immutable'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS f11_loan_security_links_final_no_insert BEFORE INSERT ON f11_loan_security_links WHEN EXISTS(SELECT 1 FROM f11_loan_reviews WHERE entity='security' AND item_id=NEW.security_id) BEGIN SELECT RAISE(ABORT,'Reviewed security links are immutable'); END")
