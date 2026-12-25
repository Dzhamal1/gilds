"""Read-only, current-role analytics. History counts events, not past inventory."""
import datetime as dt
import json
import os
import re
from collections import Counter

import access
import contracts
import documents6
import organization as org
import tasks6
import workspace5

PATH = '/api/workspace5/analytics'
PERIODS = {'current', '7', '30', '90'}
# Допустимые имена из серверных workspace7/8/next/next12/next13 и reference13.
# Это только синтаксический список: фактическое право на направление всегда
# определяется ниже по каталогу текущей роли, сформированному из БД.
DIRECTIONS = frozenset({
    'all', *workspace5.SECTIONS, 'access', 'my-access', 'documents6',
    'tasks6', 'notifications6', 'action6',
    # Части 7–8.
    'membership7', 'cabinet7', 'selfcontrol7', 'representatives7',
    'portfolio8-contracts', 'portfolio8-objects', 'portfolio8-parties',
    'risks8', 'signals8', 'risk-rules8', 'risk-assignments8', 'import8', 'notifications-r',
    # Части 9–12.
    *('control9-' + x for x in ('profiles','plans','checklists','inspections',
                              'findings','acts','member-requests')),
    'discipline10-cases', 'legal10-cases', 'legal10-actions', 'legal10-finance-packets',
    *('finance11-' + x for x in ('overview','vv','odo','movements','imports',
                                'reconciliations','obligations','loans','security',
                                'review','acts','member','case')),
    *('governance12-' + x for x in ('calendar','agendas','meetings','records','orders',
                                   'decisions','execution','reports','services-overview',
                                   'services','mandates')),
    # Часть 13 и справочный пакет.
    'exchange13-sources', 'exchange13-runs', 'monitor13-overview', 'monitor13-runs',
    'monitor13-findings', 'assistants13-passports', 'assistants13-jobs',
    'bulletin13-articles', 'bulletin13-issues',
    'reference13-summary', 'reference13-documents', 'reference13-organizations',
    'reference13-sources',
})
BATCH = 400  # below even older SQLite's 999 parameter limit
HISTORY_SPEC = {
    'organizations': ('org_history','entry_id', 'Изменения качества сведений организаций'),
    'contracts': ('co_history','entry_id','Переходы по этапам договоров'),
    'objects': ('co_history','entry_id','Переходы по этапам объектов'),
    'documents6': ('doc_history6','doc_id','Переходы по этапам документов'),
    'tasks6': ('business_task_history6','task_id','Переходы по этапам поручений'),
}
EVENT_NOTE = ('Число записанных переходов по доступным сейчас карточкам. '
              'Повторные переходы учитываются; редактирование без смены этапа не учитывается. '
              'Это не исторический размер реестра. Даты UTC, сегодняшний день ещё не завершён.')


def parse_query(query):
    if not isinstance(query, dict) or set(query)-{'period','direction'}:
        raise ValueError('Некорректный запрос')
    out = []
    for key, default, options in (('period','current',PERIODS),('direction','all',DIRECTIONS)):
        value = query.get(key,[default])
        if not isinstance(value,list) or len(value)!=1 or not isinstance(value[0],str) or value[0] not in options:
            raise ValueError('Некорректный фильтр')
        out.append(value[0])
    return tuple(out)


def utc_stamp(value):
    """History writers use aware UTC timestamps; reject malformed/ambiguous dates."""
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00',value):
        return None
    try:
        return dt.datetime.fromisoformat(value)
    except ValueError:
        return None


def chunks(ids):
    ids = sorted(set(ids))
    for pos in range(0,len(ids),BATCH):
        yield ids[pos:pos+BATCH]


def permitted_diff(row, field, states, role, section, login):
    # A legacy/migration or initial snapshot is not evidence of a transition.
    if row['version']<=1 or row['actor']=='legacy':
        return None
    try:
        diff=json.loads(row['changes']).get(field)
        old,new=diff['old'],diff['new']
        if not isinstance(old,str) or not isinstance(new,str) or old not in states or new not in states or old==new:
            return None
    except (ValueError,TypeError,KeyError,AttributeError):
        return None
    # Match the explicit member object-history rule in contracts.detail().
    if role=='member' and section=='objects' and row['actor']!=login and diff!={'old':'submitted','new':'returned'}:
        return None
    return old,new


