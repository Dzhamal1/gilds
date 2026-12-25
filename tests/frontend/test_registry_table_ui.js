/* Shared registry table contracts. Deterministic DOM; actual browser acceptance separate. */
'use strict';
const {assetPath} = require('./asset_path.js');
const assert=require('node:assert/strict');
class Node{constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this._text='';this.value='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}append(...xs){this.children.push(...xs);}replaceChildren(...xs){this.children=[...xs];this._text='';}setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,f){this.handlers[k]=f;}focus(){}querySelector(){return null;}async fire(type='click',other={}){return this.handlers[type]?.({target:this,preventDefault(){},...other});}}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean);const all=(r,p)=>[...(p(r)?[r]:[]),...r.children.flatMap(x=>all(x,p))];const button=(r,t)=>find(r,x=>x.tagName==='button'&&x.textContent===t);const table=r=>find(r,x=>x.tagName==='table');const body=r=>find(r,x=>x.tagName==='tbody');const names=r=>body(r).children.map(x=>x.children[0].textContent);const delay=()=>new Promise(r=>setImmediate(r));
global.window={};global.document={createElement:t=>new Node(t)};require(assetPath('org.js'));require(assetPath('contracts.js'));require(assetPath('access_ui.js'));require(assetPath('workspace6.js'));
(async()=>{
 let opened=[];const rows=[{id:2,title:'Бета',data:{inn:'200'},status:'Новый'},{id:1,title:'Альфа',data:{inn:'100'},status:'Подтверждён'}];const m=new Node('main');await window.OrganizationUI.render(m,{role:'apu',api:async(path)=>path.includes('?')?{items:rows,total:2}:({...rows.find(x=>path.endsWith('/'+x.id)),capabilities:{},history:[],files:[],requests:[]}),onNavigate:id=>opened.push(id),part5:true});
 assert.ok(table(m),'organizations use a semantic table');assert.deepEqual(names(m),['Бета','Альфа']);assert.ok(find(m,x=>x.tagName==='th'&&x.attributes.scope==='col'));await button(m,'Наименование').fire();assert.deepEqual(names(m),['Альфа','Бета']);assert.equal(find(m,x=>x.tagName==='th'&&x.attributes['aria-sort']==='ascending').textContent,'Наименование');await button(m,'Наименование').fire();assert.deepEqual(names(m),['Бета','Альфа']);await body(m).children[1].fire('keydown',{key:'Enter'});await delay();assert.match(m.textContent,/Альфа/);assert.equal(table(m),undefined);assert.equal(opened.at(-1),1);
 const c=new Node('main');await window.ContractUI.render(c,{role:'kau',section:'contracts',api:async()=>({items:[{id:1,title:'Договор <img>',data:{number:'1',price:'10.10',currency:'RUB'},workflow:'confirmed'},{id:2,title:'Договор 2',data:{number:'2',price:'10.2',currency:'RUB'},workflow:'draft'}],total:2})});assert.ok(table(c));assert.equal(all(c,x=>x.tagName==='img').length,0);await button(c,'Текущая цена').fire();assert.deepEqual(names(c),['Договор <img>','Договор 2']);
 const d=new Node('main');await window.Workspace6.render(d,{section:'documents6',role:'uit',api:async()=>({items:[{id:2,title:'HIDDEN',state:'registered',deadline:'2027-01-03'}],total:1})});assert.ok(table(d));assert.doesNotMatch(d.textContent,/HIDDEN/);assert.match(d.textContent,/Документ №2/);
 const a=new Node('main');await window.AccessUI.render(a,{role:'uit',section:'access',api:async path=>path.endsWith('/me')?{login:'uit',role:'uit'}:{accounts:[{login:'a',name:'Альфа',role:'apu',active:true}],assignments:[{id:4,login:'a',role:'apu',scope_kind:'organization',scope_id:2,state:'active',reason:'Учебный приказ'}],capabilities:{manage:true}}});assert.ok(table(a));const local=find(a,x=>x.name==='registry_local_search');assert.ok(local,'employee table supports local permitted search');local.value='не найдено';await local.fire('input');assert.equal(table(a),undefined);local.value='Альфа';await local.fire('input');assert.ok(table(a));await button(a,'Назначения').fire();assert.ok(table(a));await button(a,'Назначение №4 · АПУ').fire();assert.match(a.textContent,/Учебный приказ/);assert.ok(button(a,'Отозвать'));await button(a,'К списку').fire();assert.ok(table(a));
 const many=Array.from({length:60},(_,i)=>({id:60-i,title:'Запись '+String(60-i).padStart(2,'0')}));const big=window.RegistryTable.table(many,[{label:'Наименование',value:x=>x.title}],{name:'Большой реестр',total:60});assert.equal(names(big).length,25);assert.match(big.textContent,/1–25 из 60/);await button(big,'Далее').fire();assert.match(big.textContent,/26–50 из 60/);await button(big,'Наименование').fire();assert.equal(names(big)[0],'Запись 01');assert.match(big.textContent,/1–25 из 60/);await button(big,'Далее').fire();await button(big,'Далее').fire();assert.equal(names(big).length,10);assert.ok(button(big,'Далее').disabled);assert.match(big.textContent,/51–60 из 60/);
 // A shared list's page, sort, size and scroll survive opening a row and remounting.
 const opts={part5:true,role:'apu',login:'test-a',viewState:{}};
 const defs=[{label:'Наименование',value:x=>x.title}];
 const state=window.RegistryTable.view(opts,'test-list');
 let clicked;
 const mem=window.RegistryTable.table(many,defs,{name:'Тест',open:x=>clicked=x.id,view:state,selection:['','all']});
 await button(mem,'Наименование').fire();
 const size=find(mem,x=>x.tagName==='select');size.value='50';await size.fire('change');
 await button(mem,'Далее').fire();
 mem.scrollTop=115;mem.scrollLeft=27;
 await button(mem,'Запись 51').fire();assert.equal(clicked,51);
 const restored=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view(opts,'test-list'),selection:['','all']});
 assert.match(restored.textContent,/51–60 из 60/);
 assert.equal(names(restored)[0],'Запись 51');assert.equal(find(restored,x=>x.tagName==='select').value,'50');
 assert.equal(restored.scrollTop,115);assert.equal(restored.scrollLeft,27);
 assert.equal(find(restored,x=>x.tagName==='th').attributes['aria-sort'],'ascending');
 const shrunk=window.RegistryTable.table(many.slice(0,40),defs,{name:'Тест',view:state,selection:['','all']});
 assert.equal(names(shrunk).length,40);assert.equal(shrunk.scrollTop,0);
 const explicit=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,initialFilter:'all'},'test-list'),selection:['','all']});
 assert.match(explicit.textContent,/1–25 из 60/);assert.equal(names(explicit)[0],'Запись 60');assert.equal(explicit.scrollTop,0);
 const switched=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,role:'kau'},'test-list'),selection:['','all']});assert.match(switched.textContent,/1–25 из 60/);
 const independent=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,viewState:{}},'test-list'),selection:['','all']});assert.equal(names(independent)[0],'Запись 60');
 await button(switched,'Наименование').fire();await button(switched,'Далее').fire();
 const changedQuery=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,role:'kau'},'test-list'),selection:['новый запрос','all']});assert.match(changedQuery.textContent,/1–25 из 60/);
 const otherLogin=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,login:'other',role:'kau'},'test-list'),selection:['новый запрос','all']});assert.equal(names(otherLogin)[0],'Запись 60');
 const otherRoute=window.RegistryTable.table(many,defs,{name:'Тест',view:window.RegistryTable.view({...opts,login:'other',role:'kau'},'different-list'),selection:['','all']});assert.equal(names(otherRoute)[0],'Запись 60');

 // Real organization list/detail/list, not just helper calls.
 let listRows=many.map(x=>({...x,data:{inn:'DEMO-'+x.id},quality:'непроверено',status:'Новый',archived:false,capabilities:{},history:[],files:[],requests:[]}));
 const orgOpts={part5:true,part4:true,role:'apu',login:'test-org',viewState:{},api:async path=>path.includes('?')?{items:listRows,total:listRows.length}:listRows.find(x=>path.endsWith('/'+x.id))};
 const orgMount=new Node('main');await window.OrganizationUI.render(orgMount,orgOpts);await button(orgMount,'Наименование').fire();await button(orgMount,'Далее').fire();await button(orgMount,'Запись 26').fire();await delay();await button(orgMount,'К списку').fire();await delay();assert.match(orgMount.textContent,/26–50 из 60/);assert.equal(names(orgMount)[0],'Запись 26');
 const drill=new Node('main');await window.OrganizationUI.render(drill,{...orgOpts,initialFilter:'unverified'});assert.match(drill.textContent,/1–25 из 60/);
 // Server paging: the fixture returns only one page, accurate count and metadata.
 const remoteRows=Array.from({length:60},(_,i)=>({id:i+1,title:'Remote '+String(i+1).padStart(2,'0'),data:{inn:'REMOTE'+(i+1)},quality:'непроверено',status:'Новый',archived:false,capabilities:{},history:[],requests:[],files:[]}));
 let requests=[];
 const remote=new Node('main'), remoteOpts={part5:true,role:'apu',login:'remote',viewState:{},api:async path=>{
   if(!path.includes('?')) return remoteRows.find(x=>path.endsWith('/'+x.id));
   const u=new URL(path,'http://127.0.0.1'); const args=u.searchParams; requests.push(Object.fromEntries(args));
   const limit=Number(args.get('limit')),offset=Number(args.get('offset'))||0;
   let sorted=[...remoteRows];
   if(args.get('order')==='desc') sorted.reverse();
   if(args.get('q'))sorted=sorted.filter(x=>x.title.includes(args.get('q')));
   return {items:sorted.slice(offset,offset+limit),limit,offset,total:sorted.length,sort:args.get('sort'),order:args.get('order'),next_offset:offset+limit<sorted.length?offset+limit:null};
 }};
 await window.OrganizationUI.render(remote,remoteOpts);
 assert.equal(requests[0].limit,'25');assert.match(remote.textContent,/1–25 из 60/);
 await button(remote,'Далее').fire();await delay();
 assert.equal(requests.at(-1).offset,'25');assert.match(remote.textContent,/26–50 из 60/);assert.equal(names(remote).length,25);
 await button(remote,'Наименование').fire();await delay();
 assert.equal(requests.at(-1).sort,'title');assert.equal(requests.at(-1).offset,'0');assert.match(remote.textContent,/1–25 из 60/);
 await button(remote,'Далее').fire();await delay();const chosen=names(remote)[0];await button(remote,chosen).fire();await delay();await button(remote,'К списку').fire();await delay();
 assert.equal(requests.at(-1).offset,'25');assert.match(remote.textContent,/26–50 из 60/);
 console.log('Registry table DOM tests passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
