import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"source"))
from layout import CONFIG_ROOT, configure_imports
configure_imports()
from legacy import REG
# Each registry: owner, typed fields, allowed references. ! means required.
rows='''АПУ/УИТ|registry_number!:text,inn!:text,ogrn:text,director:text,level_vv:int,level_odo:int
АПУ|inn!:text,application_date:date,documents:text
АПУ/УИТ|organization!:ref1,exit_date:date,reason:text
КАУ|organization!:ref1,object!:ref5,customer:ref6,eis_id!:text,price:money,advance:money,start:date,end:date,previous_contract:ref4
КАУ|address!:text,object_code:text,commissioning:date
КАУ|inn!:text,contact:text
КАУ|inn!:text,object:ref5
КАУ|inn!:text,contract:ref4
АПУ/УИТ|organization!:ref1,nrs_number!:text,specialty:text
УИТ|organization!:ref1,period!:text,answers:text
Профильный специалист|organization!:ref1,contract:ref4,requirement:text,evidence:text,remedy:text
КАУ|organization!:ref1,contract:ref4,likelihood:int,impact:int,measure:text
КК|organization!:ref1,contract:ref4,inspection_date:date,act:text
ДК|organization!:ref1,inspection!:ref13,hearing:date,decision:text
Юридический отдел|organization:ref1,contract:ref4,case_number!:text,claim_amount:money,hearing:date
Юридический отдел|organization:ref1,contract:ref4,amount:money,claim_date:date
Главный бухгалтер|fund_type!:text,as_of!:date,balance:money,required_amount:money
Главный бухгалтер|organization!:ref1,fund:ref17,principal:money,remaining:money,agreement:text
Бухгалтерия/юрист|loan!:ref18,security_type:text,value:money,expiry:date
Заместитель главного бухгалтера|organization!:ref1,period!:text,accrued:money,paid:money
Секретарь Совета|meeting:ref33,decision_number!:text,decision_date:date
Секретарь Совета|decision:ref21,organization:ref1,result:text
Секретарь исполнительного органа|meeting:ref33,result:text
АПУ|organization:ref1,received:date,subject:text
АПУ|organization:ref1,order_number:text,contact:text
УИТ|accreditation_number:text,scope:text,expiry:date
Технический совет|object:ref5,work_type:text,recommendation:text
Комитет развития|category:text,recommendation:text
Общественная инспекция|contract:ref4,customer:ref6,recommendation:text
АПУ/юрист|document_number:text,version:text,approved:date
АХО|supplier:text,amount:money,end:date
АХО/бухгалтерия|inventory_number!:text,location:text,value:money
Секретариаты|meeting_date:date,agenda:text,minutes:text
УИТ|publication_date:date,url:text
Юрист/УИТ|act_number:text,effective_date:date,summary:text
Секретарь Совета|meeting_date:date,agenda:text,format:text
АПУ/УИТ|assembly!:ref36,organization!:ref1,representative:text
АПУ|participant!:ref37,document_number:text,expiry:date
Секретарь Совета|assembly!:ref36,organization!:ref1,proposal:text
Счетная комиссия|assembly!:ref36,question:text,votes_for:int,votes_against:int,abstained:int
Секретарь Совета|assembly!:ref36,vote:ref40,decision_number:text
Секретарь Совета|decision!:ref41,result:text,evidence:text
УИТ|login!:text,department:text
УИТ|user!:ref43,resource:text,permission:text
УИТ|agent_code!:text,functional_owner:text
УИТ|agent!:ref45,version:text,instructions:text
УИТ|agent!:ref45,contract:ref4,task:text
УИТ|task!:ref47,result:text,verification:text
УИТ|event_date:date,severity:text,description:text
УИТ|user:ref43,action:text,record_key:text
УИТ|backup_date:date,location:text,restore_test:text
УИТ|url:text,frequency:text,last_check:date
УИТ|source:ref52,interface:text,mode:text
УИТ|agent:ref45,result:ref48,description:text
УИТ/бухгалтерия|period:text,category:text,amount:money'''.splitlines()
assert len(rows)==len(REG)==55
schema=[]
for i,(name,row) in enumerate(zip(REG,rows),1):
 owner,fields=row.split('|'); fs=[]
 for f in fields.split(','):
  key,t=f.split(':'); fs.append(dict(key=key.rstrip('!'),required=key.endswith('!'),type='ref' if t.startswith('ref') else t,**({'target':int(t[3:])} if t.startswith('ref') else {})))
 schema.append(dict(id=i,name=name,owner=owner,fields=fs))
(CONFIG_ROOT/'schema.json').write_text(json.dumps(schema,ensure_ascii=False,indent=2),encoding='utf-8')
