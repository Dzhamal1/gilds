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
byId('sed').fire();assert.ok(action());assert.deepEqual(moves.at(-1),['documents6',undefined,undefined,'all']);assert.equal(moves.length,2,'A node opens immediately, without a second click');
const tool=id=>find(r,n=>n.attributes['data-structure-tool']===id);const initial=svg.attributes.viewBox;tool('zoom-in').fire();assert.notEqual(svg.attributes.viewBox,initial);const zoomed=svg.attributes.viewBox;tool('pan-right').fire();assert.notEqual(svg.attributes.viewBox,zoomed);tool('fit').fire();assert.equal(svg.attributes.viewBox,initial);tool('reset').fire();assert.equal(byId('kau').attributes['data-selected'],'true');
const list=find(r,n=>n.attributes['data-structure-relations']==='true');assert.ok(list);assert.equal(all(list,n=>n.tagName==='li').length,edge.length);
const m=new Node('main');window.Structure6.render(m,{role:'member',allowedSections:new Set(['organizations','documents6']),navigate:(...x)=>moves.push(x)});assert.ok(find(m,n=>n.attributes['data-node']==='assembly'&&n.attributes['data-current']==='true'));const apu=find(m,n=>n.attributes['data-node']==='apu');apu.fire();assert.equal(moves.at(-1)[0],'organizations','Member sees only their allowed organization projection');assert.doesNotMatch(m.textContent,/training-|pilot-/);
console.log('Structure 6 SVG, keyboard, navigation, viewport and relations contract PASS');
assert.ok(edge.some(n=>n.attributes['data-edge']==='council-gd'&&n.attributes['data-kind']==='appointment'));
assert.ok(!edge.some(n=>n.attributes['data-edge']==='assembly-gd'));
assert.ok(edge.some(n=>n.attributes['data-edge']==='president-gd'&&n.attributes['data-kind']==='nomination'));
assert.ok(edge.some(n=>n.attributes['data-edge']==='gd-council'&&n.attributes['data-kind']==='accountability'));
assert.ok(r.textContent.includes('Назначение')&&r.textContent.includes('Подотчётность')&&r.textContent.includes('Технический комитет'));

// The graph's implementation state is independent of each person's access.
// Part11 can be run without Part10: never infer a cumulative state from the largest part.
const mode = {part06:true,part07:true,part08:true,part09:true,part11:true,part10:true,part12:true,part13:true};
function scenario(role,sections,options={}){
  const root=new Node('main'), calls=[];
  window.Structure6.render(root,{role,mode,allowedSections:new Set(sections),navigate:(...x)=>calls.push(x),...options});
  return {root,calls,node:id=>find(root,n=>n.attributes['data-node']===id),action:()=>find(root,n=>n.attributes['data-structure-action']==='open')};
}
// Explicit independent list from the actual President dashboard: these are existing menu routes.
const p=scenario('president',['organizations','contracts','objects','access','my-access','documents6','tasks6','action6','membership7','portfolio8-contracts','control9-inspections','finance11-overview','discipline10-cases','legal10-cases','governance12-meetings','governance12-agendas','governance12-records','governance12-decisions','governance12-orders','governance12-execution','governance12-reports','governance12-services','governance12-services-overview','monitor13-overview','exchange13-sources']);
assert.equal(p.calls.length,0,'Rendering must not navigate');
for(const [id,target] of Object.entries({assembly:'governance12-meetings',president:'governance12-orders',council:'governance12-meetings',gd:'governance12-orders',pControl:'governance12-reports',kk:'control9-inspections',dk:'discipline10-cases',committees:'governance12-services',technical:'governance12-services',inspection:'governance12-services',deputies:'governance12-reports',apu:'organizations',kau:'portfolio8-contracts',uit:'access',accounts:'finance11-overview',legal:'legal10-cases',admin:'governance12-services',secretariat:'governance12-agendas',sed:'documents6'})){
  const node=p.node(id),before=p.calls.length;
  assert.notEqual(node.getAttribute('data-status'),'future',id+' must no longer appear unimplemented');
  node.fire('click');
  assert.equal(p.calls.length,before+1,id+' opens in one click');
  assert.deepEqual(p.calls.at(-1),[target,undefined,undefined,'all']);
}
assert.equal(p.node('inspection').getAttribute('data-status'),'partial','The limited procurement recommendation is not a full statutory inspection');
const blocked=scenario('finance_chief',['finance11-overview','action6','legal10-finance-packets']);
assert.equal(blocked.node('council').getAttribute('data-status'),'implemented');
blocked.node('council').fire();assert.equal(blocked.calls.length,0);
assert.ok(!blocked.action());assert.match(blocked.root.textContent,/Переход из текущей роли недоступен/);
blocked.node('accounts').fire('keydown',{key:'Enter'});assert.equal(blocked.calls.at(-1)[0],'finance11-overview');
blocked.node('legal').fire('keydown',{key:' '});assert.equal(blocked.calls.at(-1)[0],'legal10-finance-packets');
assert.equal(blocked.node('accounts').getAttribute('data-current'),'true');
const old=scenario('cc',['membership7'],{mode:{part06:true,part07:true}});
assert.equal(old.node('kk').getAttribute('data-status'),'partial');
assert.equal(old.node('dk').getAttribute('data-status'),'future');
old.node('kk').fire();assert.equal(old.calls.at(-1)[0],'membership7');
const only11=scenario('president',['discipline10-cases','finance11-overview'],{mode:{part06:true,part07:true,part08:true,part09:true,part11:true}});
only11.node('dk').fire();assert.equal(only11.calls.length,0);assert.equal(only11.node('dk').getAttribute('data-status'),'future');
assert.equal(only11.node('accounts').getAttribute('data-status'),'implemented');
// A generic shared governance menu for Council must not be offered as assembly authority.
const council=scenario('council',['governance12-meetings','governance12-decisions']);
council.node('assembly').fire();assert.equal(council.calls.length,0);assert.ok(!council.action());
council.node('council').fire('keydown',{key:' '});assert.equal(council.calls.at(-1)[0],'governance12-meetings');
const aho=scenario('aho_worker',['governance12-services','governance12-services-overview']);
aho.node('committees').fire();assert.equal(aho.calls.length,0);assert.ok(!aho.action());
aho.node('admin').fire();assert.equal(aho.calls.at(-1)[0],'governance12-services');
assert.equal(aho.node('admin').getAttribute('data-current'),'true');
// A stale callback after logout/role switch or a removed menu route must not navigate.
let live=true,routeAllowed=true;
const stale=scenario('president',['control9-inspections'],{isActive:()=>live,canNavigate:()=>routeAllowed});
stale.node('kk').fire();assert.equal(stale.calls.length,1);
const oldButton=stale.action();assert.ok(oldButton);
routeAllowed=false;oldButton.fire();stale.node('kk').fire();assert.equal(stale.calls.length,1);
routeAllowed=true;live=false;oldButton.fire();stale.node('kk').fire('keydown',{key:'Enter'});assert.equal(stale.calls.length,1);
console.log('Structure E3: status by mode, direct permitted routes, narrow role and stale-session guard PASS');