def diff_events(c,section,ids,role,login,start,end):
    table,key,_=HISTORY_SPEC[section]
    field,states=('quality',org.QUALITY) if section=='organizations' else ('workflow',set(workspace5.WORKFLOW))
    counts=Counter();observed=None
    for batch in chunks(ids):
        ph=','.join('?'*len(batch))
        # Explicit old/new transitions are self-contained. Read the selected
        # window and at most one valid prior observation for zero-filling.
        sql=f"""SELECT version,actor,stamp,changes FROM {table}
                WHERE {key} IN ({ph}) AND version>1 AND actor!='legacy'
                AND CASE WHEN json_valid(changes) THEN json_type(changes,?)='object' ELSE 0 END"""
        params=[*batch,'$.'+field]
        if observed is None or observed>start:
            for row in c.execute(sql+' AND stamp<? ORDER BY stamp DESC',[*params,start.isoformat()]):
                stamp=utc_stamp(row['stamp'])
                if stamp is not None and stamp.date()<start and permitted_diff(row,field,states,role,section,login):
                    observed=start
                    break
        for row in c.execute(sql+' AND stamp>=? AND stamp<?',[*params,start.isoformat(),end.isoformat()]):
            stamp=utc_stamp(row['stamp'])
            if stamp is None or not start<=stamp.date()<end or not permitted_diff(row,field,states,role,section,login):
                continue
            day=stamp.date()
            if observed is None or day<observed:observed=day
            counts[day]+=1
    return counts,observed


def state_events(c,section,ids,start,end):
    table,key,_=HISTORY_SPEC[section]
    states=documents6.STATES if section=='documents6' else tasks6.STATES
    initial=('create','new') if section=='documents6' else ('issued','issued')
    counts=Counter();observed=None
    for batch in chunks(ids):
        ph=','.join('?'*len(batch))
        # One preceding row per card plus the actual window. A gap/malformed
        # history isn't silently reconstructed; transition needs adjacent versions.
        sql=f"""WITH prior AS (
                  SELECT {key} AS card,MAX(version) AS version FROM {table}
                  WHERE {key} IN ({ph}) AND stamp<? GROUP BY {key}
                )
                SELECT h.{key} AS card,h.version,h.action,h.state,h.stamp
                FROM {table} h JOIN prior p ON h.{key}=p.card AND h.version=p.version
                UNION ALL
                SELECT {key} AS card,version,action,state,stamp FROM {table}
                WHERE {key} IN ({ph}) AND stamp>=? AND stamp<?
                ORDER BY card,version"""
        previous={}
        for row in c.execute(sql,[*batch,start.isoformat(),*batch,start.isoformat(),end.isoformat()]):
            stamp=utc_stamp(row['stamp'])
            if stamp is None or stamp.date()>=end or row['state'] not in states:
                previous.pop(row['card'],None)
                continue
            day=stamp.date();prev=previous.get(row['card'])
            # A prior persisted valid state establishes observation, even if its
            # earlier transition is outside the period. Within the period only
            # a real initial event or adjacent history proves observation.
            confirmed=(day<start or row['version']==1 and (row['action'],row['state'])==initial or
                       prev is not None and row['version']==prev[0]+1 and stamp>=prev[2])
            if confirmed:
                if observed is None or day<observed:observed=day
                if day>=start and prev is not None and row['version']==prev[0]+1 and stamp>=prev[2] and row['state']!=prev[1]:
                    counts[day]+=1
            previous[row['card']]=(row['version'],row['state'],stamp)
    return counts,observed


def authorized_ids(c,u,section,regs,docs,tasks):
    role=u['role']
    if section=='organizations':
        if role not in {'president','apu'}:return None
        return [r['id'] for r,_ in regs[section]]
    if section in {'contracts','objects'}:
        if role not in {'president','kau','member'}:return None
        rows=[r for r,_ in regs[section]]
        scope=contracts.ContractListScope(c,u,workspace5.SECTIONS[section],rows)
        return [r['id'] for r in rows if role=='president' or scope.full_scope(r)]
    if section=='documents6':
        # Detail explicitly withholds history from UIT and members.
        if role not in {'president','apu','kau'}:return None
        return [v['id'] for v in docs['items']]
    if section=='tasks6':
        if role=='member':return None
        return [v['id'] for v in tasks['items'] if role!='uit' or v.get('technical') is True]
    return None


