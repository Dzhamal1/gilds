'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node{constructor(t){this.tagName=t;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}append(...n){this.children.push(...n);}replaceChildren(...n){this.children=n;this._text='';}setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,f){this.handlers[k]=f;}focus(){}fire(k='click'){return this.handlers[k]?.({preventDefault(){}});}}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean), button=(r,t)=>find(r,x=>x.tagName==='button'&&x.textContent===t), input=(r,n)=>find(r,x=>x.name===n), tick=()=>new Promise(r=>setImmediate(r));
global.window={confirm:()=>true};global.document={createElement:t=>new Node(t)};
require(assetPath('finance11_metadata.js'));require(assetPath('finance11_ui.js'));
const list=items=>({items,total:items.length,can_create:true});
(async()=>{
let calls=[],dirty;const mount=new Node('main');
const api=async(path,method='GET',body)=>{calls.push({path,method,body});if(path.includes('/funds'))return list([{fund:'VV',account_count:1,ledger_balance_cents:0,balance_cents:null,coverage:'partial'},{fund:'ODO',account_count:1,balance_cents:null,coverage:'unknown'}]);if(path.includes('/accounts'))return list([{id:1,fund:'VV',alias:'<img onerror=evil>',capabilities:{propose:true,evidence:true,reconcile:true,allocate:true,obligations:true}}]);if(path.includes('/entries/1'))return {id:1,kind:'movement',direction:'credit',active:false,reversed_by:2,account_id:1,amount_cents:100};if(path.includes('/entries'))return list([{id:1,kind:'movement',direction:'credit',amount_cents:100,account_id:1}]);if(path.includes('/imports/2'))return {id:2,account_id:1,state:'preview',version:1,capabilities:{submit:true},rows:[{id:3,line:1,state:'new',normalized:{purpose:'<script>evil</script>',amount:'1.00'}},{id:4,line:2,state:'invalid',diagnostic:'Ошибка'}]};if(path.includes('/imports'))return list([{id:2,account_id:1,state:'preview'}]);throw Error(path)};
await window.Finance11UI.render(mount,{section:'finance11-overview',role:'finance_operator',api});
assert.match(mount.textContent,/Неизвестно/);assert.match(mount.textContent,/0,00/);assert.equal(find(mount,x=>x.tagName==='img'),undefined);
await window.Finance11UI.render(mount,{section:'finance11-movements',role:'finance_operator',api,initialFilter:{fund:'VV'},initialId:1});
assert.ok(calls.some(x=>x.path.includes('/entries/1')));assert.match(mount.textContent,/Отменён/);assert.equal(button(mount,'Предложить распределение'),undefined);
await window.Finance11UI.render(mount,{section:'finance11-imports',role:'finance_operator',api,initialId:2,registerDirty:f=>dirty=f});
assert.match(mount.textContent,/Ошибка/);assert.equal(find(mount,x=>x.tagName==='script'),undefined);assert.ok(button(mount,'Отправить на проверку'));
await button(mount,'Отправить на проверку').fire();input(mount,'reason').value='Проверено';assert.equal(dirty.isDirty(),true);window.confirm=()=>false;assert.equal(dirty({clear:false}),false);window.confirm=()=>true;
input(mount,'reason_4').value='Исключена: недопустимая строка';await find(mount,x=>x.tagName==='form').fire('submit');await tick();const submitted=calls.find(x=>x.method==='POST');assert.equal(submitted.path,'/api/finance11/imports/2/action');assert.deepEqual(submitted.body,{version:1,action:'submit',reason:'Проверено',selected:[3],duplicate_reasons:{},excluded_reasons:{4:'Исключена: недопустимая строка'}});
// E2.4: both creation forms are reachable directly from the scoped imports list.
const imports=new Node('main');let importCalls=[],importDirty;
const importApi=(can_create=true,capability=true)=>async(path,method='GET',body)=>{
  importCalls.push({path,method,body});
  if(path.includes('/accounts'))return list([{id:1,fund:'VV',alias:'Учебный ВВ',capabilities:{reconcile:capability}},{id:2,fund:'ODO',alias:'Только чтение',capabilities:{reconcile:false}}]);
  if(method==='POST')return {id:5};
  if(path.endsWith('/imports/5'))return {id:5,account_id:1,state:'preview',version:1,capabilities:{submit:true},rows:[{id:6,line:1,state:'new',normalized:{purpose:'Учебная строка',amount:'1.00'}}]};
  if(path.includes('/imports'))return {items:[],total:0,can_create};
  throw Error(path);
};
const importOptions={section:'finance11-imports',role:'finance_operator',api:importApi(),registerDirty:f=>importDirty=f};
await window.Finance11UI.render(imports,importOptions);
assert.ok(button(imports,'CSV / JSON'),'direct file shortcut');
assert.ok(button(imports,'Ручная строка'),'direct manual shortcut');
const staleImportButton=button(imports,'CSV / JSON');
await button(imports,'Ручная строка').fire();
assert.ok(input(imports,'booking_date'));assert.equal(input(imports,'file'),undefined);assert.equal(input(imports,'coverage').value,'partial');
assert.deepEqual(input(imports,'account_id').children.map(x=>x.value),['','1']);
assert.equal(importCalls.filter(x=>x.method==='POST').length,0,'opening a form must not write');
// A stale list button cannot interrupt the form or skip its dirty guard.
input(imports,'source_ref').value='Учебный источник';window.confirm=()=>false;
await staleImportButton.fire();assert.ok(input(imports,'booking_date'));assert.equal(importDirty.isDirty(),true);
await button(imports,'CSV / JSON').fire();assert.ok(input(imports,'booking_date'),'dirty manual form stays open');
window.confirm=()=>true;
await button(imports,'CSV / JSON').fire();assert.ok(input(imports,'file'));assert.equal(input(imports,'booking_date'),undefined);assert.equal(input(imports,'format').value,'csv');
assert.equal(importCalls.filter(x=>x.method==='POST').length,0,'switching format must not write');
await button(imports,'Отмена').fire();assert.ok(button(imports,'Ручная строка'));
await button(imports,'Ручная строка').fire();
for(const [k,v] of Object.entries({account_id:'1',source_ref:'Учебный ввод',source_version:'1',observed_at:'2026-01-03',period_start:'2026-01-01',period_end:'2026-01-31',coverage:'partial',booking_date:'2026-01-02',direction:'credit',amount:'1.00',bank_source:'Учебный банк',purpose:'Учебная строка',evidence_id:'3'}))input(imports,k).value=v;
await find(imports,x=>x.tagName==='form').fire('submit');
const manualPost=importCalls.find(x=>x.method==='POST');
assert.equal(manualPost.path,'/api/finance11/imports');
assert.equal(manualPost.body.format,'manual');assert.equal(manualPost.body.source_kind,'manual_document');
assert.equal(JSON.parse(Buffer.from(manualPost.body.content_b64,'base64')).rows[0].account_alias,'Учебный ВВ');
assert.ok(button(imports,'Отправить на проверку'));assert.equal(importCalls.filter(x=>x.method==='POST').length,1,'preview only; independent approval untouched');
await button(imports,'Назад к реестру').fire();
const fileShortcut=button(imports,'CSV / JSON');
await fileShortcut.fire();
for(const [k,v] of Object.entries({account_id:'1',source_kind:'statement',source_ref:'Учебный файл',source_version:'1',observed_at:'2026-01-03',period_start:'2026-01-01',period_end:'2026-01-31',coverage:'partial',format:'json'}))input(imports,k).value=v;
const jsonSource=new TextEncoder().encode('{"schema_version":1,"rows":[]}');
input(imports,'file').files=[{name:'training.json',size:jsonSource.length,arrayBuffer:async()=>jsonSource.buffer}];
await find(imports,x=>x.tagName==='form').fire('submit');
const filePost=importCalls.filter(x=>x.method==='POST').at(-1);
assert.equal(filePost.path,'/api/finance11/imports');
assert.equal(filePost.body.format,'json');assert.equal(filePost.body.delimiter,undefined);
assert.equal(Buffer.from(filePost.body.content_b64,'base64').toString('utf8'),'{"schema_version":1,"rows":[]}');
assert.ok(button(imports,'Отправить на проверку'));
await window.Finance11UI.render(imports,{...importOptions,role:'uit',api:importApi()});
await fileShortcut.fire();assert.equal(input(imports,'format'),undefined,'old shortcut cannot reopen a form under another role');
// Server can_create is authoritative; technical role and revoked scope show neither shortcut.
for(const [role,canCreate,capability] of [['finance_operator',false,true],['finance_operator',undefined,true],['finance_operator',true,false],['uit',true,true]]){
  const restricted=new Node('main');
  await window.Finance11UI.render(restricted,{...importOptions,role,api:importApi(canCreate===undefined?null:canCreate,capability)});
  assert.equal(button(restricted,'CSV / JSON'),undefined,role+' restricted export');
  assert.equal(button(restricted,'Ручная строка'),undefined,role+' restricted manual');
}
const member=new Node('main');let unexpected=0;await window.Finance11UI.render(member,{section:'finance11-member',role:'member',orgId:9,api:async(path)=>{assert.equal(path,'/api/finance11/member-obligations/9');unexpected++;return {items:[{id:1,kind:'entry_fee',amount_cents:100,paid_cents:0,remaining_cents:100,payer_ref:'PRIVATE'}],acts:[]};}});
assert.equal(unexpected,1);assert.doesNotMatch(member.textContent,/PRIVATE/);assert.match(member.textContent,/1,00/);
const picker=new Node('main');let pickCalls=[];await window.Finance11UI.render(picker,{section:'finance11-member',role:'member',api:async(path)=>{pickCalls.push(path);if(path==='/api/cabinet7')return {organizations:[{id:9,title:'Моя организация',scopes:['profile']},{id:10,title:'Документы только',scopes:['documents']}]};if(path==='/api/finance11/member-obligations/9')return {items:[],acts:[]};throw Error(path);}});
assert.equal(button(picker,'Документы только'),undefined);assert.ok(button(picker,'Моя организация'));await button(picker,'Моя организация').fire();assert.deepEqual(pickCalls,['/api/cabinet7','/api/finance11/member-obligations/9']);
const casePicker=new Node('main');let caseCalls=[];await window.Finance11UI.render(casePicker,{section:'finance11-case',role:'applicant',api:async(path)=>{caseCalls.push(path);if(path.startsWith('/api/membership7/cases?'))return {items:[{id:42,title:'Моё заявление'}],next_cursor:null};if(path==='/api/finance11/case-obligations/42')return {items:[]};throw Error(path);}});assert.ok(button(casePicker,'Моё заявление'));await button(casePicker,'Моё заявление').fire();assert.equal(caseCalls.at(-1),'/api/finance11/case-obligations/42');
const chief=new Node('main');let reviewCalls=[];await window.Finance11UI.render(chief,{section:'finance11-acts',role:'finance_chief',initialId:8,initialFilter:{entity:'fund-acts'},registerDirty:f=>dirty=f,api:async(path,method='GET',body)=>{reviewCalls.push({path,method,body});if(path.includes('/accounts'))return list([{id:1,fund:'VV'}]);if(method==='POST'){let e=Error('Новая версия');e.status=409;throw e;}return {id:8,state:'pending',version:1,capabilities:{approve_act:false,return:false,reject:false},snapshot:{cash_balance_cents:0,accounts:[]}};}});assert.equal(button(chief,'Утвердить акт председателем'),undefined);
const chair=new Node('main');await window.Finance11UI.render(chair,{section:'finance11-acts',role:'president',initialId:8,initialFilter:{entity:'fund-acts'},registerDirty:f=>dirty=f,api:async(path,method='GET',body)=>{reviewCalls.push({path,method,body});if(path.includes('/accounts'))return list([{id:1,fund:'VV'}]);if(method==='POST'){let e=Error('Новая версия');e.status=409;throw e;}return {id:8,state:'pending',version:1,capabilities:{approve_act:true},snapshot:{cash_balance_cents:0,accounts:[]}};}});await button(chair,'Утвердить акт председателем').fire();input(chair,'reason').value='Сверено независимо';await find(chair,x=>x.tagName==='form').fire('submit');assert.match(chair.textContent,/Конфликт версии/);assert.equal(input(chair,'reason').value,'Сверено независимо');assert.deepEqual(reviewCalls.find(x=>x.method==='POST').body,{version:1,action:'approve_act',reason:'Сверено независимо'});assert.equal(dirty.isDirty(),true);
const loan=new Node('main');let loanCalls=[];await window.Finance11UI.render(loan,{section:'finance11-loans',role:'finance_operator',initialId:7,api:async(path,method='GET',body)=>{loanCalls.push({path,method,body});if(path.includes('/accounts'))return list([{id:1,fund:'ODO',alias:'Учебный счёт',capabilities:{propose:true,allocate:true}}]);if(method==='POST')return {id:11};if(path.includes('/loan-terms/11'))return {id:11,state:'pending',schedule:[],version:1};return {id:7,account_id:1,state:'confirmed',terms:{id:5,terms_version:1,maturity_date:'2027-01-01',schedule:[{slot_key:'S1',due_at:'2026-01-01',principal_due_cents:10000,interest_due_cents:null}]},summary:{principal_recorded_outstanding_cents:10000,interest_due_cents:null},capabilities:{create_terms:true}};}});
assert.match(loan.textContent,/100,00/);assert.match(loan.textContent,/Неизвестно/);assert.ok(button(loan,'Предложить новую версию условий'));assert.equal(button(loan,'Выдать займ'),undefined);await button(loan,'Предложить новую версию условий').fire();input(loan,'evidence_id').value='22';input(loan,'reason').value='Изменение графика';input(loan,'effective_from').value='2026-01-01';await find(loan,x=>x.tagName==='form').fire('submit');await tick();const term=loanCalls.find(c=>c.method==='POST');assert.equal(term.path,'/api/finance11/loans/7/terms');assert.deepEqual(term.body.schedule,[{slot_key:'S1',due_at:'2026-01-01',principal_due:'100.00',interest_due:null}]);
const tech=new Node('main');let techCalls=[];await window.Finance11UI.render(tech,{section:'finance11-movements',role:'uit',initialId:1,api:async(path)=>{techCalls.push(path);if(path.includes('/accounts'))return list([{id:1,fund:'ODO',alias:'PRIVATE-ACCOUNT',capabilities:{propose:true}}]);return {id:1,account_id:1,kind:'movement',amount_cents:999999,payer_ref:'PRIVATE-PAYER',evidence_id:22,capabilities:{confirm:true},purpose:'PRIVATE-PURPOSE'};}});assert.doesNotMatch(tech.textContent,/PRIVATE|9.999,99/);assert.equal(button(tech,'Подтвердить проверку'),undefined);assert.equal(button(tech,'Доказательство №22'),undefined);assert.equal(techCalls.length,2);
const apu=new Node('main');await window.Finance11UI.render(apu,{section:'finance11-case',role:'apu',initialId:42,api:async(path)=>{assert.equal(path,'/api/finance11/case-obligations/42');return {case_id:42,case_version:3,status:'confirmed_full',full_payment_date:'2026-01-03',payer_ref:'PRIVATE',items:[{amount_cents:999000}]};}});assert.match(apu.textContent,/Полностью подтверждено/);assert.doesNotMatch(apu.textContent,/PRIVATE|9.990,00/);
const denied=new Node('main');await window.Finance11UI.render(denied,{section:'finance11-movements',role:'member',api:async()=>{throw Error('MUST NOT READ');}});assert.doesNotMatch(denied.textContent,/MUST NOT READ/);
let release,active=true;const late=new Node('main');const p=window.Finance11UI.render(late,{section:'finance11-overview',role:'president',api:()=>new Promise(r=>release=r),isActive:()=>active});active=false;release(list([{fund:'VV',account_count:1,ledger_balance_cents:999999999}]));await p;assert.doesNotMatch(late.textContent,/9 999 999/);
const reused=new Node('main');let oldDetailResponse,staleFinanceBreadcrumbs=[];
const oldDetail=window.Finance11UI.render(reused,{section:'finance11-movements',role:'finance_operator',initialId:1,onNavigate:(...x)=>staleFinanceBreadcrumbs.push(x),api:async(path)=>path.includes('/accounts')?list([{id:1,fund:'VV',alias:'Счёт'}]):new Promise(r=>oldDetailResponse=r)});
await tick();await window.Finance11UI.render(reused,{section:'finance11-movements',role:'member',api:async()=>{throw Error('MUST NOT READ');}});oldDetailResponse({id:1,version:1,account_id:1,amount_cents:90000,state:'confirmed'});await oldDetail;assert.equal(staleFinanceBreadcrumbs.length,0,'old finance response cannot change new breadcrumbs');
console.log('Finance11 UI DOM contracts passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
