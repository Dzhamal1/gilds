const {assetPath} = require('./asset_path.js');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const src=fs.readFileSync(assetPath('notifications_r.js'),'utf8');
assert.ok(src.includes('window.NotificationsR'));
assert.ok(src.includes('local_only')||src.includes('Учебное уведомление'));
assert.ok(!/innerHTML|eval\(/.test(src));
for(const kind of ['contract_new','contract_change','contract_close','contract_terminate','claim_1','claim_7','nrs_hire','nrs_exit','nrs_transfer','nrs_change'])assert.ok(src.includes(kind));
console.log('Notification UI static contracts (not actual browser)');

class Node{constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}append(...xs){for(const x of xs){x.parentNode=this;this.children.push(x);}}replaceChildren(...xs){this.children=[];this._text='';this.append(...xs);}setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,f){(this.handlers[k]??=[]).push(f);}focus(){}async fire(type='click',other={}){for(const f of this.handlers[type]||[])await f({target:this,preventDefault(){},...other});}}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean);
const button=(r,t)=>find(r,x=>x.tagName==='button'&&x.textContent===t);
global.window={confirm:()=>true};global.document={createElement:t=>new Node(t)};
require(assetPath('org.js'));require(assetPath('notifications_r.js'));
(async()=>{
 const row={id:1,organization:7,contract_id:8,kind:'contract_new',event_date:'2026-12-18',due:'2026-12-23',state:'submitted',version:1,author:'member',missing:[],history:[],evidence:[],details:{},obligations_check:{declared:'1000.00',computed:null,reason:'Сверка'}};
 const calls=[];const m=new Node('main');
 await window.NotificationsR.render(m,{role:'member',login:'member',api:async(path,method,d)=>{calls.push({path,method,d});return path.endsWith('/1')?row:{items:[row],can_submit:true};}});
 assert.ok(button(m,'Новое уведомление'));await button(m,'Открыть №1').fire();
 assert.ok(m.textContent.includes('без отправки'));assert.ok(!button(m,'Зарегистрировать'));assert.ok(button(m,'Дополнить доказательства'));
 assert.ok(m.textContent.includes('Заявлено, RUB'));assert.ok(m.textContent.includes('Нет сведений'));
 const u=new Node('main');const uq=[];await window.NotificationsR.render(u,{role:'uit',api:async p=>{uq.push(p);return {quarter:'2026-Q4',items:[],technical_only:true};}});
 assert.deepEqual(uq,['/api/notifications-r/quarterly']);assert.ok(!button(u,'Новое уведомление'));
 console.log('Notification UI DOM scope contracts passed (not actual browser)');
})().catch(e=>{console.error(e);process.exitCode=1;});
