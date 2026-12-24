"""Part 3: exclusively synthetic organization, contract and object fixtures."""
import secrets
import part2_launch

DB_NAME='pilot-part03.sqlite3'
MARKER=part2_launch.PART3_MARKER


def seed(c,part4=False):
    import contracts, organization, portal
    if not part4:
        c.execute('CREATE TABLE part3_training(marker TEXT PRIMARY KEY NOT NULL)')
        c.execute('INSERT INTO part3_training VALUES(?)',(MARKER,))
    credentials=part2_launch.seed(c,part3=True)
    def by_label(label):return next(x['login'] for x in credentials if x['label']==label)
    member_a,member_b=by_label('Член А'),by_label('Член Б')
    actor_a,actor_b=by_label('КАУ А'),by_label('КАУ Б')
    org_a,org_b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(m,)).fetchone()[0] for m in (member_a,member_b))
    login='training-kau-a-review-'+secrets.token_hex(4)
    password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
    c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,'kau',salt,portal.digest(password,salt)))
    organization.grant_scope(c,login,org_a)
    credentials.append({'role':'kau','label':'КАУ А — второй проверяющий','login':login,'password':password})
    # The backend owns all business validation, version/history and link integrity.
    contracts.seed_demo(c,org_a,org_b,actor_a,actor_b,member_a,member_b)
    return credentials