def series(c,u,section,ids,start,at):
    label=HISTORY_SPEC.get(section,('','','История недоступна'))[2]
    note=EVENT_NOTE
    if ids is None:
        availability='not_applicable';counts=Counter();observed=None
        note='Для этого направления и активной роли нет разрешённой истории переходов.'
    else:
        end=at+dt.timedelta(days=1)
        if section in {'organizations','contracts','objects'}:
            counts,observed=diff_events(c,section,ids,u['role'],u['login'],start,end)
        else:
            counts,observed=state_events(c,section,ids,start,end)
        availability='available' if observed is not None else 'no_history'
        if observed is None:note='Нет подтверждённых наблюдений по доступным сейчас карточкам. '+note
    days=[start+dt.timedelta(days=i) for i in range((at-start).days+1)]
    points=[{'date':d.isoformat(),'value':counts[d] if observed is not None and d>=observed else None} for d in days]
    return {'key':section+'_transitions','section':section,'label':label,'unit':'events',
            'availability':availability,'points':points,'note':note}


def dashboard(c,u,period,direction):
    # Single SQLite read snapshot. Reuse existing scoped projections and current
    # aggregation (no detail calls or second load). Do not trigger due-notice writes.
    at=workspace5.today()
    is7=os.environ.get('GUILD_PART07')=='1'
    if is7:import workspace7
    import workspace_next
    restricted_next=workspace_next.narrow(c,u)
    narrow=is7 and (u['role'] in workspace7.NARROW or restricted_next)
    if narrow:
        regs={};docs={'items':[]};tasks={'items':[]};result=workspace7.empty(u,at)
    else:
        regs=workspace5.get_all(c,u);result=workspace5._base_dashboard(c,u,all_rows=regs,at=at)
        docs=documents6.list_docs(c,u,{});tasks=tasks6.get_list(c,u,{})
        notices=tasks6.notifications(c,u,refresh_due=False);workspace5.append_part6(c,u,result,at,lists=(docs,tasks,notices))
    if is7 and not restricted_next:workspace7.append(c,u,result,at)
    is8=os.environ.get('GUILD_PART08')=='1'
    if is8 and not restricted_next:
        import workspace8
        workspace8.append(c,u,result,at)
    if workspace_next.p9() or workspace_next.p11():workspace_next.append(c,u,result,at)
    import employee_actions
    employee_actions.attach(c,u,result,at)
    directions=[{'section':'all','title':'Все направления'}]+[
        {'section':r['section'],'title':r['title']} for r in result['registries']]
    allowed={r['section'] for r in directions}
    if direction not in allowed:org.fail(403,'Направление недоступно')
    current={key:[v for v in result[key] if direction=='all' or v['section']==direction]
             for key in ('metrics','charts')}
    start=at-dt.timedelta(days=int(period)-1) if period!='current' else None
    history=[]
    if start is not None:
        selected=[x['section'] for x in directions if x['section']!='all' and (direction==x['section'] or direction=='all' and (x['section'] in HISTORY_SPEC or is7 and x['section']=='membership7' or is8 and x['section'] in {'risks8','signals8'}))]
        for section in selected:
            if is7 and section=='membership7':history.append(workspace7.history(c,u,section,start,at));continue
            if is8 and section in {'risks8','signals8'}:history.append(workspace8.history(c,u,section,start,at));continue
            if section not in HISTORY_SPEC:
                history.append({'key':section+'_transitions','section':section,'label':'История событий','unit':'events','availability':'not_applicable','points':[{'date':(start+dt.timedelta(days=i)).isoformat(),'value':None} for i in range((at-start).days+1)],'note':'Для этого направления сейчас доступен только подтверждённый текущий срез.'});continue
            ids=authorized_ids(c,u,section,regs,docs,tasks);history.append(series(c,u,section,ids,start,at))
    return {'as_of':at.isoformat(),'role':u['role'],'period':period,'direction':direction,
            'from':start.isoformat() if start else None,'to':at.isoformat() if start else None,
            'directions':directions,'current':current,'history':history,
            'snapshot':{k:result[k] for k in ('as_of','role','registries','part06','unread','action_items','action_count','employee_actions','notes','part07','membership_action_count','membership_action_items','membership_can_create','part08','risk_action_count','risk_action_items','reference13') if k in result},
            'notes':['Текущий срез — доступные сейчас сведения; история — только подтверждённые переходы. '
                     'Пустые даты до начала наблюдений не означают ноль.']}


def get(c,u,path,query):
    if path!=PATH:return 404,{'error':'Не найдено'}
    try:
        if os.environ.get('GUILD_PART06')!='1' or not org.part4():org.fail(403,'Режим недоступен')
        period,direction=parse_query(query)
        c.execute('SAVEPOINT analytics_read')
        try:
            u=access.actor(c,u)
            return 200,dashboard(c,u,period,direction)
        finally:
            c.execute('RELEASE analytics_read')
    except org.Reject as exc:return exc.status,{'error':exc.message}
    except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректный запрос'}
