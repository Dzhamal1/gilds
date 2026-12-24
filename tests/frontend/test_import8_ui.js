/* Import UI DOM event contracts, no browser/network or synthetic live account. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node {
 constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
 set textContent(v){this._text=String(v);this.children=[];}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=[...nodes];this._text='';}
 setAttribute(k,v){this.attributes[k]=String(v);}
 addEventListener(k,f){this.handlers[k]=f;}
 focus(){}
 async fire(type='click',other={}){return this.handlers[type]?.({preventDefault(){},...other});}
}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean);
const all=(r,p)=>[...(p(r)?[r]:[]),...r.children.flatMap(x=>all(x,p))];
const button=(r,t)=>find(r,x=>x.tagName==='button'&&x.textContent===t);
const input=(r,n)=>find(r,x=>x.name===n);
const submit=r=>find(r,x=>x.tagName==='form').fire('submit');
const delay=()=>new Promise(r=>setImmediate(r));
global.window={confirm:()=>true};
global.document={createElement:t=>new Node(t)};
const fs=require('node:fs');assert.ok(fs.existsSync(assetPath('import8_ui.js')),'Import8 UI module missing');
require(assetPath('import8_ui.js'));
const batch={id:1,organization:10,source:'Учебный источник',coverage:'Синтетика',observed_at:'2027-01-01',format:'csv',name:'test.csv',sha256:'proof-hash',size:24,row_count:1,counts:{staged:1},created:'2027-01-01'};
const row={id:2,line:1,version:4,state:'staged',external_id:'DEMO-1',record_id:9,base_version:3,changes:{price:{old:'1000.00',new:'1100.00'}},payload:{organization_inn:'1234567894',title:'<img src=x onerror=alert(1)>',price:'1100.00'},candidates:[{id:8,title:'Кандидат'}],reason:'Учебная сверка'};
const orgs={items:[{id:10,title:'Учебная Альфа',data:{inn:'1234567894'}},{id:11,title:'Другая запись',data:{inn:'1111111117'}}]};
(async()=>{
 let calls=[],dirty,moves=[];
 const mount=new Node('main');
 const api=async(path,method='GET',body)=>{calls.push({path,method,body});if(path.startsWith('/api/organizations'))return orgs;if(path==='/api/import8/upload')return {...batch,duplicate:false};if(path==='/api/import8/1')return {...batch,rows:[row]};if(path.startsWith('/api/import8?'))return {items:[batch],total:1,can_upload:true,can_review:true,can_manual:true};throw Error(path);};
 await window.Import8UI.render(mount,{section:'import8',role:'uit',api,registerDirty:f=>dirty=f,navigate:(...x)=>moves.push(x)});
 assert.ok(button(mount,'Загрузить файл'));assert.equal(button(mount,'Ручной ввод'),undefined);
 await button(mount,'Загрузить файл').fire();await delay();
 assert.doesNotMatch(mount.textContent,/Учебная Альфа|1234567894|Другая запись/);
 input(mount,'organization').value='10';input(mount,'source').value='Учебный источник';input(mount,'coverage').value='Синтетика';input(mount,'observed_at').value='2027-01-01';
 input(mount,'file').files=[{name:'bad.exe',size:2,arrayBuffer:async()=>new Uint8Array([65,66]).buffer}];
 await submit(mount);assert.equal(calls.filter(x=>x.method==='POST').length,0);
 input(mount,'file').files=[{name:'oversize.json',size:262145,arrayBuffer:async()=>{throw Error('must not read oversize');}}];
 await submit(mount);assert.equal(calls.filter(x=>x.method==='POST').length,0);
 input(mount,'file').files=[{name:'test.csv',size:2,arrayBuffer:async()=>new Uint8Array([65,66]).buffer}];
 assert.equal(dirty.isDirty(),true);window.confirm=()=>false;assert.equal(dirty({clear:false}),false);window.confirm=()=>true;
 await submit(mount);await delay();
 assert.deepEqual(calls.find(x=>x.method==='POST').body,{organization:10,source:'Учебный источник',coverage:'Синтетика',observed_at:'2027-01-01',name:'test.csv',format:'csv',content_b64:'QUI='});
 assert.doesNotMatch(mount.textContent,/DEMO-1|1100.00|Кандидат|onerror/);assert.equal(button(mount,'Подтвердить сверку'),undefined);assert.equal(dirty,null);
 assert.equal(moves.length,0);

 let currentRow={...row};calls=[];const km=new Node('main');
 const kaApi=async(path,method='GET',body)=>{calls.push({path,method,body});if(path.startsWith('/api/organizations'))return orgs;if(path==='/api/import8/manual')return batch;if(path==='/api/import8/1')return {...batch,rows:[currentRow]};if(path==='/api/import8/1/rows/2')return {...currentRow,history:[{version:1,state:'staged',reason:'Загружено'}]};if(path.endsWith('/review')){currentRow={...currentRow,state:body.action==='confirm'?'proposal_created':'staged',version:currentRow.version+1,request_id:77};return currentRow;}if(path.startsWith('/api/import8?'))return {items:[batch],total:1,can_upload:true,can_review:true,can_manual:true};throw Error(path);};
 await window.Import8UI.render(km,{section:'import8',role:'kau',api:kaApi,registerDirty:f=>dirty=f,navigate:(...x)=>moves.push(x)});
 assert.equal(button(km,'Загрузить файл'),undefined);assert.ok(button(km,'Ручной ввод'));
 await button(km,'Ручной ввод').fire();await delay();
 input(km,'organization').value='10';await input(km,'organization').fire('change');
 assert.equal(input(km,'organization_inn').value,'1234567894');
 input(km,'source').value='Учебный источник';input(km,'coverage').value='Синтетика';input(km,'observed_at').value='2027-01-01';input(km,'external_id').value='DEMO-1';input(km,'price').value='1100.00';
 await submit(km);await delay();
 assert.deepEqual(calls.find(x=>x.path==='/api/import8/manual').body,{organization:10,source:'Учебный источник',coverage:'Синтетика',observed_at:'2027-01-01',rows:[{organization_inn:'1234567894',external_id:'DEMO-1',price:'1100.00'}]});
 input(km,'row_filter').value='staged';await input(km,'row_filter').fire('change');
 await button(km,'Строка 1').fire();await delay();
 assert.match(km.textContent,/1000.00|1100.00/);assert.equal(all(km,x=>x.tagName==='img').length,0);
 assert.ok(button(km,'Обновить сверку'));assert.ok(button(km,'Подтвердить сверку'));
 await button(km,'Подтвердить сверку').fire();input(km,'reason').value='Проверено';assert.equal(dirty.isDirty(),true);await submit(km);await delay();
 assert.deepEqual(calls.find(x=>x.path.endsWith('/review')).body,{action:'confirm',version:4,reason:'Проверено'});
 assert.match(km.textContent,/Запрос №77/);assert.equal(button(km,'Подтвердить сверку'),undefined);
 await button(km,'Открыть договор №9').fire();assert.deepEqual(moves.at(-1),['contracts',9]);
 await button(km,'Назад к пакету').fire();await delay();assert.equal(input(km,'row_filter').value,'staged');assert.equal(button(km,'Строка 1'),undefined);
 input(km,'row_filter').value='';await input(km,'row_filter').fire('change');assert.ok(button(km,'Строка 1'));
 const stale=new Node('main');let staleCalls=[];
 await window.Import8UI.render(stale,{section:'import8',role:'kau',initialId:1,api:async(path,method='GET',body)=>{staleCalls.push({path,method,body});if(method==='POST')throw Error('Карточка изменилась; требуется новая сверка');if(path.endsWith('/rows/2'))return row;return {...batch,rows:[row]};},registerDirty:f=>dirty=f});
 await button(stale,'Строка 1').fire();await delay();await button(stale,'Подтвердить сверку').fire();input(stale,'reason').value='Сохранить основание';await submit(stale);assert.match(stale.textContent,/Карточка изменилась/);assert.equal(input(stale,'reason').value,'Сохранить основание');assert.equal(dirty.isDirty(),true);assert.ok(button(stale,'Проверить текущую версию'));assert.equal(staleCalls.filter(x=>x.method==='POST').length,1);
 const hidden=new Node('main');await window.Import8UI.render(hidden,{section:'import8',role:'president',initialId:1,api:async(path)=>path.endsWith('/rows/2')?{...row,state:'quarantined',payload:{title:'PRIVATE-FOREIGN'},history:[{reason:'PRIVATE-HISTORY'}]}:{...batch,rows:[{...row,state:'quarantined',external_id:'PRIVATE-KEY'}]}});
 assert.doesNotMatch(hidden.textContent,/PRIVATE-KEY/);await button(hidden,'Строка 1').fire();await delay();assert.doesNotMatch(hidden.textContent,/PRIVATE-FOREIGN|PRIVATE-HISTORY/);assert.equal(button(hidden,'Подтвердить сверку'),undefined);
 const other=new Node('main');let unexpected=0;await window.Import8UI.render(other,{section:'import8',role:'member',api:async()=>{unexpected++;return {items:[batch]};}});assert.equal(unexpected,0);assert.doesNotMatch(other.textContent,/Учебный источник/);
 const late=new Node('main');let release;
 const render=window.Import8UI.render(late,{section:'import8',role:'kau',api:()=>new Promise(r=>release=r)});
 late.isConnected=false;release({items:[batch],total:1,can_manual:true});await render;assert.doesNotMatch(late.textContent,/Учебный источник/);
 const reused=new Node('main');let oldBatchResponse,obsoleteNavigation=[];
 const oldOpen=window.Import8UI.render(reused,{section:'import8',role:'kau',initialId:1,onNavigate:(...x)=>obsoleteNavigation.push(x),api:()=>new Promise(r=>oldBatchResponse=r)});
 await window.Import8UI.render(reused,{section:'import8',role:'member',api:async()=>{throw Error('MUST NOT READ');}});
 oldBatchResponse(batch);await oldOpen;assert.equal(obsoleteNavigation.length,0,'old import response cannot change new breadcrumbs');
 console.log('Import8 DOM contracts passed (not actual browser)');
})().catch(e=>{console.error(e);process.exitCode=1;});
