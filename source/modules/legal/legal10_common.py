"""Базовые константы и проверки юридического контура.

Суммы хранятся целыми копейками, даты — ISO. SAVEPOINT обеспечивает атомарность
внутри существующей транзакции без неявного commit вызывающего маршрута.
"""
import contextlib
import datetime as dt
import hashlib
import os
import re
import access
from organization import j

BASE='/api/legal10'
LEGAL={'legal_counsel','legal_lead','director','legal_representative','council','council_secretary'}
AUTHORIZERS={'director','legal_representative'}
KINDS={'debt','contract','claim','court','enforcement','bankruptcy','cf_threat'}
ACTION_KINDS={'claim','lawsuit','court_position','appeal','enforcement','bankruptcy_claim','settlement','cf_payout','risk_notice','legal_analysis'}
MONETARY={'claim','lawsuit','enforcement','bankruptcy_claim','settlement'}
OUTGOING={'claim_sent':'claim','lawsuit_filed':'lawsuit','appeal_filed':'appeal','enforcement_application':'enforcement','bankruptcy_claim_filed':'bankruptcy_claim','court_position_filed':'court_position','settlement_recorded':'settlement'}
EVENTS=set(OUTGOING)|{'claim_received','court_registered','court_decision','court_decision_final','appeal_pending','appeal_result','enforcement_open','enforcement_fact','bankruptcy_notice','bankruptcy_register','payment_observed','procedure_terminated','cf_claim_received','cf_entitlement_confirmed','other_documented'}
FILE_KINDS={'source_copy','manual_document','court_document','financial_document','director_authority','power_of_attorney','council_protocol','delivery_proof','external_record'}
MAX_FILE=512*1024
MAX_CENTS=99999999999999
LABELS={
 'Юрист А':'legal_counsel','Юрист А — руководитель':'legal_lead',
 'Юрист Б':'legal_counsel','Юрист Б — руководитель':'legal_lead',
 'ГД — юридические дела А':'director','Представитель по доверенности А':'legal_representative',
 'Совет — юридический акт А':'council','Секретарь Совета — юридический акт А':'council_secretary'}

def p12():return os.environ.get('GUILD_PART12')=='1'
def enabled():return os.environ.get('GUILD_PART10')=='1' or p12()
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
def ident(v):return access.ident(v)
def txt(v,label='значение',length=2000):return access.text(v,label,length)
def exact(d,required,optional=()):
 if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')
def hashobj(v):return hashlib.sha256(j(v).encode()).hexdigest()
def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()
def day(v,future=False):
 if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата YYYY-MM-DD')
 d=dt.date.fromisoformat(v).isoformat()
 if not future and d>today():raise ValueError('Дата наблюдаемого факта не может быть будущей')
 return d
def cents(v):
 if v is None:return None
 if not isinstance(v,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?',v):raise ValueError('Сумма RUB — точная десятичная строка')
 a,_,b=v.partition('.');k=int(a)*100+int(b.ljust(2,'0') or '0')
 if k>MAX_CENTS:raise ValueError('Недопустимая сумма')
 return k
def money(v):return f'{v//100}.{v%100:02d}'
@contextlib.contextmanager
def atomic(c,name):
 c.execute('SAVEPOINT '+name)
 try:yield
 except BaseException:c.execute('ROLLBACK TO '+name);c.execute('RELEASE '+name);raise
 else:c.execute('RELEASE '+name)

