/* Real component DOM contract (test double, not browser). */
'use strict';
const assert=require('node:assert/strict');
class Node{constructor(tag){this.tagName=tag;this.children=[];this.handlers={};this.attributes={};this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}set textContent(v){this._text=String(v);this.children=[]}append(...xs){this.children.push(...xs)}replaceChildren(...xs){this.children=xs;this._text=''}setAttribute(k,v){this.attributes[k]=String(v)}addEventListener(k,v){this.handlers[k]=v}fire(){return this.handlers.click?.()}}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean);const all=(r,p)=>[...(p(r)?[r]:[]),...r.children.flatMap(x=>all(x,p))];
global.window={};global.document={createElement:t=>new Node(t)};
require('./structure6.js');
const r=new Node('main'),moves=[];window.Structure6.render(r,{role:'kau',allowedSections:new Set(['contracts','objects','documents6']),navigate:(...x)=>moves.push(x)});
for(const text of ['Общее собрание членов Ассоциации','Президент','Совет','Генеральный директор','КК','ДК','АПУ','КАУ','УИТ','Бухгалтерия','Юридический отдел','АХО','Секретариаты','Единая СЭД','Приложение 5.1','самостоятельное','функциональные связи','не передают'])assert.match(r.textContent,new RegExp(text,'i'));
assert.equal(all(r,n=>n.attributes['data-node']==='kau'&&n.attributes['data-current']==='true').length,1);const btn=find(r,n=>n.tagName==='button'&&n.attributes['data-node']==='kau');assert.ok(btn);btn.fire();assert.deepEqual(moves.at(-1),['contracts',undefined,undefined,'all']);assert.ok(!find(r,n=>n.tagName==='button'&&n.attributes['data-node']==='apu'));assert.ok(!find(r,n=>n.tagName==='button'&&n.attributes['data-node']==='kk'));assert.ok(!find(r,n=>n.tagName==='button'&&n.attributes['data-node']==='uit'));
const m=new Node('main');window.Structure6.render(m,{role:'member',allowedSections:new Set(['organizations','documents6']),navigate:(...x)=>moves.push(x)});assert.ok(find(m,n=>n.attributes['data-node']==='assembly'&&n.attributes['data-current']==='true'));assert.ok(!find(m,n=>n.tagName==='button'&&n.attributes['data-node']==='apu'));assert.ok(!find(m,n=>n.tagName==='button'&&n.attributes['data-node']==='president'));assert.doesNotMatch(m.textContent,/training-|pilot-/);
console.log('Structure 6 DOM contract PASS');
