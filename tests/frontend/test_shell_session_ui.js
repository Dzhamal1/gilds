/* Regression tests on the actual HTML-loaded shell, without a real browser. */
'use strict';
const {assetPath} = require('./asset_path.js');

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

// Track attachment to the document, in particular the removal of an old mount.
class Node {
  constructor(tag = 'div', id = '') {
    this.tagName = tag;
    this.id = id;
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.classes = new Set();
    this.classList = {
      add: value => this.classes.add(value),
      remove: value => this.classes.delete(value),
      contains: value => this.classes.has(value),
      toggle: (value, enabled) => {
        enabled ??= !this.classes.has(value);
        enabled ? this.classes.add(value) : this.classes.delete(value);
      }
    };
    this.hidden = false;
    this.open = false;
    this.value = '';
    this._text = '';
    this.handlers = {};
    this.root = false;
  }
  get isConnected() {return this.root || !!this.parentElement?.isConnected;}
  get textContent() {return this._text + this.children.map(n => n.textContent).join('');}
  set textContent(value) {this.replaceChildren(); this._text = String(value);}
  append(...nodes) {
    for (const n of nodes) {n.parentElement = this; this.children.push(n);}
  }
  replaceChildren(...nodes) {
    for (const n of this.children) n.parentElement = null;
    this.children = [];
    this._text = '';
    this.append(...nodes);
  }
  get firstElementChild() {return this.children[0];}
  get lastElementChild() {return this.children.at(-1);}
  setAttribute(name, value) {this.attributes[name] = String(value);}
  getAttribute(name) {return this.attributes[name];}
  removeAttribute(name) {delete this.attributes[name];}
  addEventListener(name, fn) {this.handlers[name] = fn;}
  querySelector() {return null;}
  querySelectorAll() {return [];}
  focus() {}
  close() {this.open = false;}
  showModal() {this.open = true;}
  add(n) {this.append(n);}
}
const html = fs.readFileSync(assetPath('suite.html'), 'utf8');
const shellScripts = [...html.matchAll(/<script\b[^>]*\bsrc="\/(suite(?:-[a-z]+)?\.js)"/g)].map(m => m[1]);
assert.ok(shellScripts.includes('suite.js'));
function setup(training = false) {
  const nodes = new Map();
  const node = id => {
    if (!nodes.has(id)) {const n = new Node('div', id); n.root = true; nodes.set(id, n);}
    return nodes.get(id);
  };
  const requests = [], timers = new Map(); let timerId=0;
  const document = {getElementById: node, createElement: tag => new Node(tag), body: {dataset: {mode: 'part05', ...(training ? {trainingPicker:'true'} : {})}, classList: {toggle() {}}}, addEventListener() {}};
  const context = vm.createContext({document, window: {addEventListener() {}, matchMedia: () => ({matches: false})}, localStorage: {}, Node, Option: function(text, value) {this.textContent = text; this.value = value;}, fetch: (path, options) => new Promise(resolve => requests.push({path, options, resolve})), setTimeout: (callback,delay)=>{const id=++timerId;timers.set(id,{callback,delay});return id;}, clearTimeout(id){timers.delete(id);}, console, Workspace5: {usesLightChrome: (enabled, mode) => enabled || mode === 'part05', icon: () => new Node('svg'), savedViewKey: async () => null}});
  for (const name of shellScripts) vm.runInContext(fs.readFileSync(assetPath(name), 'utf8'), context, {filename: name});
  const run = script => vm.runInContext(script, context);
  const respond = (path, data, status = 200) => {
    const request = requests.find(x => x.path === path && !x.done);
    assert.ok(request, 'missing request: ' + path);
    request.done = true;
    request.resolve({status, ok: status < 400, json: async () => data});
  };
  return {node, run, respond, requests, timers};
}
const tick = () => new Promise(resolve => setImmediate(resolve));
const oldDash = "dash={part05:true,part04:true,role_id:'apu',role:'АПУ',login:'old'};token='old-token'";
const tests = {
  async 'training picker enters and changes persona without exposing password or old menu'() {
    const {node, run, respond, requests} = setup(true);
    const data = {choices:[{id:'p',label:'Президент',role:'president',group:'Руководство'},{id:'a',label:'АПУ А',role:'apu',group:'АПУ'}]};
    assert.equal(node('loginForm').hidden, true);
    assert.equal(node('trainingPickerForm').hidden, false);
    respond('/api/training-role-picker', data); await tick();
    assert.match(node('trainingChoice').textContent, /Президент/);
    assert.match(node('trainingChoice').textContent, /АПУ А/);
    node('trainingChoice').value = 'p';
    run("show=async()=>{};buildNav=()=>{}");
    const first = node('trainingPickerForm').onsubmit({preventDefault(){}});
    const second = node('trainingPickerForm').onsubmit({preventDefault(){}});
    assert.equal(requests.filter(r=>r.path==='/api/training-role-picker' && r.options.method==='POST').length,1);
    const post = requests.find(r=>r.path==='/api/training-role-picker' && r.options.method==='POST');
    assert.equal(post.options.headers['X-Guild-Training'],'1');
    assert.equal(post.options.headers.Authorization,undefined);
    assert.deepEqual(JSON.parse(post.options.body),{id:'p'});
    respond('/api/training-role-picker',{token:'pres',role:'president',label:'Президент'}); await tick();
    respond('/api/suite/dashboard',{part05:true,part04:true,role_id:'president',role:'Президент',login:'private-login'}); await first; await second;
    assert.equal(node('workspace').hidden,false);
    assert.equal(node('passwordButton').hidden,true);
    assert.equal(node('roleSwitchButton').textContent,'Сменить роль');
    assert.equal(node('userLabel').textContent,'Президент');
    run("dirtyCheck=()=>false");
    await run("changeTrainingRole('a')");
    assert.equal(requests.filter(r=>r.path==='/api/training-role-picker' && r.options.method==='POST').length,1,'dirty guard must prevent switch');
    run("dirtyCheck=null");
    const opening = node('roleSwitchButton').onclick();
    respond('/api/training-role-picker',data); await opening;
    assert.match(node('dialogContent').textContent,/АПУ А/);
    const switching=run("changeTrainingRole('a')");
    respond('/api/training-role-picker',{token:'apu',role:'apu',label:'АПУ А'});await tick();
    assert.equal(node('nav').children.length,0);
    assert.equal(node('dialogContent').textContent,'');
    assert.equal(node('roleLabel').textContent,'');
    respond('/api/suite/dashboard',{part05:true,part04:true,role_id:'apu',role:'АПУ',login:'private-apu'});await switching;
    assert.equal(run('token'),'apu');
    assert.equal(node('userLabel').textContent,'АПУ А');
    assert.equal(requests.filter(r=>r.path==='/api/login').length,0);
  },
  async 'late training switch cannot attach a token after session has ended'() {
    const {node,run,respond,requests} = setup(true);
    respond('/api/training-role-picker',{choices:[]});await tick();
    run(oldDash);
    const pending=run("changeTrainingRole('a')");
    run("endSession();token='new-session'");
    respond('/api/training-role-picker',{token:'old-switch',role:'apu',label:'АПУ А'});
    await tick();
    const logout=requests.find(r=>r.path==='/api/logout');
    assert.equal(logout.options.headers.Authorization,'Bearer old-switch');
    respond('/api/logout',{ok:true});
    await pending;
    assert.equal(run('token'),'new-session');
    assert.equal(node('dialogContent').textContent,'');
  },
  async 'due notification counter polls without duplicate requests or stale persona results'() {
    const {node,run,respond,requests,timers}=setup();
    run(oldDash+";dash.part06=true;part5Chrome(true)");
    const due=()=>[...timers.entries()].find(([id,t])=>t.delay===60000);
    assert.ok(due(),'periodic refresh must be armed only in active workspace');
    const [timer,task]=due();timers.delete(timer);const pending=task.callback();
    assert.equal(requests.filter(r=>r.path==='/api/notifications6').length,1);
    assert.equal(due(),undefined,'no overlapping refresh');
    respond('/api/notifications6',{unread:4});await pending;
    assert.equal(node('part6Unread').textContent,'4');assert.ok(due());
    const [id,t]=due();timers.delete(id);const old=t.callback();
    run("endSession();token='new-session'");
    respond('/api/notifications6',{unread:99});await old;
    assert.equal(node('part6Unread').textContent,'0');assert.equal(due(),undefined);
    assert.equal(requests.filter(r=>r.path==='/api/notifications6').length,2);
  },
  'generic dialog is labelled'() {
    const {node,run}=setup();
    run(oldDash+";dialog('Сменить роль',el('p','Выбор'))");
    assert.equal(node('dialog').attributes['aria-labelledby'],'dialogTitle');
    assert.equal(node('dialogContent').children[0].children[0].id,'dialogTitle');
    run('closeDialog()');assert.equal(node('dialogContent').textContent,'');
  },
  'logout clears protected dialog, navigation and notification content'() {
    const {node, run} = setup();
    run(oldDash + ";activeReg={name:'private registry'};query='private search';offset=100;section='organizations';dialog('Карточка',el('p','private attachment'));notify('private message');endSession()" );
    assert.equal(node('dialog').open, false);
    assert.equal(node('dialogContent').textContent, '', 'closed modal still contains protected data');
    assert.equal(node('notice').hidden, true);
    assert.equal(node('notice').textContent, '');
    assert.equal(run('activeReg'), null);
    assert.equal(run('query'), '');
    assert.equal(run('offset'), 0);
    assert.equal(run('section'), 'dashboard');
  },
  async 'late credential response cannot reveal a password in the following session'() {
    const {node, run, respond} = setup();
    run(oldDash);
    const pending = run("executeAccount({action:'reset',login:'old-account'})").catch(() => {});
    run("endSession();token='new-token';dash={part05:true,role_id:'member',login:'new'}");
    respond('/api/suite/account', {password: 'old-private-password', login: 'old-account'});
    await tick();
    assert.doesNotMatch(node('dialogContent').textContent, /old-private-password/);
    assert.equal(node('dialog').open, false);
    assert.equal(run('token'), 'new-token');
    await pending;
  },
  async 'failed role refresh leaves no old role menu and ends the replacement session'() {
    const {node, run, respond} = setup();
    run(oldDash + ";part5Sections=new Set(['organizations','my-access']);buildNav();dialog('Смена роли',el('p','previous role data'))");
    run("section='organizations';refreshPart5QuickNavigation()");
    const tools = node('nav').children.find(n=>n.dataset.employeeNavTools==='true');
    const oldPin = tools.children[1];
    oldPin.onclick();
    assert.equal(run("JSON.stringify(part5NavigationState().pinned)"), '["organizations"]');
    const pending = run("changeRole('kau')").catch(() => {});
    respond('/api/access/switch', {token: 'role-token'});
    await tick();
    assert.equal(node('dialogContent').textContent, '', 'role change must remove stale dialog content');
    assert.equal(node('nav').children.length, 0, 'old role menu must disappear while new permissions load');
    assert.equal(node('roleLabel').textContent, '');
    assert.equal(run("JSON.stringify(part5NavigationState().pinned)"), '[]', 'old role shortcuts must be cleared with the old menu');
    oldPin.onclick();
    assert.equal(run("JSON.stringify(part5NavigationState().pinned)"), '[]', 'stale shortcut handler is inert during role refresh');
    respond('/api/suite/dashboard', {error: 'Учебный сбой'}, 500);
    await tick();
    // Cleanup of the now unusable replacement token is best effort, never a request under another token.
    respond('/api/logout', {});
    await pending;
    assert.equal(run('token'), '');
    assert.equal(run('dash'), null);
    assert.equal(node('loginScreen').hidden, false);
    assert.equal(node('workspace').hidden, true);
    assert.equal(node('nav').children.length, 0);
  },
  async 'a late legacy dashboard response cannot replace the next page'() {
    const {node, run, respond} = setup();
    run("token='legacy';dash={part05:false,role_id:'president',modules:[{id:'sample',name:'Следующая страница'}]};renderDashboard=p=>p.append(el('p','STALE DASHBOARD'))");
    const pending = run("show('dashboard')");
    await run("show('module:sample')");
    respond('/api/suite/dashboard', {part05: false, role_id: 'president', modules: []});
    await pending;
    assert.doesNotMatch(node('content').textContent, /STALE DASHBOARD/);
    assert.equal(run('frame.src'), '/module/sample');
    assert.equal(run('dash.modules[0].id'), 'sample');
  },
  async 'legacy registry shows the newest search when requests finish in reverse order'() {
    const {node, run, respond} = setup();
    const row = title => ({id: 1, title, status: 'Черновик', source: 'учебный'});
    const find = (root, pred) => pred(root) ? root : root.children.map(n => find(n, pred)).find(Boolean);
    run("token='legacy';dash={part05:false,role_id:'president',modules:[]};schemas=[{id:1,name:'Реестр',owner:'АПУ',fields:[]}]");
    const pending = run('openRegistry(1)');
    respond('/api/records?registry=1&q=&limit=100&offset=0', [row('Начальный')]);
    await pending;
    const search = find(node('content'), n => n.tagName === 'input');
    const searchButton = find(node('content'), n => n.tagName === 'button' && n.textContent === 'Найти');
    search.value = 'first'; searchButton.onclick();
    search.value = 'second'; searchButton.onclick();
    respond('/api/records?registry=1&q=second&limit=100&offset=0', [row('NEWEST SEARCH')]);
    await tick();
    respond('/api/records?registry=1&q=first&limit=100&offset=0', [row('STALE SEARCH')]);
    await tick();
    assert.match(node('content').textContent, /NEWEST SEARCH/);
    assert.doesNotMatch(node('content').textContent, /STALE SEARCH/);
  },
  async 'legacy card requires one explicit save and blocks a second click while pending'() {
    const {node, run, respond, requests} = setup();
    const find = (root, pred) => pred(root) ? root : root.children.map(n => find(n, pred)).find(Boolean);
    run("token='legacy';dash={part05:false,role_id:'president',modules:[]};schemas=[{id:1,name:'Реестр',owner:'АПУ',fields:[],writable:true}]");
    const pending = run('openRegistry(1)');
    respond('/api/records?registry=1&q=&limit=100&offset=0', []);
    await pending;
    await find(node('content'), n => n.tagName === 'button' && n.textContent === 'Новая карточка').onclick();
    assert.equal(requests.filter(r => r.path === '/api/records').length, 0, 'opening form must not create data');
    const save = find(node('dialogContent'), n => n.tagName === 'button' && n.textContent === 'Создать карточку');
    const first = save.onclick();
    const second = save.onclick();
    assert.equal(requests.filter(r => r.path === '/api/records').length, 1, 'one POST for the pending save');
    respond('/api/records', {ids: [2]});
    await tick();
    respond('/api/records?registry=1&q=&limit=100&offset=0', []);
    await Promise.all([first, second]);
  },
  async 'modern shell cannot route a stale section from an inactive part into a different module'() {
    const {node, run} = setup();
    run(oldDash + ";part5Sections=new Set(['finance11-overview']);var rendered=0;var ContractUI={render(){rendered++}};");
    const returned = await run("show('finance11-overview')");
    assert.equal(returned, false);
    assert.equal(run('rendered'), 0);
    assert.match(node('notice').textContent, /Раздел недоступен/);
  },
  async 'legacy logout immediately clears the session and a delayed response cannot end the next one'() {
    const {node, run, respond, requests} = setup();
    run("token='legacy-token';dash={part05:false,role_id:'president',login:'old'}");
    const pending = node('logout').onclick();
    assert.equal(run('token'), '');
    assert.equal(node('workspace').hidden,true);
    assert.equal(requests[0].options.headers.Authorization,'Bearer legacy-token');
    run("token='new-token';dash={part05:false,login:'other'}");
    respond('/api/logout', {});
    await pending;
    assert.equal(run('token'),'new-token');
  }
};
(async () => {
  let failures = 0;
  for (const [name, work] of Object.entries(tests)) {
    try {await work(); console.log('PASS:', name);}
    catch (e) {failures++; console.error('FAIL:', name, '\n', e.message);}
  }
  if (failures) process.exitCode = 1;
})().catch(error => {console.error(error); process.exitCode = 1;});
