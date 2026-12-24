"""Part 5 synthetic workflow fixture; dashboard counts derive from actual records."""
import base64
import datetime as dt
import part2_launch, part4_launch

DB_NAME='pilot-part05.sqlite3'
MARKER=part2_launch.PART5_MARKER


def seed(c,part6=False):
    import access, contracts, organization
    if not part6:
        c.execute('CREATE TABLE part5_training(marker TEXT PRIMARY KEY NOT NULL)')
        c.execute('INSERT INTO part5_training VALUES(?)',(MARKER,))
    credentials=part4_launch.seed(c,part5=True)
    by_label=lambda label:next(x for x in credentials if x['label']==label)
    kau=by_label('КАУ А')
    reviewer=by_label('КАУ А — второй проверяющий')
    member=by_label('Член А')
    org_a=c.execute('SELECT organization FROM member_accounts WHERE login=?',(member['login'],)).fetchone()[0]
    obj=c.execute("SELECT id FROM entries WHERE registry=5 AND json_extract(data,'$.external_id')='PART3-DEMO-O1'").fetchone()[0]
    today=dt.datetime.now(dt.timezone.utc).date()
    def day(delta):return (today+dt.timedelta(days=delta)).isoformat()
    def step(actor,path,body,expected=200):
        # Reuse real validated operations, including versioning, scope and
        # independent review, rather than inventing dashboard values.
        code,out=contracts.post(c,actor,path,body)
        if code!=expected:raise RuntimeError('Не удалось создать учебный сценарий: '+str(out.get('error',code)))
        return out
    def new_contract(i,state,end=None):
        data={'organization':org_a,'source':'Вымышленный учебный источник части 5',
              'external_id':f'PART5-DEMO-C{i}','number':f'УЧЕБНЫЙ-5-{i}',
              'date':day(-30),'subject':'Вымышленные учебные работы','customer':'Вымышленный заказчик',
              'currency':'RUB','price':str(5000*i),'start':day(-30)}
        if end is not None:data['end']=day(end)
        out=step(kau,'/api/contracts',{'title':f'Учебный договор части 5 №{i}','data':data,'reason':'Учебный сценарий части 5'},201)
        if state=='draft':return out
        path=f"/api/contracts/{out['id']}"
        if state=='confirmed':
            out=step(kau,path+'/links',{'version':out['version'],'action':'add','object_id':obj,'reason':'Учебная связь с общим объектом'})
            out=step(kau,path+'/files',{'version':out['version'],'name':'учебное-доказательство.txt','mime':'text/plain','visibility':'member','content_b64':base64.b64encode('Вымышленное учебное доказательство'.encode()).decode(),'reason':'Учебное вложение'})
        out=step(kau,path+'/submit',{'version':out['version'],'reason':'Учебная отправка на проверку'})
        if state in {'returned','confirmed'}:
            out=step(reviewer,path+'/review',{'version':out['version'],'action':'return' if state=='returned' else 'confirm','reason':'Учебное независимое рассмотрение'})
        return out
    new_contract(1,'draft')  # unknown due date is not a zero or an overdue item
    new_contract(2,'submitted',2)
    new_contract(3,'returned',15)
    overdue=new_contract(4,'confirmed',-2)
    new_contract(5,'confirmed',2)
    access.seed_task(c,4,overdue['id'],kau['login'],'Учебная просроченная задача по договору',day(-1))
    # Pending member correction: no automatic mutation of the organization.
    path=f'/api/organizations/{org_a}'
    code,out=organization.get(c,member,path,{})
    if code!=200:raise RuntimeError('Учебная организация недоступна')
    code,out=organization.post(c,member,path+'/request',{'version':out['version'],'kind':'correction','text':'Учебный запрос на проверку сведений'})
    if code!=200:raise RuntimeError('Не удалось подготовить учебную заявку: '+str(out.get('error',code)))
    return credentials
