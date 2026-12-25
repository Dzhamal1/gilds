"""Связанные карточки для сводки организации.

SQL выбирает точные идентификаторы связей. Документы и поручения проходят
штатные пакетные проекции чтения; остальные домены — свой GET. Исходные
закрытые поля не выдаются.
"""
import json
import os

def enabled(part):
    return os.environ.get(f'GUILD_PART{part:02}') == '1'

def exists(c,table):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone())

def candidates(c,table,field,org_id):
    # Имена таблиц и полей — только внутренние константы ниже.
    if not exists(c,table):
        return []
    return [x[0] for x in c.execute(f'SELECT id FROM {table} WHERE {field}=? ORDER BY id',(org_id,))]

def authorized(module,c,u,path):
    result=module.get(c,u,path,{})
    return result[1] if result and result[0]==200 and isinstance(result[1],dict) else None

def link(section,row,prefix,*,title=None,state=None,deadline=None,target_id=None):
    item={'section':section,'id':row['id'],'title':title or f'{prefix} №{row["id"]}'}
    if target_id is not None:item['target_id']=target_id
    if isinstance(state,str):item['state']=state
    if isinstance(deadline,str):item['deadline']=deadline
    # Финансовые суммы берутся только из готовой проекции, а не
    # пересчитываются по количеству документов или статусу.
    if section in {'finance11-member','finance11-obligations'}:
        for k in ('amount_cents','remaining_cents'):
            if k in row and (row[k] is None or type(row[k]) is int):item[k]=row[k]
    return item

def same_id(value,id):
    return type(value) is int and value==id

def related_documents(c,u,ids,expected):
    """Apply the native document list scope, then the detail's link mask.

    Only projection metadata enters organization summary; no history, body,
    attachments or internal proof details are materialized per candidate.
    """
    import access,documents6 as doc,tasks6
    from organization import Reject
    if not ids or not doc.enabled():return [],[]
    rows=doc.load_document_rows(c,ids)
    scope=doc.DocumentReadScope(c,u,rows)
    visible=[]
    for r in rows:
        if not doc.access_read(c,u,r,scope):continue
        links=[x for x in r['links'] if access.covers(c,u,x['registry'],entry_id=x['entry_id'])] if u['role']=='member' else r['links']
        if any((x.get('registry'),x.get('entry_id')) in expected for x in links):visible.append(r)
    scope.prepare_capabilities(c,visible)
    documents=[]
    for r in sorted(visible,key=lambda x:x['id']):
        try:row=doc.list_projection(c,u,r,scope)
        except (Reject,ValueError,TypeError,KeyError,OverflowError,UnicodeError):continue
        documents.append(link('documents6',row,'Документ',title=row.get('title'),state=row.get('state'),deadline=row.get('deadline')))
    if not documents or u['role']=='member' or not exists(c,'business_tasks6'):return documents,[]
    doc_ids=[row['id'] for row in documents]
    task_scope=tasks6.TaskReadContext(c);task_scope.prepare_documents(doc_ids)
    tasks=[]
    for raw in c.execute('SELECT * FROM business_tasks6 WHERE doc_id IN (SELECT value FROM json_each(?)) ORDER BY doc_id,id',(json.dumps(doc_ids),)):
        try:
            t=tasks6.decode_task(raw)
            if not tasks6.visible(c,u,t,task_scope):continue
            row=tasks6.view(c,u,t,scope=task_scope)
        except (Reject,ValueError,TypeError,KeyError,OverflowError):continue
        tasks.append(link('tasks6',row,'Поручение',title=row.get('description'),state=row.get('state'),deadline=row.get('deadline')))
    return documents,tasks

