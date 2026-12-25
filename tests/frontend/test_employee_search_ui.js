/* Event-level workspace component tests, no browser or network. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert=require('node:assert/strict');
class Node{constructor(tagName){this.tagName=tagName;this.children=[];this.handlers={};this.attributes={};this.value='';this._text='';this.isConnected=true;}get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}set textContent(v){this._text=String(v);this.children=[];}append(...nodes){this.children.push(...nodes);}replaceChildren(...nodes){this.children=[...nodes];this._text='';}setAttribute(k,v){this.attributes[k]=String(v);}addEventListener(k,f){this.handlers[k]=f;}focus(){}async fire(type='click',other={}){return this.handlers[type]?.({preventDefault(){},...other});}}
const find=(root,pred)=>pred(root)?root:root.children.map(n=>find(n,pred)).find(Boolean);
const findAll=(root,pred)=>[...(pred(root)?[root]:[]),...root.children.flatMap(n=>findAll(n,pred))];
const button=(root,text)=>find(root,n=>n.tagName==='button'&&n.textContent===text);
const input=(root,name)=>find(root,n=>n.name===name);
global.window={};global.document={createElement:tag=>new Node(tag),createElementNS:(_,tag)=>new Node(tag)};
const fs=require('node:fs');assert.ok(fs.existsSync(assetPath('workspace5.js')),'Workspace UI component is missing');require(assetPath('suite-sections.js'));require(assetPath('workspace5_plots.js'));require(assetPath('workspace5.js'));
require(assetPath('reference13_ui.js'));
(async()=>{
 const root=new Node('main'),moves=[];
 await window.Workspace5.renderSearch(root,{query:'проверка',part6:true,api:async()=>({total:200,total_exact:false,partial:true,sections:['membership7','reference13-documents','future-private'],items:[
 {section:'membership7',id:7,title:'Дело №7',subtitle:''},
 {section:'reference13-documents',id:null,section_only:true,filter:'ref:PUB14-001',title:'Проверка',subtitle:'Открыть раздел'},
 {section:'future-private',id:9,title:'Секрет',subtitle:''}
 ]}),navigate:(...x)=>moves.push(x)});
 assert.match(root.textContent,/не менее 200/);assert.match(root.textContent,/выборка ограничена, показано 2/);assert.match(root.textContent,/Проверены:/);assert.doesNotMatch(root.textContent,/Секрет|future-private/);
 await find(root,n=>n.tagName==='button'&&n.textContent.includes('Дело №7')).fire();assert.deepEqual(moves.at(-1),['membership7',7,undefined,undefined]);
 await find(root,n=>n.tagName==='button'&&n.textContent.includes('Проверка')).fire();assert.deepEqual(moves.at(-1),['reference13-documents',undefined,undefined,'ref:PUB14-001']);
 const refRoot=new Node('main'),paths=[],refCrumbs=[];
 await window.Reference13UI.render(refRoot,{section:'reference13-documents',initialFilter:'ref:PUB14-001',onNavigate:(...x)=>refCrumbs.push(x),api:async p=>{paths.push(p);return {id:'PUB14-001',title:'Выбранный документ'};}});
 assert.deepEqual(paths,['/api/reference13/documents/PUB14-001']);assert.match(refRoot.textContent,/Выбранный документ/);assert.deepEqual(refCrumbs.at(-1),[undefined,'Выбранный документ']);
 await button(refRoot,'Назад к списку').fire();assert.deepEqual(refCrumbs.at(-1),[undefined,'']);
 let tries=0;
 const partialRoot=new Node('main');
 await window.Workspace5.renderSearch(partialRoot,{query:'дело',part6:true,api:async()=>++tries===1?{items:[],total:0,total_exact:false,partial:true,sections:[],failed_sections:['membership7','future-private']}:{items:[],total:0,total_exact:true,partial:false,sections:['membership7']}});
 assert.doesNotMatch(partialRoot.textContent,/Нет доступных совпадений|future-private/);
 assert.match(partialRoot.textContent,/Не удалось проверить/);
 assert.match(partialRoot.textContent,/Дела членства/);
 await button(partialRoot,'Повторить поиск').fire();
 assert.match(partialRoot.textContent,/Нет доступных совпадений/);
 console.log('Employee search scoped links and partial-result UI passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
