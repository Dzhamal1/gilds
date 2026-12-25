/* D.01/D.02 behavior, using real suite.js in an isolated minimal DOM. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Node{
 constructor(tag='div',id=''){this.tagName=tag;this.id=id;this.children=[];this.handlers={};this.attributes={};this.dataset={};this.value='';this.type='';this.hidden=false;this.open=false;this.disabled=false;this.isConnected=true;this._text='';this.classList={add:(x)=>this.classes.add(x),remove:x=>this.classes.delete(x),contains:x=>this.classes.has(x),toggle:(x,v)=>{v=v??!this.classes.has(x);v?this.classes.add(x):this.classes.delete(x);return v;}};this.classes=new Set();}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}
 get firstElementChild(){return this.children[0]}get lastElementChild(){return this.children.at(-1)}get nextElementSibling(){return this.parentElement?.children[this.parentElement.children.indexOf(this)+1]||null}
 append(...n){for(const x of n)x.parentElement=this;this.children.push(...n)}replaceChildren(...n){this._text='';this.children=[];this.append(...n)}insertBefore(n,a){const index=this.children.indexOf(a);if(index<0)this.append(n);else{n.parentElement=this;this.children.splice(index,0,n)}}
 remove(){const list=this.parentElement?.children||[];const i=list.indexOf(this);if(i>=0)list.splice(i,1)}
 querySelector(q){return this.children.find(n=>q==='button'?n.tagName==='button':q.startsWith('.')?n.className===q.slice(1):false)||null}
 setAttribute(k,v){this.attributes[k]=String(v)}removeAttribute(k){delete this.attributes[k]}getAttribute(k){return this.attributes[k]}
 addEventListener(k,f){this.handlers[k]=f;}focus(){this.focused=true;}showModal(){this.open=true}close(){this.open=false}add(n){this.append(n)}
 click(){return this.onclick?.({preventDefault(){}})}
}
const nodes=new Map(),storage=new Map();const node=id=>{if(!nodes.has(id))nodes.set(id,new Node('div',id));return nodes.get(id)};
node('password').type='password';node('loginForm').append(node('loginSubmit'));node('loginSubmit').tagName='button';node('loginSubmit').textContent='Войти';node('workspaceSidebar').append(node('nav'));node('workspace').hidden=true;
const body=new Node('body');body.dataset.mode='part05';body.classList.add('part05');
const doc={body,getElementById:node,createElement:t=>new Node(t),querySelector:q=>q==='.sidebar'?node('workspaceSidebar'):null,addEventListener(){}};
let resolveLogin,calls=[];const fakeFetch=(path,options)=>{calls.push([path,options]);return new Promise(r=>resolveLogin=r)};
const context=vm.createContext({document:doc,window:{addEventListener(){},matchMedia:()=>({matches:false})},localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)},fetch:fakeFetch,Workspace5:{usesLightChrome:(e,m)=>e||m==='part05',icon:()=>new Node('svg'),savedViewKey:async()=>null},Structure6:{render:r=>r.append(new Node('svg'))},setTimeout:()=>0,clearTimeout(){},console,Option:function(t,v){return {textContent:t,value:v}}});
for(const match of fs.readFileSync(assetPath('suite.html'),'utf8').matchAll(/<script\b[^>]*\bsrc="\/(suite(?:-[a-z]+)?\.js)"/g))vm.runInContext(fs.readFileSync(assetPath(match[1]),'utf8'),context);
(async()=>{
 const html=fs.readFileSync(assetPath('suite.html'),'utf8');assert.match(html,/href="\/design\.css"/,'shared design must be loaded');
 assert.match(html,/id="loginBlueprint"/,'original architectural illustration');assert.match(html,/id="profileMenu"/,'role/profile controls grouped');
 assert.equal(node('sidebarToggle').getAttribute('aria-expanded'),'true');node('sidebarToggle').click();assert.equal(node('sidebarToggle').getAttribute('aria-expanded'),'false');assert.ok(node('workspace').classList.contains('sidebar-collapsed'));assert.deepEqual([...storage.values()],['collapsed']);node('sidebarToggle').click();assert.equal(node('sidebarToggle').getAttribute('aria-expanded'),'true');assert.deepEqual([...storage.values()],['expanded']);
 node('loginPasswordToggle').click();assert.equal(node('password').type,'text');assert.equal(node('loginPasswordToggle').getAttribute('aria-pressed'),'true');vm.runInContext('endSession()',context);assert.equal(node('password').type,'password');assert.equal(node('loginPasswordToggle').getAttribute('aria-pressed'),'false');
 const form=node('loginForm'),event={preventDefault(){},target:form};node('password').value='secret';node('login').value='example';let pending=form.onsubmit(event);await form.onsubmit(event);assert.equal(calls.length,1);assert.equal(node('loginSubmit').disabled,true);assert.match(node('loginSubmit').textContent,/Вход/);resolveLogin({ok:false,status:403,json:async()=>({error:'Неверные данные'})});await pending;assert.equal(node('loginSubmit').disabled,false);assert.equal(node('loginSubmit').textContent,'Войти');assert.equal(node('loginError').textContent,'Неверные данные');
 vm.runInContext("dash={part05:true,role_id:'member',role:'Член',login:'member-a'};part5Sections=new Set(['organizations','my-access']);buildNav()",context);const nav=node('nav');const ids=nav.children.filter(n=>n.dataset.section).map(n=>n.dataset.section);assert.deepEqual(ids,['dashboard','organizations','search','my-access']);assert.ok(nav.children.some(n=>n.textContent==='Рабочие разделы'));assert.ok(nav.children.some(n=>n.textContent==='Управление'));assert.equal(nav.children.find(n=>n.dataset.section==='organizations').getAttribute('aria-label'),'Организации');
 // E1.4: accepted route visits, navigation-only storage and an accessible sidebar search.
 const all=n=>[n,...n.children.flatMap(all)], find=(n,p)=>all(n).find(p);
 const inputMenu=()=>find(nav,n=>n.getAttribute('aria-label')==='Поиск по разделам меню');
 const pinCurrent=()=>find(nav,n=>n.dataset.navPin==='true');
 const quick=(kind)=>all(nav).filter(n=>n.dataset.quickKind===kind).map(n=>n.dataset.quickSection);
 const visible=(id)=>!nav.children.find(n=>n.dataset.section===id).hidden;
 vm.runInContext("token='fixture';dash={part05:true,part06:true,part13:true,role_id:'president',login:'fixture'};part5Sections=new Set(['organizations','contracts','objects','my-access','access','documents6','tasks6','assistants13-passports']);renderPart5Page=async()=>{};buildNav()",context);
 assert.ok(inputMenu(),'search control exists in modern sidebar');
 inputMenu().value='  ДОГОВОР  ';inputMenu().oninput();
 assert.equal(visible('contracts'),true);assert.equal(visible('organizations'),false);assert.equal(visible('assistants13-passports'),false);
 node('sidebarToggle').click();assert.equal(inputMenu().value,'','collapse restores the complete icon menu');assert.equal(visible('organizations'),true);node('sidebarToggle').click();
 inputMenu().value='чужой раздел';inputMenu().oninput();assert.equal(visible('organizations'),false);
 assert.ok(all(nav).some(n=>n.textContent==='Разделы не найдены'&&!n.hidden));
 inputMenu().value='';inputMenu().oninput();
 const originalStorage=JSON.stringify([...storage]);
 for(const id of ['organizations','contracts','objects','my-access','access','documents6']){
   await vm.runInContext(`show('${id}')`,context);pinCurrent().onclick();
 }
 assert.deepEqual(quick('pinned'),['organizations','contracts','objects','my-access','access'],'pin cap=5');
 assert.equal(pinCurrent().getAttribute('aria-pressed'),'false');
 assert.equal(JSON.stringify([...storage]),originalStorage,'no quick data in localStorage');
 // The first five are pinned; only documents6 appears in recent because pinned routes are excluded from display.
 assert.deepEqual(quick('recent'),['documents6']);
 assert.deepEqual(JSON.parse(vm.runInContext('JSON.stringify(part5NavigationState())',context)),{pinned:['organizations','contracts','objects','my-access','access'],recent:['documents6','access','my-access','objects','contracts']},'only five route identifiers in each list');
 await vm.runInContext("show('organizations')",context);assert.equal(pinCurrent().getAttribute('aria-pressed'),'true');pinCurrent().onclick();
 assert.deepEqual(quick('pinned'),['contracts','objects','my-access','access']);
 assert.ok(quick('recent').includes('organizations'));
 await vm.runInContext("show('documents6')",context);pinCurrent().onclick();
 vm.runInContext("dirtyCheck=()=>false",context);
 await vm.runInContext("show('tasks6')",context);
 assert.ok(!quick('recent').includes('tasks6'),'cancelled navigation is not recent');
 vm.runInContext("dirtyCheck=null;renderPart5Page=async()=>{throw Error('fixture failure')}",context);
 await vm.runInContext("show('tasks6').catch(()=>{})",context);
 assert.ok(!quick('recent').includes('tasks6'),'failed navigation is not recent');
 vm.runInContext("renderPart5Page=async()=>{};applyDashboardPermissions({registries:[{section:'organizations'},{section:'my-access'}]})",context);
 assert.deepEqual(quick('pinned'),['my-access']);assert.deepEqual(quick('recent'),['organizations']);
 assert.deepEqual(JSON.parse(vm.runInContext('JSON.stringify(part5NavigationState())',context)),{pinned:['my-access'],recent:['organizations','my-access']},'revoked identifiers removed from memory');
 inputMenu().value='договор';inputMenu().oninput();
 assert.ok(!all(nav).some(n=>n.dataset.quickSection==='contracts'),'revoked route not leaked through quick results');
 const stalePin=pinCurrent(), staleRoute=nav.children.find(n=>n.dataset.section==='organizations');
 vm.runInContext("endSession();token='new-fixture';dash={part05:true,role_id:'member',login:'fixture-member'};part5Sections=new Set(['organizations','my-access']);buildNav()",context);
 stalePin.onclick();assert.deepEqual(quick('pinned'),[]);assert.deepEqual(quick('recent'),[]);
 await staleRoute.onclick();assert.equal(vm.runInContext('section',context),'dashboard','old menu click cannot navigate a new session even when the route is allowed');
 assert.equal(inputMenu().value,'');assert.equal(visible('organizations'),true);
 // Old versions keep their original, simple sidebar.
 vm.runInContext("dash={part05:false,part02:true,part03:true,role_id:'apu'};buildNav()",context);
 assert.equal(inputMenu(),undefined);assert.equal(pinCurrent(),undefined);
 vm.runInContext("dash={part05:true,role_id:'member',role:'Член',login:'member-a'};part5Sections=new Set(['organizations','my-access']);buildNav()",context);
 node('menuToggle').click();assert.equal(node('menuToggle').getAttribute('aria-expanded'),'true');node('workspaceSidebar').handlers.keydown({key:'Escape',preventDefault(){}});assert.equal(node('menuToggle').getAttribute('aria-expanded'),'false');assert.equal(node('menuToggle').focused,true);
 node('profileMenu').open=true;vm.runInContext('closeSidebar()',context);assert.equal(node('profileMenu').open,false);
 const page=new Node('div');const chart=new Node('section');chart.className='w5-analytics';const catalogue=new Node('section');catalogue.className='w5-catalogue';page.append(chart,catalogue);context.dashboardPage=page;vm.runInContext("dash.part06=true;mountDashboardExtras(dashboardPage,{part06:true,action_items:[],action_count:0},()=>{});mountDashboardExtras(dashboardPage,{part06:true,action_items:[],action_count:0},()=>{})",context);assert.deepEqual(page.children.map(n=>n.className),['w5-analytics','design-dashboard-inbox','w5-catalogue','design-dashboard-structure']);const denied=new Node('div');context.dashboardPage=denied;vm.runInContext("mountDashboardExtras(dashboardPage,{part06:true,action_items:[]},()=>{})",context);assert.equal(denied.children.length,0);
 const summary={data_kind:'official_public_reference',metrics:[{metric:'members_reported',value:614}],documents_total:84,organizations_total:40,can_sources:true};let supplied;context.Reference13UI=context.window.Reference13UI={dashboard:async(_root,args)=>{supplied=args.summary;}};context.summary=summary;context.dashboardPage=page;
 vm.runInContext("dash.part13=true;part5Sections=new Set(['reference13-documents','reference13-organizations','reference13-sources']);mountDashboardExtras(dashboardPage,{part06:true,reference13:summary},()=>{}, {api:()=>{throw Error('Повторная загрузка')},isActive:()=>true,token:'synthetic'})",context);
 assert.equal(supplied,summary,'Рабочая панель должна передать Reference13 разрешённый snapshot');assert.ok(page.querySelector('.design-dashboard-reference13'));
 console.log('Redesign shell UI DOM smoke passed (not actual browser)');
})().catch(e=>{console.error(e);process.exitCode=1;});
