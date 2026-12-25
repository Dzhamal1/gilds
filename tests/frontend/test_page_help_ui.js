'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {assetPath} = require('./asset_path.js');
const read = file => fs.readFileSync(assetPath(file), 'utf8');
class Node {
  constructor(id) { this.id = id; this.hidden = false; this.open = false; this.children = []; this.events = {}; this.focused = false; this.textContent = ''; this.isConnected = true; }
  addEventListener(name, fn) { this.events[name] = fn; }
  setAttribute(name, val) { this[name] = String(val); }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  focus() { this.focused = true; }
  showModal() { this.open = true; }
  close() { this.open = false; this.events.close?.(); }
}
const nodes = Object.fromEntries(['pageHelpButton','pageHelpDialog','pageHelpTitle','pageHelpBody','pageHelpClose'].map(id => [id, new Node(id)]));
const ctx = vm.createContext({window: {}, document: {getElementById: id => nodes[id], createElement: tag => new Node(tag)}});
vm.runInContext(read('suite-sections.js'),ctx);
vm.runInContext(read('page-help.js'),ctx);
const help = ctx.window.GuildPageHelp;
const routes = Object.keys(ctx.window.GuildSectionCatalog.titles);
assert.ok(routes.length > 50);
const unique = new Set();
for(const id of routes) {
  const entry = help.forSection(id);
  assert.ok(entry && entry.purpose.length > 30 && entry.steps.length >= 2, id + ' has substantive guide');
  assert.ok(entry.steps.every(s => typeof s === 'string' && s.length > 15));
  if(id !== 'assistants13-settings') { assert.ok(!unique.has(entry.purpose), id+' must not duplicate another help'); unique.add(entry.purpose); }
}
assert.equal(help.forSection('nonexistent'), null);
assert.equal(help.forSection('assistants13-settings').purpose,help.forSection('assistants13-passports').purpose);
let page = {id:'contracts',detail:false};
help.init({getContext:()=>page});
help.setEnabled(true);
const b=nodes.pageHelpButton, d=nodes.pageHelpDialog, body=nodes.pageHelpBody;
assert.equal(b.hidden,false);
b.events.click();assert.equal(d.open,true);assert.match(nodes.pageHelpTitle.textContent,/Договоры/);
assert.equal(nodes.pageHelpClose.focused,true);
nodes.pageHelpClose.events.click();assert.equal(d.open,false);assert.equal(b.focused,true);
page={id:'finance11-member',detail:true};b.events.click();assert.match(nodes.pageHelpTitle.textContent,/Мои взносы/);
assert.ok(body.children.some(x=>x.textContent.includes('карточк')), 'detail has card guidance');
d.close();assert.equal(d.open,false);
page={id:'nonexistent'};b.events.click();assert.equal(d.open,false);
page={id:'dashboard'};b.events.click();assert.equal(d.open,true);
help.setEnabled(false);assert.equal(b.hidden,true);assert.equal(d.open,false);assert.equal(body.children.length,0);
b.events.click();assert.equal(d.open,false);
const html=read('suite.html');
assert.match(html,/<button[^>]*id="pageHelpButton"[^>]*type="button"[^>]*aria-label="Справка по странице"/);
assert.match(html,/<dialog[^>]*id="pageHelpDialog"[^>]*aria-labelledby="pageHelpTitle"/);
assert.ok(html.indexOf('src="/page-help.js"') < html.indexOf('src="/suite.js"'));
assert.match(html,/href="\/page-help\.css"/);
assert.doesNotMatch(read('page-help.js'),/innerHTML|fetch\(|localStorage|sessionStorage/);
// Execute genuine shell navigation with the help dialog open, as when a pending
// module request finishes while the user is reading its help. A rejected route
// or a cancelled dirty-state prompt must not destroy the currently open help.
for (const id of ['nav','pageTitle','content']) nodes[id] = new Node(id);
vm.runInContext(read('suite-navigation.js'),ctx);
vm.runInContext(`
  var dash = {part05:true, part13:true, role_id:'president'};
  var part5Sections = new Set(['organizations','contracts']);
  var section = 'organizations', part5Current = {id:section, options:{}, label:''};
  var part5Trail = [], frame = null, part5ViewState = {}, part5AsOf = null, part5SavedKey, dirtyCheck;
  var allowDirty = false, callback, alive = true;
  const $ = id => document.getElementById(id);
  function notify() {}
  function guardDirty() { return allowDirty; }
  function closeSidebar() {}
  function drawBreadcrumbs() {}
  function el(tag) { return document.createElement(tag); }
  function pageContext() { return {alive:() => alive, api:()=>{}, notify:()=>{}, token:'fixture'}; }
  renderPart5Page = async (id,mount,args) => { callback = args.onNavigate; };
`,ctx);
(async () => {
  help.setEnabled(true);
  page = {id:'organizations',detail:false};
  b.events.click(); assert.equal(d.open,true);
  await vm.runInContext("showPart5('contracts')",ctx);
  assert.equal(d.open,true, 'dirty cancel preserves open help');
  vm.runInContext('allowDirty=true',ctx);
  await vm.runInContext("showPart5('assistants13-jobs')",ctx);
  assert.equal(d.open,true, 'forbidden route preserves open help');
  b.focused=false;
  await vm.runInContext("showPart5('contracts')",ctx);
  assert.equal(d.open,false, 'a successful route transition closes stale help');
  assert.equal(nodes.pageTitle.focused,true);
  assert.equal(b.focused,false,'route title owns focus after transition');
  assert.equal(body.children.length,0);
  page={id:'contracts',detail:false}; b.events.click();
  vm.runInContext("callback(null,'')",ctx);
  assert.equal(d.open,true,'unchanged record context preserves open help');
  vm.runInContext('alive=false; callback(77, "ignored old context")',ctx);
  assert.equal(d.open,true,'inactive callback cannot affect current help');
  vm.runInContext('alive=true; callback(77, "New record")',ctx);
  assert.equal(d.open,false,'a real card transition closes stale overview help');
  assert.equal(body.children.length,0);
  console.log(`Contextual help: ${routes.length} complete route descriptions; modal, navigation and permission lifecycle passed`);
})().catch(error => { console.error(error); process.exitCode = 1; });
