"""Member-only cabinet composition; no duplicate business data or new access authority."""
import json
import access,organization as org,membership7_access as policy,selfcontrol7 as sc,membership7
from organization import Reject,fail

BASE='/api/cabinet7'
def get(c,u,path,q):
    if path!=BASE:return None
    if not policy.enabled():return 403,{'error':'Режим недоступен'}
    c.execute('SAVEPOINT cabinet7_read')
    try:
        u=policy.actor(c,u)
        if u['role']!='member':fail(403,'Личный кабинет доступен только члену')
        if q:raise ValueError('Некорректный запрос')
        ids=policy.permission_map(c,u['login'])
        if not ids:fail(403,'Нет действующего представительства')
        profiles=[id for id,(read,write) in ids.items() if 'profile' in read]
        projections=policy.membership_projection_map(c,profiles)
        facts=org.facts_batch(c,profiles,'member')
        active=policy.active_appointment_ids(c) if any('representatives' in r for r,w in ids.values()) else set()
        out=[];actions=[]
        for id,(read,write) in sorted(ids.items()):
            o={'id':id,'title':f'Организация №{id}','scopes':sorted(read),'write_scopes':sorted(write),'profile':None,'membership':None,'financial':None,'representatives':[],'actions':[]}
            if 'profile' in read:
                r=org.row(c,u,id);p=org.projection(c,u,r,facts,projections)
                o['title']=p['title'];o['profile']={k:v for k,v in p['data'].items() if k!='dues'}
                o['membership']=projections.get(id);o['financial']={'dues':p['data'].get('dues',[]),'payments':policy.confirmed_payments(c,u,id),'note':'Только подтверждённые учебные сведения; отсутствие данных не означает отсутствие задолженности.'}
            if 'representatives' in read:
                # The cabinet is a current team summary, not historical personnel correspondence.
                for r in c.execute("SELECT id,login,scopes,can_submit,start,end,appointment_id FROM membership_representatives7 WHERE org_id=? AND state='applied' ORDER BY id",(id,)):
                    if r['appointment_id'] in active:
                        o['representatives'].append({'id':r['id'],'login':r['login'],'scopes':json.loads(r['scopes']),'can_submit':bool(r['can_submit']),'start':r['start'],'end':r['end']})
            if 'selfcontrol' in write:
                for r in c.execute("SELECT id,state,deadline FROM selfcontrol_cases7 WHERE org_id=? AND state IN ('draft','returned') ORDER BY deadline,id",(id,)):
                    o['actions'].append({'section':'selfcontrol7','id':r['id'],'org_id':id,'label':'Доработать чек-лист' if r['state']=='returned' else 'Заполнить и передать чек-лист','deadline':r['deadline']})
            if 'profile' in write and policy.table(c,'membership_cases7'):
                for r in c.execute("SELECT id FROM membership_cases7 WHERE org_id=? AND state IN ('draft','returned','notified','refused','applied')",(id,)):
                    x=membership7.raw(c,r['id'])
                    if not membership7.can(c,u,x,'read'):continue
                    cap=membership7.caps(c,u,x)
                    if cap.get('submit') or cap.get('revise'):label='Исправить заявление' if x['state']=='returned' else 'Подать заявление'
                    elif cap.get('acknowledge'):label='Ознакомиться с учебным решением'
                    else:continue
                    a=membership7.basic(c,u,x)
                    o['actions'].append({'section':'membership7','id':x['id'],'org_id':id,'label':label,'deadline':a.get('deadline')})
            actions.extend(o['actions']);out.append(o)
        actions.sort(key=lambda x:(x.get('deadline') is None,x.get('deadline') or '',x['section'],x['id']))
        return 200,{'organizations':out,'actions':actions,'local_only':True}
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
    finally:c.execute('RELEASE cabinet7_read')
