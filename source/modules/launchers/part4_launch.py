"""Part 4: isolated synthetic fixture with dated, role-specific assignments."""
import datetime as dt
import os
import secrets
import part2_launch, part3_launch

DB_NAME='pilot-part04.sqlite3'
MARKER=part2_launch.PART4_MARKER


def seed(c,part5=False):
    import access, portal, organization, authority_r
    if not part5:
        c.execute('CREATE TABLE part4_training(marker TEXT PRIMARY KEY NOT NULL)')
        c.execute('INSERT INTO part4_training VALUES(?)',(MARKER,))
    # Build the trusted previous synthetic fixture using its original validation;
    # Part 4 business calls require appointments and those are seeded afterwards.
    old={k:os.environ.pop(k) for k in ('GUILD_PART04','GUILD_PART05','GUILD_PART06') if k in os.environ}
    try:
        credentials=part3_launch.seed(c,part4=True)
    finally:
        os.environ.update(old)
    def by_label(label):
        return next(x['login'] for x in credentials if x['label']==label)
    org_a,org_b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(by_label(label),)).fetchone()[0] for label in ('Член А','Член Б'))
    def account(role,label,slug):
        login=f'training-{slug}-'+secrets.token_hex(4)
        password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
        credentials.append({'role':role,'label':label,'login':login,'password':password})
        return login
    dual=account('apu','АПУ А / КАУ Б','dual')
    reviewer=account('apu','АПУ А — второй проверяющий','apu-a-review')
    # Existing accounts and scopes migrate without broadening their subject limits.
    access.seed_from_legacy(c)
    access.seed_assignment(c,dual,'apu','organization',org_a)
    access.seed_assignment(c,dual,'kau','organization',org_b)
    access.seed_assignment(c,reviewer,'apu','organization',org_a,approve=True)
    # Separate, explicitly named synthetic competence fixtures. ACL grants alone
    # never create these mandates, and procedure scopes do not grant data access.
    until=access.future(3650)
    def mandate(login,role,procedure,kind,target):
        authority_r.seed(c,login,role,procedure,kind,target,end=until,basis='Согласованная учебная матрица R, явный стенд')
    mandate(by_label('Президент'),'president','authority_manage','process','authority')
    for target in (org_a,org_b):
        for proc in ('tasks_issue','regulated_execute'):mandate(by_label('Президент'),'president',proc,'organization',target)
    for service in ('apu','kau','uit'):
        for proc in ('tasks_issue','regulated_execute'):mandate(by_label('Президент'),'president',proc,'process',service)
    mandate(by_label('УИТ'),'uit','tasks_issue','process','uit')
    for login,role,target in [(by_label('АПУ А'),'apu',org_a),(by_label('АПУ Б'),'apu',org_b),(by_label('КАУ А'),'kau',org_a),(by_label('КАУ Б'),'kau',org_b),(dual,'apu',org_a),(dual,'kau',org_b),(reviewer,'apu',org_a),(by_label('КАУ А — второй проверяющий'),'kau',org_a)]:
        for proc in ('tasks_issue','regulated_execute'):
            mandate(login,role,proc,'organization',target)
        if login in (reviewer,by_label('КАУ А — второй проверяющий'),by_label('КАУ А'),by_label('КАУ Б')):
            mandate(login,role,'documents_approve','organization',target)
        if role=='apu' and login==reviewer:mandate(login,role,'registry_id_correct','organization',target)
    for login,role in [(by_label('АПУ А'),'apu'),(reviewer,'apu'),(by_label('КАУ А'),'kau'),(by_label('КАУ А — второй проверяющий'),'kau')]:
        for proc in ('tasks_issue','regulated_execute'):mandate(login,role,proc,'process',role)
        if login in (reviewer,by_label('КАУ А — второй проверяющий')):mandate(login,role,'documents_approve','process',role)
    # A separate short-lived appointment demonstrates the expiry notice without
    # taking away the account's existing operational appointment.
    end=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=2)).isoformat()
    access.seed_assignment(c,reviewer,'apu','organization',org_a,end=end)
    due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=7)).date().isoformat()
    access.seed_task(c,1,org_a,by_label('АПУ А'),'Учебное поручение по карточке А',due)
    access.seed_task(c,1,org_a,dual,'Учебное уточнение сведений А',due)
    return credentials
