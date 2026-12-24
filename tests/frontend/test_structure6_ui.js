/* Real component DOM contract (test double, not browser). */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node{constructor(tag){this.tagName=tag;this.children=[];this.handlers={};this.attributes={};this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}set textContent(v){this._text=String(v);this.children=[]}append(...xs){this.children.push(...xs)}replaceChildren(...xs){this.children=xs;this._text=''}setAttribute(k,v){this.attributes[k]=String(v)}getAttribute(k){return this.attributes[k]}addEventListener(k,v){this.handlers[k]=v}fire(k='click',props={}){return this.handlers[k]?.({preventDefault(){},stopPropagation(){},...props})}getBoundingClientRect(){return {width:1000,height:650,left:0,top:0}}}
const find=(r,p)=>p(r)?r:r.children.map(x=>find(x,p)).find(Boolean);const all=(r,p)=>[...(p(r)?[r]:[]),...r.children.flatMap(x=>all(x,p))];
global.window={};global.document={createElement:t=>new Node(t),createElementNS:(_,t)=>new Node(t)};
require(assetPath('structure6.js'));
const r=new Node('main'),moves=[];window.Structure6.render(r,{role:'kau',allowedSections:new Set(['contracts','objects','documents6']),navigate:(...x)=>moves.push(x)});
for(const text of ['Общее собрание членов Ассоциации','Президент','Совет','Генеральный директор','КК','ДК','АПУ','КАУ','УИТ','Бухгалтерия','Юридический отдел','АХО','Секретариаты','Единая СЭД','Приложение 5.1','самостоятельное','функциональные связи','не передают'])assert.match(r.textContent,new RegExp(text,'i'));
const svg=find(r,n=>n.tagName==='svg'&&n.attributes['data-structure-diagram']==='true');assert.ok(svg,'SVG diagram exists');
const nodes=all(svg,n=>n.attributes['data-node']);assert.equal(nodes.length,19);assert.equal(new Set(nodes.map(n=>n.attributes['data-node'])).size,19);assert.ok(nodes.every(n=>n.attributes.tabindex==='0'));
const byId=id=>find(svg,n=>n.attributes['data-node']===id);assert.equal(byId('kau').attributes['data-current'],'true');assert.equal(byId('kau').attributes['data-selected'],'true');
const edge=all(svg,n=>n.attributes['data-edge']);assert.ok(edge.length>=18);assert.ok(edge.every(n=>n.tagName==='path'&&/^M /.test(n.attributes.d)&&n.attributes['marker-end']));assert.ok(edge.filter(n=>n.attributes.d.includes(' Q ')).length>=15);assert.ok(edge.some(n=>n.attributes['data-kind']==='operational'));assert.ok(edge.some(n=>n.attributes['data-kind']==='functional'));assert.ok(!edge.some(n=>n.attributes['data-kind']==='operational'&&/kk|dk/.test(n.attributes['data-edge'])));
const action=()=>find(r,n=>n.attributes['data-structure-action']==='open');assert.ok(action());action().fire();assert.deepEqual(moves.at(-1),['contracts',undefined,undefined,'all']);
byId('kk').fire('keydown',{key:'Enter'});assert.equal(byId('kk').attributes['data-selected'],'true');assert.equal(byId('kau').attributes['data-selected'],'false');assert.ok(edge.some(n=>n.attributes['data-edge'].includes('kk')&&n.attributes['data-highlight']==='true'));assert.ok(!action());assert.equal(moves.length,1);
byId('sed').fire();assert.ok(action());action().fire();assert.equal(moves.at(-1)[0],'documents6');
const tool=id=>find(r,n=>n.attributes['data-structure-tool']===id);const initial=svg.attributes.viewBox;tool('zoom-in').fire();assert.notEqual(svg.attributes.viewBox,initial);const zoomed=svg.attributes.viewBox;tool('pan-right').fire();assert.notEqual(svg.attributes.viewBox,zoomed);tool('fit').fire();assert.equal(svg.attributes.viewBox,initial);tool('reset').fire();assert.equal(byId('kau').attributes['data-selected'],'true');
const list=find(r,n=>n.attributes['data-structure-relations']==='true');assert.ok(list);assert.equal(all(list,n=>n.tagName==='li').length,edge.length);
const m=new Node('main');window.Structure6.render(m,{role:'member',allowedSections:new Set(['organizations','documents6']),navigate:(...x)=>moves.push(x)});assert.ok(find(m,n=>n.attributes['data-node']==='assembly'&&n.attributes['data-current']==='true'));const apu=find(m,n=>n.attributes['data-node']==='apu');apu.fire();assert.ok(!find(m,n=>n.attributes['data-structure-action']==='open'));assert.doesNotMatch(m.textContent,/training-|pilot-/);
console.log('Structure 6 SVG, keyboard, navigation, viewport and relations contract PASS');
assert.ok(edge.some(n=>n.attributes['data-edge']==='council-gd'&&n.attributes['data-kind']==='appointment'));
assert.ok(!edge.some(n=>n.attributes['data-edge']==='assembly-gd'));
assert.ok(edge.some(n=>n.attributes['data-edge']==='president-gd'&&n.attributes['data-kind']==='nomination'));
assert.ok(edge.some(n=>n.attributes['data-edge']==='gd-council'&&n.attributes['data-kind']==='accountability'));
assert.ok(r.textContent.includes('Назначение')&&r.textContent.includes('Подотчётность')&&r.textContent.includes('Технический комитет'));
