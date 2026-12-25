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
(async()=>{
 const root=new Node('main'),moves=[];
 const data={organization:{id:5,title:'Организация'},contracts:[],objects:[],related:[
  {title:'Проверки КК',items:[{section:'control9-inspections',id:10,title:'<img src=x>',state:'planned',deadline:'2026-12-25'}]},
  {title:'Взносы',items:[{section:'finance11-member',id:18,target_id:5,title:'Начисление №18'}]},
  {title:'Недоступный маршрут',items:[{section:'not-a-route',id:20,title:'Fake route'}]}],facts:{},notes:[]};
 await window.Workspace5.renderOrganization(root,{id:5,api:async()=>data,navigate:(...x)=>moves.push(x)});
 assert.match(root.textContent,/Проверки КК/);
 assert.equal(findAll(root,n=>n.tagName==='img').length,0);
 assert.doesNotMatch(root.textContent,/Fake route/);
 await find(root,n=>n.tagName==='button'&&n.textContent.includes('<img src=x>')).fire();
 assert.deepEqual(moves.at(-1),['control9-inspections',10,undefined,undefined]);
 await find(root,n=>n.tagName==='button'&&n.textContent.includes('Начисление №18')).fire();
 assert.deepEqual(moves.at(-1),['finance11-member',5,undefined,undefined]);
 root.isConnected=false;
 await find(root,n=>n.tagName==='button'&&n.textContent.includes('Начисление №18')).fire();
 assert.equal(moves.length,2);
 console.log('E1.2 Organization 360 UI: scoped links and member projection OK');
})().catch(e=>{console.error(e);process.exitCode=1;});
