"""Part 4: isolated synthetic fixture with dated, role-specific assignments."""
import datetime as dt
import os
import secrets
import part2_launch, part3_launch

DB_NAME='pilot-part04.sqlite3'
MARKER=part2_launch.PART4_MARKER


def seed(c,part5=False):
    import access, portal, organization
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
    # A separate short-lived appointment demonstrates the expiry notice without
    # taking away the account's existing operational appointment.
    end=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=2)).isoformat()
    access.seed_assignment(c,reviewer,'apu','organization',org_a,end=end)
    due=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=7)).date().isoformat()
    access.seed_task(c,1,org_a,by_label('АПУ А'),'Учебное поручение по карточке А',due)
    access.seed_task(c,1,org_a,dual,'Учебное уточнение сведений А',due)
    return credentials
