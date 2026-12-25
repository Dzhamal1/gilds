/* Deterministic event-level smoke for the component without a browser binary.
   test_org_ui.py is the actual browser companion. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node {
  constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}
  get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
  set textContent(value){this._text=String(value);this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[...nodes];this._text='';}
  setAttribute(k,v){this.attributes[k]=v;}
  addEventListener(k,f){this.handlers[k]=f;}
  focus(){}
  querySelector(q){return find(this,n=>q==='input[type="search"]'&&n.tagName==='input'&&n.type==='search');}
  async fire(type='click',other={}){return this.handlers[type]?.({preventDefault(){},...other});}
}
const find=(root,pred)=>pred(root)?root:root.children.map(n=>find(n,pred)).find(Boolean);
const findAll=(root,pred)=>[...(pred(root)?[root]:[]),...root.children.flatMap(n=>findAll(n,pred))];
const button=(root,text)=>find(root,n=>n.tagName==='button'&&n.textContent===text);
const input=(root,name)=>find(root,n=>n.name===name);
const delay=()=>new Promise(resolve=>setImmediate(resolve));
global.window={};global.document={createElement:tag=>new Node(tag)};
require(assetPath('org.js'));
const source={id:1,title:'Учебная организация А',version:1,status:'Новое',quality:'confirmed',data:{inn:'DEMO',registry_number:'DEMO',director:'Учебный руководитель',address:'Старый адрес',level_vv:1,dues:[{period:'2027',paid:'0'}],nrs:[{nrs_number:'DEMO-NRS'}]},capabilities:{edit:true,upload:true,request:true},history:[],files:[],requests:[]};
(async()=>{
 let calls=[];let detail=structuredClone(source);const mount=new Node('main');let forceConflict=false;
 const api=async(path,method='GET',body)=>{calls.push({path,method,body});if(path.includes('?'))return {items:[detail],total:1,can_create:true};if(path.endsWith('/edit')){if(forceConflict){forceConflict=false;detail={...detail,version:2,data:{...detail.data,address:'Изменение другого'}};throw Object.assign(Error('Конфликт версий'),{status:409});}detail={...detail,version:detail.version+1,data:{...detail.data,...body.changes}};return detail;}return detail;};
 await window.OrganizationUI.render(mount,{api,role:'apu',token:'test'});
 await button(mount,source.title).fire();await delay();
 await button(mount,'Руководитель').fire();assert.match(mount.textContent,/Учебный руководитель/);
 await button(mount,'Взносы').fire();assert.match(mount.textContent,/Оплачено0/);
 await button(mount,'НРС').fire();assert.match(mount.textContent,/DEMO-NRS/);
 await button(mount,'Редактировать').fire();assert.equal(input(mount,'level_vv'),undefined);
 input(mount,'address').value='Новый адрес';input(mount,'reason').value='Учебное основание';forceConflict=true;
 await find(mount,n=>n.tagName==='form').fire('submit');assert.equal(input(mount,'address').value,'Новый адрес');assert.match(mount.textContent,/Конфликт версий/);
 await button(mount,'Сравнить с актуальной версией').fire();assert.match(mount.textContent,/Изменение другого/);await button(mount,'Продолжить с актуальной версией').fire();
 await find(mount,n=>n.tagName==='form').fire('submit');assert.match(mount.textContent,/Новый адрес/);
 assert.equal(calls.filter(x=>x.path.endsWith('/edit'))[1].body.version,2);assert.deepEqual(calls.filter(x=>x.path.endsWith('/edit'))[1].body.changes,{address:'Новый адрес'});
 await button(mount,'Редактировать').fire();await button(mount,'Добавить запись НРС').fire();
 input(mount,'new_nrs_number').value='DEMO-NRS-2';input(mount,'new_nrs_specialty').value='Строительство';input(mount,'new_nrs_source').value='Учебная справка';input(mount,'reason').value='Новая запись';await find(mount,n=>n.tagName==='form').fire('submit');assert.deepEqual(calls.filter(x=>x.path.endsWith('/edit'))[2].body.changes,{nrs:[{nrs_number:'DEMO-NRS-2',specialty:'Строительство',source:'Учебная справка'}]});
 detail={...detail,title:'<img src=x onerror=alert(1)>',data:{inn:'DEMO-B'},capabilities:{edit:false,upload:false,request:true}};
 const m=new Node('main');calls=[];await window.OrganizationUI.render(m,{role:'member',token:'test',api:async(path,method,body)=>{calls.push({path,method,body});return path.includes('?')?{items:[detail],can_create:false,total:1}:detail;}});
 await button(m,detail.title).fire();await delay();assert.equal(findAll(m,n=>n.tagName==='img').length,0);assert.equal(button(m,'Создать организацию'),undefined);assert.equal(button(m,'Редактировать'),undefined);
 await button(m,'Подать заявку').fire();const select=input(m,'kind');assert.deepEqual(select.children.map(n=>n.value),['correction']);select.value='correction';input(m,'text').value='Исправить сведения';await find(m,n=>n.tagName==='form').fire('submit');
 assert.equal(calls.find(x=>x.path.endsWith('/request')).body.kind,'correction');assert.equal(calls.find(x=>x.path.endsWith('/request')).body.version,4);
 // E2.1: direct, exact request from the current card, no action until form submission.
 const qm=new Node('main'), qcalls=[];let active=true;
 const qr={...source,id:42,version:9,requests:[{id:7,kind:'correction',state:'pending',can_review:true,text:'Разрешённая заявка'},{id:8,kind:'correction',state:'pending',can_review:false},{id:9,kind:'correction',state:'confirmed',can_review:true}],capabilities:{}};
 await window.OrganizationUI.render(qm,{role:'apu',part4:true,part5:true,initialId:42,isActive:()=>active,api:async(path,method,body)=>{qcalls.push({path,method,body});return qr;}});
 const quick=button(qm,'Подтвердить заявку №7');assert.ok(quick);assert.equal(button(qm,'Подтвердить заявку №8'),undefined);assert.equal(button(qm,'Подтвердить заявку №9'),undefined);
 await quick.fire();assert.match(qm.textContent,/Разрешённая заявка/);assert.equal(qcalls.filter(x=>x.method==='POST').length,0);
 await button(qm,'Отмена').fire();assert.ok(button(qm,'Подтвердить заявку №7'));assert.equal(qcalls.filter(x=>x.method==='POST').length,0);await quick.fire();assert.equal(input(qm,'reason'),undefined);
 await button(qm,'Подтвердить заявку №7').fire();input(qm,'reason').value='Учебное решение';await find(qm,n=>n.tagName==='form').fire('submit');
 assert.deepEqual(qcalls.find(x=>x.method==='POST'),{path:'/api/organizations/42/requests/7/review',method:'POST',body:{version:9,action:'confirm',reason:'Учебное решение'}});
 const stale=button(qm,'Подтвердить заявку №7');active=false;await stale.fire();assert.equal(qcalls.filter(x=>x.method==='POST').length,1);
 for(const role of ['president','member']){const read=new Node('main');await window.OrganizationUI.render(read,{role,part4:true,part5:true,initialId:42,api:async()=>qr});assert.equal(button(read,'Подтвердить заявку №7'),undefined);}
 console.log('Organization UI contract smoke: passed (DOM test double, not browser)');
})().catch(error=>{console.error(error);process.exitCode=1;});
