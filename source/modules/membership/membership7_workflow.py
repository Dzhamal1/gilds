"""Командные переходы дела членства: регистрация, проверки, Совет и исполнение.

Вызов осуществляется только существующим POST с SAVEPOINT. Каждый переход
повторно проверяет версию, полномочия и доказательства, а обновление и история
остаются атомарными. Отдельный модуль не даёт нового способа обойти маршрут.
"""
import datetime,os
from decimal import Decimal
from organization import fail

def perform(c,u,r,d):
    # Общие проверки и политика остаются в доменном фасаде. Ленивый импорт
    # сохраняет один источник правил и возможность подменить часы/политику
    # в автономных тестах без второго экземпляра состояния.
    from membership7 import (
        ACTIONS, ACTION_ROLES, CORRECTION_STEPS, action_stage, bump, can,
        check_version, date, detail, due_months, evidence, exact,
        finance11_enabled, finance11_marker, ident, increase_amounts,
        independent, level_payment_basis, level_values, meeting_record, now,
        payment_deadline, payment_requirements, policy, template, text, today,
        valid_payments, validate_signed_level_change, verified_governance_origin,
        verify_apply, verify_requirements, verify_stored_proof, workdays,
    )
    if not isinstance(d,dict):raise ValueError('Данные действия')
    action=d.get('action');required={'action','version','reason'};extras={'revise':{'changes'},'requirement':{'requirement_id','status','file_id'},'check':{'result','evidence_id'},'kk_confirm':{'result','evidence_id'},'finance_confirm':{'payments'},'council_decide':{'outcome','decision_number','registry_number','evidence_id','meeting','payment_requirements'},'council_sign':{'evidence_id'},'council_certify':{'evidence_id'},'notify':{'received_date'},'payment_extend':{'new_deadline','evidence_id','meeting'},'payment_expire':{'evidence_id'},'register':{'deadline','received_date','legal_date','legal_basis','evidence_id'},'assign':{'login','role','start','end'},'return':{'deadline'}}
    bound=None
    if os.environ.get('GUILD_PART12')=='1' and action in {'council_decide','payment_extend'}:
        # Legacy form cannot originate a new Council decision in cumulative mode.
        # Only the already-recorded exact external decision can populate the profile.
        exact(d,required|{'governance_decision_id','evidence_id'})
        check_version(u,r,d)
        if u['role']!='council' or not can(c,u,r,action):fail(403,'Нет полномочий исполнения решения')
        if not action_stage(r,u,action):fail(409,'Действие не соответствует текущему этапу')
        import next12_integration as newer
        kind='membership_payment_extension' if action=='payment_extend' else 'membership_'+r['kind']
        result,source=newer.verified_profile(c,u,d['governance_decision_id'],kind,'membership7',r['id'],r['version'])
        payload=result.get('source_payload')
        if not isinstance(payload,dict) or not isinstance(result.get('meeting'),dict):fail(409,'Нет подтверждённых реквизитов внешнего решения')
        proof=evidence(c,u,r,d['evidence_id'],own=True)
        if proof['sha256']!=result.get('protocol_sha256'):fail(409,'Файл дела не совпадает с зарегистрированным протоколом')
        base={k:d[k] for k in ('action','version','reason','evidence_id')}
        if action=='payment_extend':
            if payload.get('outcome')!='approve':fail(409,'Совет не утвердил продление срока оплаты')
            d=base|{'meeting':result['meeting'],'new_deadline':payload.get('new_deadline')}
        else:
            d=base|{'meeting':result['meeting'],'outcome':payload.get('outcome'),'decision_number':payload.get('decision_number'),'registry_number':payload.get('registry_number'),'payment_requirements':payload.get('payment_requirements')}
        bound=(result,source)
    if finance11_enabled():extras['finance_confirm']={'marker_id'}
    for a in CORRECTION_STEPS:extras[a]={'evidence_id'} if a!='correction_prepare' else set()
    extras['correction_certificate']|={'paid_levels','payment_amounts','certificate_number'}
    extras['correction_order']|={'order_number'}
    if action not in ACTIONS:raise ValueError('Действие неизвестно')
    exact(d,required,extras.get(action,set()));
    if u['role'] not in ACTION_ROLES[action]:fail(403,'Действие недоступно для роли')
    check_version(u,r,d);reason=text(d['reason'],'основание',2000)
    if not action_stage(r,u,action):fail(409,'Действие не соответствует текущему этапу')
    if not can(c,u,r,action):fail(403,'Действие недоступно')
    s=r['state'];actors=r['actors']|{action:u['login']};upd={};details={};public=True
    if action in CORRECTION_STEPS:
        _,_,nxt=CORRECTION_STEPS[action]
        if r['kind']!='level_correction':fail(403,'Отдельное дело исправления уровня')
        if action in {'correction_prepare'}:
            # technical execution only after signed, evidence-bound resolution
            decision=r['decision'];verify_stored_proof(c,r,decision['evidence_id'],decision['sha256'])
            cert=r['checks']['correction_certificate'];verify_stored_proof(c,r,cert['proof']['id'],cert['proof']['sha256'])
            if u['login'] in {decision['actor'],cert['actor']}:fail(403,'Независимый администратор реестра')
            policy().apply_membership(c,u,r,decision)
            proof=None
        else:proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        record={'actor':u['login'],'stamp':now(),'reason':reason,'proof':proof,'nonlegal':True}
        if action=='correction_certificate':
            levels=level_values(d.get('paid_levels'),'level_correction');amounts=d.get('payment_amounts');expected={'vv':str((Decimal(100)*levels['level_vv']).quantize(Decimal('.01')))}
            if levels['level_odo'] is not None:expected['odo']=str((Decimal(100)*levels['level_odo']).quantize(Decimal('.01')))
            if amounts!=expected:fail(409,'Учебная справка не соответствует синтетической методике v1')
            if any((levels[k] or 0)>(r['levels'][k] or 0) for k in levels):fail(409,'Исправление выше заявленного уровня')
            record.update(paid_levels=levels,payment_amounts=amounts,certificate_number=text(d.get('certificate_number'),'справка'))
        if action=='correction_order':
            cert=r['checks'].get('correction_certificate')
            if not cert:fail(409,'Нет справки главного бухгалтера')
            verify_stored_proof(c,r,cert['proof']['id'],cert['proof']['sha256'])
            if u['login']==cert['actor']:fail(403,'Независимый подписант')
            decision={'outcome':'approve','effective_date':today(),'decision_number':text(d.get('order_number'),'распоряжение'),'reason':reason,'registry_number':None,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now(),'certificate_number':cert['certificate_number']}
            upd.update(levels=cert['paid_levels'],decision=decision)
        upd.update(state=nxt,checks=r['checks']|{action:record},actors=actors)
        return detail(c,u,bump(c,u,r,action,reason,upd,record,public=False))
    if action=='assign':
        payload={k:d[k] for k in ('login','role','start','end') if k in d}|{'reason':reason};policy().assign_case(c,u,r,payload);details={'role':payload['role']};public=False
    elif action=='revise':
        changes=d.get('changes');exact(changes,set(),{'title','representative','levels','deadline'})
        if 'deadline' in changes:fail(403,'Изменение официального срока доступно при регистрации или возврате дела')
        if not changes:raise ValueError('Изменения отсутствуют')
        for k,v in changes.items():
            if k in {'title','representative'}:upd[k]=text(v,k)
            else:
                levels=level_values(v,r['kind']);
                if r['kind']=='level_change':increase_amounts(level_payment_basis(c,r)['levels'],levels)
                upd['levels']=levels
                old={x['id']:x for x in r['requirements']};new=template(r['kind'],levels)
                for i,p in enumerate(new):
                    if p['id'] in old and old[p['id']]['applicable']==p['applicable'] and levels==r['levels']:new[i]=old[p['id']]
                    else:p['revision']=old.get(p['id'],{}).get('revision',0)+1
                upd['requirements']=new
        details={'fields':sorted(changes)}
    elif action=='submit':
        if r['kind']=='level_change':increase_amounts(level_payment_basis(c,r)['levels'],r['levels'])
        upd.update(state='submitted',actors=actors)
    elif action=='register':
        policy().claim_case(c,u,r)
        if r['kind']=='exit':
            received=date(d.get('received_date'));legal=date(d.get('legal_date'));basis=text(d.get('legal_basis'),'основание юридической даты',2000)
            if received>today() or legal<received:fail(409,'Дата поступления или подтверждённая юридическая дата недопустима')
            proof=evidence(c,u,r,d.get('evidence_id'),'application');decision={'outcome':'approve','effective_date':legal,'received_date':received,'recorded_at':now(),'legal_basis':basis,'decision_number':'EXIT-'+str(r['id']),'registry_number':None,'reason':reason,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now()}
            policy().register_decision(c,u,r,decision)
            upd.update(state='notified',registered_at=now(),responsible=u['login'],actors=actors,decision=decision,notified_at=now())
            details={'receipt':'local_only','legal_basis':basis}
            return detail(c,u,bump(c,u,r,action,reason,upd,details))
        upd.update(state='registered',registered_at=r['registered_at'] or now(),responsible=u['login'],actors=actors)
        if r['kind'] in {'accept','reapply'}:
            first=c.execute("SELECT MIN(stamp) stamp FROM membership_events7 WHERE case_id=? AND action='submit'",(r['id'],)).fetchone()['stamp']
            upd['deadline']=due_months((first or r['created_at'])[:10],2)
        elif 'deadline' in d:upd['deadline']=date(d['deadline'],False)
    elif action=='return':
        # Freeze the earlier versions; old evidence remains, but verification must be renewed.
        req=[]
        for p in r['requirements']:
            q=p|{'status':('received' if p['file_id'] else 'missing') if p['applicable'] else 'not_applicable','reason':None,'actor':None,'stamp':None,'revision':p['revision']+1};req.append(q)
        upd.update(state='returned',requirements=req,checks={},payments=[],decision=None,actors={'created':r['created_by'],'return':u['login']})
        if 'deadline' in d:
            new=date(d['deadline'],False)
            if r['kind'] in {'accept','reapply'} and (not new or new>r['deadline']):fail(409,'Срок вне учебного предела двух месяцев')
            upd['deadline']=new
    elif action=='requirement':
        k=d.get('requirement_id');status=d.get('status');p=next((x for x in r['requirements'] if x['id']==k),None)
        if not p or status not in {'verified','missing','conflict','returned','not_applicable'}:raise ValueError('Позиция или состояние перечня')
        if status=='not_applicable' and p['applicable'] or not p['applicable'] and status!='not_applicable':fail(409,'Применимость определяется версией шаблона и заявленными уровнями')
        fid=d.get('file_id');proof=None
        if status=='verified':
            if fid is None or fid!=p['file_id'] or p['status'] not in {'received','conflict','returned','verified'}:fail(409,'Необходимо актуальное полученное доказательство')
            proof=evidence(c,u,r,fid,k)
        elif fid is not None:proof=evidence(c,u,r,fid,k)
        q=p|{'status':status,'reason':reason,'stamp':now(),'actor':u['login'],'revision':p['revision']+1}
        if proof:q.update(file_id=proof['id'],sha256=proof['sha256'])
        upd['requirements']=[q if x['id']==k else x for x in r['requirements']];details={'requirement_id':k,'status':status,'proof':proof}
    elif action in {'check','kk_confirm'}:
        if d.get('result') not in {'pass','fail'}:raise ValueError('Результат проверки')
        if action=='check' and d['result']=='pass':verify_requirements(c,r)
        if action=='kk_confirm' and d['result']=='pass':
            verify_requirements(c,r)
            if r['checks'].get('check',{}).get('result')!='pass':fail(409,'Отрицательная комплектность')
        if action=='kk_confirm':independent(r,u,action)
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='checked' if action=='check' else 'kk_confirmed',checks=r['checks']|{action:{'result':d['result'],'proof':proof,'actor':u['login'],'stamp':now(),'reason':reason}},actors=actors)
    elif action=='finance_reopen':
        independent(r,u,'finance_confirm')
        previous=r['checks'].get('finance_confirm',{});record=previous.get('marker')
        if not record or finance11_marker(c,r,record):fail(409,'Финансовая отметка действительна или не была подтверждена частью 11')
        d=r['decision'];deadline=payment_deadline(r['kind'],d['received_date'])
        if d.get('extension'):
            if r['kind']=='level_change' or set(d['extension'].get('signatures',{}))!={'president','council_secretary'}:fail(409,'Нет подтверждённого продления')
            deadline=date(d['extension']['new_deadline'])
        history={'previous_marker':record,'previous_finance_check':previous,'previous_payments':r['payments'],'previous_effective_date':d.get('effective_date'),'reason':reason,'actor':u['login'],'stamp':now()}
        checks={k:v for k,v in r['checks'].items() if k!='finance_confirm'}|{'finance_reopen':history}
        upd.update(state='notified',deadline=deadline,decision=d|{'effective_date':None},payments=[],checks=checks,actors=actors)
        details={'previous_marker':record,'requires_independent_finance_review':True}
    elif action=='finance_confirm':
        independent(r,u,action);record=None
        validate_signed_level_change(c,r)
        if finance11_enabled():
            confirmed=finance11_marker(c,r)
            if not confirmed or d.get('marker_id')!=confirmed[1]['marker_id']:fail(409,'Нет актуальной независимой финансовой отметки части 11')
            marker,record=confirmed
            payments=[{'kind':o['kind'],'amount':str((Decimal(o['amount_cents'])/100).quantize(Decimal('.01'))),'currency':'RUB','date':max(a['booking_date'] for a in o['allocations']),'source':'Подтверждённая учебная сверка части 11','quality':'confirmed'} for o in marker['required_obligations']]
        else:payments=valid_payments(c,u,r,d.get('payments'))
        effective=max([r['decision']['decision_date'],*(p['date'] for p in payments)])
        decision=r['decision']|{'effective_date':effective}
        check={'result':'pass','actor':u['login'],'stamp':now(),'reason':reason,'applicable':sorted(p['kind'] for p in payments)}
        if record:check['marker']=record
        upd.update(state='finance_confirmed',payments=payments,decision=decision,deadline=workdays(effective,5),checks=r['checks']|{action:check},actors=actors)
    elif action=='council_decide':
        independent(r,u,action);outcome=d.get('outcome')
        if outcome not in {'approve','refuse'}:raise ValueError('Решение Совета')
        if outcome=='approve' and r['checks'].get('kk_confirm',{}).get('result')!='pass':fail(409,'Нет положительного заключения')
        number=text(d.get('decision_number'),'номер решения');reg=text(d.get('registry_number'),'реестровый номер',100,False) or None
        if outcome=='approve' and r['kind'] in {'accept','reapply'} and not reg:raise ValueError('Реестровый номер')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True);meeting=bound[0]['meeting'] if bound else meeting_record(d.get('meeting'))
        held=date(bound[0]['held_on']) if bound else today()
        chair={'login':meeting['chair_login'],'role':'president'}
        if (not bound and not can(c,chair,r,'council_sign')) or chair['login'] in {u['login'],r['created_by'],r['applicant_login']}:fail(403,'Нет действующей компетенции независимого председательствующего')
        if outcome=='approve' and r['kind'] in {'accept','reapply'} and r['deadline'] and r['deadline']<held:fail(409,'Истёк срок проверки; требуется документированное рассмотрение просрочки')
        basis=level_payment_basis(c,r) if outcome=='approve' and r['kind']=='level_change' else None
        requirements=payment_requirements(r,d.get('payment_requirements'),basis) if outcome=='approve' else {}
        decision={'outcome':outcome,'effective_date':None,'decision_date':held,'decision_number':number,'registry_number':reg,'reason':reason,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now(),'meeting':meeting,'payment_requirements':requirements,'payment_methodology':'synthetic-delta-v1' if basis else 'synthetic-v1','signatures':{}}
        if basis:decision['level_basis']=basis
        upd.update(state='council_recorded',decision=decision,actors=actors);public=False
    elif action=='council_reopen':
        if os.environ.get('GUILD_PART12')=='1' and (r['decision'].get('governance_origin') or r['decision'].get('pending_extension',{}).get('governance_origin')):fail(409,'Удостоверенное внешнее решение не отменяется локальной правкой')
        if s in {'payment_extension_recorded','payment_extension_signed'}:
            upd.update(state='notified',decision={k:v for k,v in r['decision'].items() if k!='pending_extension'})
        else:upd.update(state='kk_confirmed',decision=None)
        details={'withdrawn_unsigned_protocol':True,'previous_version':r['version']};public=False
    elif action in {'council_sign','council_certify'}:
        decision=r['decision']
        if r['kind']=='level_change' and decision.get('outcome')=='approve':validate_signed_level_change(c,r)
        if s in {'payment_extension_recorded','payment_extension_signed'}:
            ext=decision['pending_extension'];signatures=ext['signatures']
            actual=verified_governance_origin(c,r,ext) if os.environ.get('GUILD_PART12')=='1' else None
            if action=='council_sign' and not actual and u['login']!=ext['meeting']['chair_login']:fail(403,'Подписывает председательствующий')
            if u['login'] in {ext['actor'],*[v['login'] for v in signatures.values()]}:fail(403,'Нужен независимый подписант')
            proof=evidence(c,u,r,d.get('evidence_id'),own=True)
            if actual and proof['sha256']!=actual['chair_attestation' if action=='council_sign' else 'secretary_attestation']['evidence_sha256']:fail(409,'Нужна точная копия удостоверения из единого реестра')
            ext=ext|{'signatures':signatures|{u['role']:proof|{'login':u['login'],'nonlegal':True}}}
            if action=='council_certify':
                updated={k:v for k,v in decision.items() if k!='pending_extension'}|{'extension':ext}
                upd.update(state='notified',deadline=ext['new_deadline'],decision=updated,actors=actors)
                return detail(c,u,bump(c,u,r,action,reason,upd,{'approved_extension':True}))
            upd.update(state='payment_extension_signed',decision=decision|{'pending_extension':ext},actors=actors)
            return detail(c,u,bump(c,u,r,action,reason,upd,{},public=False))
        signatures=decision['signatures']
        actual=verified_governance_origin(c,r,decision) if os.environ.get('GUILD_PART12')=='1' else None
        if action=='council_sign' and not actual and u['login']!=decision['meeting']['chair_login']:fail(403,'Подписывает председательствующий')
        if u['login'] in {decision['actor'],r['created_by'],r['applicant_login'],* [x['login'] for x in signatures.values()]}:fail(403,'Нужен независимый подписант')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        if actual and proof['sha256']!=actual['chair_attestation' if action=='council_sign' else 'secretary_attestation']['evidence_sha256']:fail(409,'Нужна точная копия удостоверения из единого реестра')
        decision=decision|{'signatures':signatures|{u['role']:proof|{'login':u['login'],'nonlegal':True}}}
        if action=='council_certify' and decision['outcome']=='approve' and r['kind']=='exclusion':
            decision=decision|{'effective_date':date(actual['source_payload']['effective_date']) if actual else today(),'actor':u['login']}
            if actual:decision['legal_basis']=text(actual['source_payload']['effective_basis'],'основание даты',2000)
            policy().register_decision(c,u,r,decision)
        upd.update(state='council_signed' if action=='council_sign' else 'council_decided',decision=decision,actors=actors);public=False
    elif action=='notify':
        if not r['decision']:fail(409,'Отсутствует решение')
        received=date(d.get('received_date'))
        if received<r['decision']['decision_date'] or received>today():raise ValueError('Дата получения уведомления')
        approved=r['decision']['outcome']=='approve'
        if approved:validate_signed_level_change(c,r)
        upd.update(state='notified' if approved else 'refused',notified_at=now(),actors=actors,deadline=payment_deadline(r['kind'],received) if approved and r['kind'] not in {'exit','exclusion'} else None)
        upd['decision']=r['decision']|{'received_date':received,'notice_due':(datetime.date.fromisoformat(r['decision']['decision_date'])+datetime.timedelta(days=3)).isoformat()}
        details={'delivery':'local_only','outcome':r['decision']['outcome']}
    elif action=='payment_extend':
        decision=r['decision']
        if decision.get('extension') or decision.get('pending_extension'):fail(409,'Продление уже оформлено')
        new=date(d.get('new_deadline'));meeting=bound[0]['meeting'] if bound else meeting_record(d.get('meeting'))
        chair={'login':meeting['chair_login'],'role':'president'}
        if (not bound and not can(c,chair,r,'council_sign')) or chair['login']==u['login']:fail(403,'Нет действующего председательствующего')
        if not r['deadline'] or new<=r['deadline'] or new>(datetime.date.fromisoformat(r['deadline'])+datetime.timedelta(days=30)).isoformat():fail(409,'Превышен предельный срок')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='payment_extension_recorded',decision=decision|{'pending_extension':{'new_deadline':new,'meeting':meeting,'proof':proof,'reason':reason,'stamp':now(),'actor':u['login'],'signatures':{}}});public=False
    elif action=='payment_expire':
        if finance11_enabled() and finance11_marker(c,r):fail(409,'Есть своевременное подтверждение полной оплаты')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='payment_expired',actors=actors,checks=r['checks']|{'payment_expire':{'proof':proof,'reason':reason,'actor':u['login'],'stamp':now()}})
    elif action=='acknowledge':
        upd['acknowledgments']=r['acknowledgments']|{u['login']:now()};details={'read':True}
    elif action=='apply':
        independent(r,u,action);decision=r['decision']
        if not decision or decision['outcome']!='approve' or not r['notified_at'] or not decision.get('effective_date'):fail(409,'Не выполнены условия реестрового действия')
        if decision['effective_date']>today():fail(409,'Дата вступления решения в силу ещё не наступила')
        verify_apply(c,r);org_id=ident(policy().apply_membership(c,u,r,decision));upd.update(state='applied',org_id=org_id,applied_at=now(),actors=actors);details={'org_id':org_id,'effective_date':decision['effective_date']}
    if bound:
        origin={'decision_id':bound[0]['id'],'sha256':bound[0]['sha256'],'source_version':bound[1]['version'],'source_sha256':bound[1]['sha256']}
        if action=='payment_extend':upd['decision']['pending_extension']['governance_origin']=origin
        else:upd['decision']['governance_origin']=origin
        details['governance_origin']=origin
    if action in {'register','check','kk_confirm','finance_confirm','council_decide','notify','apply'}:details['receipt']={'login':u['login'],'role':u['role'],'stamp':now(),'received_state':s}
    updated=bump(c,u,r,action,reason,upd,details,public)
    if bound:newer.record_application(c,u,*bound)
    return detail(c,u,updated)
