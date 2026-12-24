/* TDD: dashboard filters, accessible chart fallback, response ordering and role isolation. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node{constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}append(...nodes){for(const x of nodes){x.parentNode=this;this.children.push(x);}}replaceChildren(...nodes){this.children=[];this._text='';this.append(...nodes);}setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,f){(this.handlers[k]??=[]).push(f);}focus(){}async fire(k='click'){for(const fn of this.handlers[k]||[])await fn({preventDefault(){},target:this});}}
const all=(n,p)=>[...(p(n)?[n]:[]),...n.children.flatMap(x=>all(x,p))];const find=(n,p)=>all(n,p)[0];const period=(n,p)=>find(n,x=>x.tagName==='button'&&x.attributes['data-period']===p);const direction=n=>find(n,x=>x.tagName==='select'&&x.name==='direction');
global.window={};global.document={createElement:t=>new Node(t),createElementNS:(_,t)=>new Node(t)};require(assetPath('suite-sections.js'));require(assetPath('workspace5_plots.js'));require(assetPath('workspace5.js'));
const dash={part06:true,as_of:'2026-12-24',role:'kau',registries:[{section:'organizations',title:'Организации',count:1},{section:'contracts',title:'Договоры',count:3}],metrics:[{label:'На проверке',value:1,section:'contracts',filter:'submitted'},{label:'Недоступная оценка',value:null,section:'contracts',note:'Нет данных'}],charts:[{title:'Договоры по состоянию',section:'contracts',buckets:[{label:'Черновики',value:2,filter:'draft'},{label:'На проверке',value:1,filter:'submitted'},{label:'Возвращённые',value:0,filter:'returned'}]}],notes:['Риски — следующая часть']};
const dirs=[{section:'all',title:'Все направления'},{section:'organizations',title:'Организации'},{section:'contracts',title:'Договоры'}];
const current={snapshot:dash,as_of:'2026-12-24',from:'2026-12-24',to:'2026-12-24',period:'current',direction:'all',directions:dirs,current:{metrics:dash.metrics,charts:dash.charts},history:[]};
const hist=(p,label,availability='available')=>({...current,period:p,from:'2026-12-01',history:[{key:'events',section:'contracts',label,unit:'events',availability,points:[{date:'2026-12-22',value:availability==='available'?2:null},{date:'2026-12-23',value:null},{date:'2026-12-24',value:availability==='available'?0:null}],note:availability==='available'?'Количество событий, не состояние реестра':'Истории наблюдений нет'}]});
(async()=>{
 let calls=[],moves=[],onData=0,onRender=0;let root=new Node('main');let outstanding={};
 const api=async(path)=>{calls.push(path);if(path.endsWith('/dashboard'))return dash;const q=new URLSearchParams(path.split('?')[1]);const p=q.get('period');if(p==='current')return current;if(p==='90')return hist(p,'Нет истории серии','no_history');return new Promise(resolve=>outstanding[p]=resolve);};
 await window.Workspace5.renderDashboard(root,{api,role:'kau',navigate:(...args)=>moves.push(args),onData:()=>onData++,onRender:()=>onRender++});
 assert.equal(onRender,1);
 assert.equal(onData,2);assert.equal(calls[0],'/api/workspace5/dashboard');assert.match(calls[1],/analytics\?period=current&direction=all/);assert.ok(period(root,'7'));assert.ok(direction(root));assert.match(root.textContent,/Договоры по состоянию/);assert.match(root.textContent,/Нет данных/);
 const row=find(root,x=>x.tagName==='button'&&x.className==='w5-chart-row'&&x.textContent.includes('Черновики'));assert.ok(row);await row.fire();assert.deepEqual(moves.at(-1),['contracts',undefined,undefined,'draft']);
 const seven=period(root,'7').fire();const thirty=period(root,'30').fire();outstanding['30'](hist('30','Актуальная история 30'));await thirty;outstanding['7'](hist('7','УСТАРЕВШИЙ ОТВЕТ 7'));await seven;
 assert.match(root.textContent,/Актуальная история 30/);assert.doesNotMatch(root.textContent,/УСТАРЕВШИЙ ОТВЕТ/);assert.equal(period(root,'30').attributes['aria-pressed'],'true');assert.match(root.textContent,/Нет данных/);assert.match(root.textContent,/Количество событий/);assert.equal(all(root,n=>n.tagName==='button'&&n.className==='w5-chart-row').length,0);
 assert.equal(onRender,2);await period(root,'90').fire();assert.match(root.textContent,/Истории наблюдений нет|Нет истории/);assert.doesNotMatch(root.textContent,/Актуальная история 30/);
 await period(root,'current').fire();direction(root).value='contracts';await direction(root).fire('change');assert.match(calls.at(-1),/period=current&direction=contracts/);
 // When a single scope is revoked but the same active role remains, refresh every visible catalogue/queue.
 const scoped=new Node('main'),oldSnapshot={...dash,registries:[{section:'organizations',title:'СЕКРЕТ А',count:99},{section:'contracts',title:'Договоры Б',count:3}],action_items:[{title:'ЧУЖАЯ ЗАДАЧА А'}],unread:11},newSnapshot={...dash,registries:[{section:'contracts',title:'Договоры Б',count:1}],action_items:[],unread:0};let snapshots=[],ep=0;
 await window.Workspace5.renderDashboard(scoped,{role:'kau',api:async(path)=>path.endsWith('/dashboard')?oldSnapshot:{...current,snapshot:ep++?newSnapshot:oldSnapshot,directions:ep>1?[dirs[0],dirs[2]]:dirs,current:{metrics:[],charts:[]}},onData:x=>snapshots.push(x)});
 assert.match(scoped.textContent,/СЕКРЕТ А/);await period(scoped,'7').fire();assert.doesNotMatch(scoped.textContent,/СЕКРЕТ А/);assert.deepEqual(snapshots.at(-1).action_items,[]);assert.equal(snapshots.at(-1).unread,0);
 const failRoot=new Node('main');let more=0;await window.Workspace5.renderDashboard(failRoot,{role:'kau',api:async(path)=>{if(path.endsWith('/dashboard'))return oldSnapshot;if(more++)throw Object.assign(Error('no response'),{status:500});return {...current,snapshot:oldSnapshot};}});await period(failRoot,'7').fire();await period(failRoot,'current').fire();assert.doesNotMatch(failRoot.textContent,/СЕКРЕТ А|Договоры по состоянию/);
 // Re-enter same mounted root under another role while prior request is pending.
 const old=period(root,'7').fire();const freshDash={...dash,role:'member',registries:[{section:'organizations',title:'Своя организация',count:1}],metrics:[],charts:[],notes:['Новая роль']};
 await window.Workspace5.renderDashboard(root,{api:async(path)=>path.endsWith('/dashboard')?freshDash:{...current,snapshot:freshDash,directions:[dirs[0],dirs[1]],current:{metrics:[],charts:[]}},role:'member',navigate:()=>{}});outstanding['7'](hist('7','СЕКРЕТ СТАРОЙ РОЛИ'));await old;assert.match(root.textContent,/Новая роль/);assert.doesNotMatch(root.textContent,/СЕКРЕТ СТАРОЙ РОЛИ|Актуальная история 30/);
 // Vendor init failure must restore the native accessible plot and drill targets.
 Node.prototype.getBoundingClientRect=()=>({width:640});let attempts=0;
 window.echarts={init(){attempts++;throw Error('synthetic runtime fault');}};
 const fallback=new Node('main');await window.Workspace5.renderDashboard(fallback,{api:async(path)=>path.endsWith('/dashboard')?dash:current,role:'kau',navigate:()=>{}});
 assert.equal(attempts,1);assert.ok(find(fallback,x=>x.tagName==='svg'&&x.attributes.class==='w5-plot-svg'));assert.ok(find(fallback,x=>x.tagName==='button'&&x.className==='w5-chart-row'));
 delete window.echarts;
 let deniedRendered=0,denied=new Node('main');await window.Workspace5.renderDashboard(denied,{api:async(path)=>{if(path.endsWith('/dashboard'))return dash;throw Object.assign(Error('forbidden'),{status:403});},role:'kau',navigate:()=>{},onRender:()=>deniedRendered++});
 assert.equal(deniedRendered,0);assert.match(denied.textContent,/Доступ к рабочему срезу прекращён/);assert.doesNotMatch(denied.textContent,/Договоры|На проверке/);
 // The vendored official reduced bundle has the SVG renderer and expected chart types, without any DOM/network.
 delete global.window;delete global.document;const ec=require(assetPath('vendor/echarts.common-6.1.0.min.js'));assert.equal(ec.version,'6.1.0');for(const type of ['bar','line','pie']){const c=ec.init(null,null,{renderer:'svg',ssr:true,width:640,height:300});try{const series={type,data:type==='pie'?[{name:'a',value:1},{name:'b',value:2}]:[1,2,null]};c.setOption(type==='pie'?{series:[series]}:{xAxis:{type:'category',data:['a','b','c']},yAxis:{type:'value'},series:[series]});assert.match(c.renderToSVGString(),/^<svg/);}finally{c.dispose();}}
 console.log('Workspace5 analytics DOM tests passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