def related(c,u,org_id,contract_ids,object_ids):
    role=u['role']
    if role=='uit':return []  # техническая роль не получает раскрытие бизнес-связей.
    groups=[];sources=set()
    def group(title,items):
        if items:groups.append({'title':title,'items':items})
    def direct(table,field,mod,path,section,prefix,*,title_field=None,state_field='state',deadline_field='deadline',org_fields=()):
        items=[]
        for id in candidates(c,table,field,org_id):
            row=authorized(mod,c,u,f'{path}/{id}')
            if not row or not same_id(row.get('id'),id):continue
            if org_fields and not any(same_id(row.get(k),org_id) for k in org_fields):continue
            items.append(link(section,row,prefix,title=row.get(title_field) if title_field else None,state=row.get(state_field),deadline=row.get(deadline_field)))
        return items
    # Дела с точной связью, без поиска по названию или ИНН. Для члена API
    # скрывает org_id в карточке, но сама проверка read требует своего дела и
    # действующего права profile именно на эту организацию.
    if enabled(7):
        import membership7 as m
        items=direct('membership_cases7','org_id',m,m.BASE,'membership7','Дело членства',title_field='title',org_fields=() if role=='member' else ('org_id',))
        group('Дела членства',items)
        sources.update(('membership7',x['id']) for x in items)
    if enabled(9):
        import control9_schedule as schedule,control9_findings as findings,control9_acts as acts
        inspections=direct('control9_inspections','organization',schedule,schedule.BASE+'/inspections','control9-inspections','Проверка',deadline_field='end',org_fields=('org_id','organization'))
        group('Проверки КК',inspections)
        # GET акта сам проверяет область текущего эпизода членства.
        group('Несоответствия',direct('findings9','organization',findings,findings.BASE,'control9-findings','Замечание',title_field='subject_key',org_fields=('organization',)))
        group('Акты КК',direct('acts9','organization',acts,acts.BASE,'control9-acts','Акт КК',deadline_field='objection_due',org_fields=('organization',)))
    if enabled(8):
        import risks8 as risk
        table='risk_publications8' if role=='member' else 'risk_cases8'
        items=[]
        for id in candidates(c,table,'organization',org_id):
            row=authorized(risk,c,u,f'{risk.BASE}/{id}')
            if not row or not same_id(row.get('id'),id):continue
            # Только видимые договоры и актуальная точная область. Публикация
            # члена не раскрывает состояние внутреннего дела риска.
            if row.get('contract_id') not in contract_ids:continue
            if role!='member' and not same_id(row.get('organization'),org_id):continue
            items.append(link('risks8',row,'Опубликованный результат' if role=='member' else 'Дело риска',state=None if role=='member' else row.get('state'),deadline=row.get('deadline')))
        group('Опубликованные результаты рисков' if role=='member' else 'Риски КАУ',items)
    if enabled(11):
        import finance11_obligations as f
        if role=='member':
            projection=authorized(f,c,u,f'{f.BASE}/member-obligations/{org_id}')
            # Членская страница принимает ID организации, а не начисления.
            items=[]
            if projection and same_id(projection.get('org_id'),org_id):
                for row in projection.get('items',[]):
                    items.append(link('finance11-member',row,'Начисление',state=row.get('status'),deadline=row.get('due'),target_id=org_id))
            group('Подтверждённые начисления',items)
        elif role in f.READ_ROLES:
            group('Начисления и взносы',direct('f11_obligations','org_id',f,f.BASE+'/obligations','finance11-obligations','Начисление',title_field='reference',state_field='payment_state',deadline_field='due',org_fields=('org_id',)))
    if enabled(10):
        import discipline10 as dk,legal10 as legal
        cases=direct('dk10_cases','organization',dk,dk.BASE,'discipline10-cases','Дисциплинарное дело',title_field='subject',state_field='decision_state',org_fields=('organization',))
        group('Дисциплинарные дела',cases)
        sources.update(('disciplinary10',x['id']) for x in cases)
        legal_cases=direct('legal10_cases','org_id',legal,legal.BASE+'/cases','legal10-cases','Юридическое дело',title_field='title',org_fields=('org_id',))
        group('Юридические дела',legal_cases)
        if legal_cases and exists(c,'legal10_actions'):
            ids=[x['id'] for x in legal_cases]
            for a in c.execute('SELECT id FROM legal10_actions WHERE case_id IN (SELECT value FROM json_each(?))',(json.dumps(ids),)):
                if legal.payout_native_read(c,u,a[0]):sources.add(('legal10',a[0]))
    if enabled(6) and exists(c,'documents6'):
        # Объект, разделяемый несколькими организациями, сам по себе не
        # подтверждает принадлежность чужого документа этой организации.
        own_objects={x[0] for x in c.execute('SELECT entry_id FROM co_meta WHERE organization=?',(org_id,)) if x[0] in object_ids}
        expected={(1,org_id)}|{(4,x) for x in contract_ids}|{(5,x) for x in own_objects}
        links_json=json.dumps([{'registry':r,'entry_id':i} for r,i in sorted(expected)])
        sql="""SELECT DISTINCT d.id FROM documents6 d JOIN json_each(d.links) x
                    JOIN json_each(?) wanted
                    ON json_extract(x.value,'$.registry')=json_extract(wanted.value,'$.registry')
                    AND json_extract(x.value,'$.entry_id')=json_extract(wanted.value,'$.entry_id')
                    ORDER BY d.id"""
        ids=[id for id, in c.execute(sql,(links_json,))]
        documents,tasks=related_documents(c,u,ids,expected)
        sources.update(('local',row['id']) for row in documents)
        group('Связанные документы',documents)
        group('Поручения',tasks)
    if enabled(12) and sources and exists(c,'g12_decisions'):
        import governance12_record as g
        # Ссылка на конкретный предметный источник обязательна; участие в
        # общем собрании или совпадение названия не связывают решение с членом.
        source_json=json.dumps([{'module':m,'id':i} for m,i in sorted(sources)])
        sql="""SELECT DISTINCT id FROM g12_decisions WHERE EXISTS(
          SELECT 1 FROM json_each(?) wanted WHERE
          (json_extract(source_ref,'$.module')=json_extract(wanted.value,'$.module')
           AND json_extract(source_ref,'$.id')=json_extract(wanted.value,'$.id'))
          OR EXISTS(SELECT 1 FROM g12_decision_points p WHERE p.decision_id=g12_decisions.id
           AND json_extract(p.source_ref,'$.module')=json_extract(wanted.value,'$.module')
           AND json_extract(p.source_ref,'$.id')=json_extract(wanted.value,'$.id'))) ORDER BY id"""
        decisions=[]
        for id, in c.execute(sql,(source_json,)):
            row=authorized(g,c,u,f'{g.BASE}/decisions/{id}')
            if not row or not same_id(row.get('id'),id):continue
            refs=[row.get('source_ref')]+[p.get('source_ref') for p in row.get('points',[])]
            if not any(isinstance(ref,dict) and (ref.get('module'),ref.get('id')) in sources for ref in refs):continue
            number=row.get('number');title=row.get('title')
            decisions.append(link('governance12-decisions',row,'Решение',title=' · '.join(x for x in (number,title) if x),state=row.get('outcome')))
        group('Решения органов',decisions)
    return groups
