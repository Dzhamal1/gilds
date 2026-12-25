/* Direct issue-task entry: exact document, no writes before form submission. */
'use strict';
const assert = require('node:assert/strict');
const {assetPath} = require('./asset_path.js');
class Node {
  constructor(tagName) {
    Object.assign(this,{tagName, children:[], handlers:{}, attributes:{}, value:'', _text:'', isConnected:true});
  }
  get textContent(){return this._text + this.children.map(n=>n.textContent).join('');}
  set textContent(v){this._text=String(v); this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[...nodes];this._text='';}
  setAttribute(k,v){this.attributes[k]=String(v);}
  addEventListener(k,f){this.handlers[k]=f;}
  focus(){}
  async fire(type='click',other={}){return this.handlers[type]?.({preventDefault(){},...other});}
}
global.window={confirm:()=>true};
global.document={createElement:tag=>new Node(tag)};
require(assetPath('org.js'));
require(assetPath('workspace6.js'));
const find=(root,pred)=>pred(root)?root:root.children.map(n=>find(n,pred)).find(Boolean);
const button=(root,text)=>find(root,n=>n.tagName==='button'&&n.textContent===text);
const input=(root,name)=>find(root,n=>n.name===name);
const delay=()=>new Promise(resolve=>setImmediate(resolve));
const doc={id:17,title:'Документ для выдачи',state:'registered',kind:'internal',service:'apu',version:2,capabilities:{},links:[]};
const candidates=[{login:'exec',role:'kau'},{login:'ctl',role:'apu'}];
const task={id:31,doc_id:doc.id,state:'issued',capabilities:[]};
async function setup({allow=true,role='apu',deny=false}={}){
  const mount=new Node('main'),calls=[],moves=[];
  const api=async(path,method='GET',body)=>{
    calls.push({path,method,body});
    if(path==='/api/documents6/17')return doc;
    if(path.startsWith('/api/documents6?'))return {items:[doc],total:1};
    if(path==='/api/tasks6/candidates?doc=17'){
      if(deny){const e=Error('Недоступно');e.status=403;throw e;}
      return {items:candidates,can_create:allow};
    }
    if(path==='/api/tasks6'&&method==='POST')return task;
    throw Error('Unexpected '+path);
  };
  await window.Workspace6.render(mount,{section:'documents6',initialId:17,role,login:'issuer',api,navigate:(...x)=>moves.push(x)});
  await delay();
  return {mount,calls,moves};
}
(async()=>{
  const {mount,calls,moves}=await setup();
  const quick=button(mount,'Выдать поручение');
  assert.ok(quick,'Разрешённое действие доступно в шапке сразу, без вкладки');
  assert.equal(calls.filter(x=>x.method==='POST').length,0);
  await button(mount,'Маршрут').fire();
  await quick.fire();await delay();
  assert.equal(input(mount,'doc_id').value,'17');
  assert.equal(input(mount,'doc_id').disabled,true,'Связанный документ нельзя заменить');
  assert.equal(calls.filter(x=>x.method==='POST').length,0);
  input(mount,'description').value='Несохранённое поручение';
  window.confirm=()=>false;
  await button(mount,'Отмена').fire();
  assert.ok(input(mount,'description'),'Отмена не теряет ввод без подтверждения');
  window.confirm=()=>true;
  await button(mount,'Отмена').fire();await delay();
  assert.equal(input(mount,'description'),undefined);
  assert.match(mount.textContent,/Документ для выдачи/);
  assert.equal(button(mount,'Маршрут').attributes['aria-selected'],'true','Отмена возвращает на выбранную вкладку');
  assert.equal(calls.filter(x=>x.method==='POST').length,0);
  await button(mount,'Выдать поручение').fire();await delay();
  input(mount,'doc_id').value='999'; // Даже изменённый DOM не меняет связь контекстной формы.
  input(mount,'executor').value='exec|kau';
  input(mount,'controller').value='ctl|apu';
  input(mount,'deadline').value='2027-01-03';
  input(mount,'description').value='Контроль исполнения';
  input(mount,'reason').value='Учебное основание';
  await find(mount,n=>n.tagName==='form').fire('submit');
  assert.equal(calls.filter(x=>x.method==='POST').length,1);
  assert.equal(calls.find(x=>x.method==='POST').body.doc_id,17);
  assert.deepEqual(moves.at(-1),['tasks6',31,undefined,undefined]);

  for(const options of [{allow:false},{deny:true},{role:'member'}]){
    const x=await setup(options);
    assert.equal(button(x.mount,'Выдать поручение'),undefined,'Без положительного канонического capability кнопки нет');
    if(options.role==='member')assert.equal(x.calls.filter(c=>c.path.includes('candidates')).length,0);
  }

  const revoked=new Node('main');
  let permits=0, writes=0;
  await window.Workspace6.render(revoked,{section:'documents6',initialId:17,role:'apu',api:async(path,method)=>{
    if(path==='/api/documents6/17')return doc;
    if(path.includes('candidates'))return {can_create:++permits===1,items:candidates};
    if(method==='POST')writes++;
    throw Error(path);
  }});
  await delay();
  await button(revoked,'Выдать поручение').fire();await delay();
  assert.match(revoked.textContent,/по этому документу недоступна/);
  assert.equal(button(revoked,'Выдать поручение').disabled,true);
  await find(revoked,n=>n.tagName==='form').fire('submit');
  assert.equal(writes,0,'Повторная проверка API блокирует потерянное полномочие');

  let pending;
  const stale=new Node('main');
  await window.Workspace6.render(stale,{section:'documents6',initialId:17,role:'apu',api:async(path)=>{
    if(path==='/api/documents6/17')return doc;
    if(path.startsWith('/api/documents6?'))return {items:[doc],total:1};
    if(path.includes('candidates'))return new Promise(resolve=>{pending=resolve;});
    throw Error(path);
  }});
  await button(stale,'К списку').fire();await delay();
  if(pending)pending({can_create:true,items:candidates});
  await delay();
  assert.equal(button(stale,'Выдать поручение'),undefined,'Запоздалый capability не меняет новый экран');
  console.log('E2.3 direct issue-task permission, cancel, exact link and stale response PASS');
})().catch(error=>{console.error(error);process.exitCode=1;});
