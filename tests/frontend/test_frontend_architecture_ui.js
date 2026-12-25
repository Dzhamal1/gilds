/* Architecture contract: a section has one route, one menu slot and one label. */
'use strict';
const {assetPath, frontendRoot, logicalAssets} = require('./asset_path.js');

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = file => fs.readFileSync(assetPath(file), 'utf8');
// Every frontend byte belongs to exactly one physical asset in the shared map.
// This also prevents tests accidentally loading stale copies in the old source directory.
const path = require('node:path');
function physicalFiles(dir) {
  return fs.readdirSync(dir, {withFileTypes: true}).flatMap(entry => {
    const filename = path.join(dir, entry.name);
    assert.ok(!entry.isSymbolicLink(), 'asset directory may not contain symlinks');
    return entry.isDirectory() ? physicalFiles(filename) : [filename];
  });
}
const mapped = Object.keys(logicalAssets).map(assetPath);
assert.equal(new Set(mapped).size, mapped.length, 'duplicate physical asset');
assert.deepEqual(mapped.sort(), physicalFiles(frontendRoot).filter(f => f !== path.join(frontendRoot, 'assets.json')).sort(), 'asset map and frontend tree differ');
assert.throws(() => assetPath('../layout.py'), /Unlisted frontend asset/);
assert.throws(() => assetPath('toString'), /Unlisted frontend asset/);
const html = read('suite.html');
const scripts = [...html.matchAll(/<script\b[^>]*\bsrc="\/([^"]+)"/g)].map(m => m[1]);
for (const name of scripts) assert.ok(fs.statSync(assetPath(name)).isFile());
for (const name of [...html.matchAll(/<link\b[^>]*\bhref="\/([^"]+\.css)"/g)].map(m=>m[1])) assert.ok(fs.statSync(assetPath(name)).isFile());
for (const name of ['suite-navigation.js', 'suite-dashboard.js', 'suite-legacy.js']) {
  assert.ok(scripts.includes(name));
  assert.ok(scripts.indexOf(name) < scripts.indexOf('suite.js'), 'declarations before the shell binds handlers');
}
const context = vm.createContext({window: {}});
vm.runInContext(read('suite-sections.js'), context);
vm.runInContext(read('suite-navigation.js'), context);
assert.ok(scripts.indexOf('suite-sections.js') < scripts.indexOf('workspace5.js'));
assert.ok(scripts.indexOf('workspace5_plots.js') >= 0 && scripts.indexOf('workspace5_plots.js') < scripts.indexOf('workspace5.js'));
assert.ok(scripts.indexOf('finance11_metadata.js') >= 0 && scripts.indexOf('finance11_metadata.js') < scripts.indexOf('finance11_ui.js'));
assert.doesNotMatch(read('finance11_metadata.js'), /document\.|fetch\(/, 'metadata must stay independent of DOM and HTTP');
const routes = JSON.parse(vm.runInContext('JSON.stringify(PART5_PROFILE_ROUTES)', context));
const categories = JSON.parse(vm.runInContext('JSON.stringify(PART5_NAV_GROUPS)', context));
const titles = JSON.parse(vm.runInContext('JSON.stringify(part5Titles)', context));
const routeSections = routes.flatMap(r => r.sections);
const known = JSON.parse(vm.runInContext("JSON.stringify([...PART5_BASE_SECTIONS,...PART5_DOCUMENT_SECTIONS])", context)).concat(routeSections, ['dashboard', 'search']);
assert.equal(new Set(known).size, known.length, 'duplicate route');
const menu = categories.flatMap(([, ids]) => ids);
assert.equal(menu.length, new Set(menu).size, 'duplicate menu item');
assert.ok(menu.includes('assistants13-passports'), 'canonical assistant catalogue');
assert.ok(menu.includes('assistants13-jobs'), 'assistant drafts remain a separate workflow');
assert.ok(!menu.includes('assistants13-settings'), 'settings are already on the assistant catalogue; no duplicate page');
assert.ok(!context.window.GuildSectionCatalog.registryIds.includes('assistants13-settings'), 'no duplicate dashboard registry');
// A stale internal request from the old President menu may reach canonical
// navigation, but only through the usual current permission and dirty check.
vm.runInContext(`
  var dash = {part13: true, role_id: 'president'};
  var part5Sections = new Set(['assistants13-passports']);
  var reachedGuard = false;
  function notify() {}
  function guardDirty() { reachedGuard = true; return false; }
  showPart5('assistants13-settings');
`, context);
assert.equal(vm.runInContext('reachedGuard', context), true, 'old President navigation maps to the canonical page');
vm.runInContext("reachedGuard=false; dash.role_id='member'; showPart5('assistants13-settings')", context);
assert.equal(vm.runInContext('reachedGuard', context), false, 'old President navigation does not become an extra member route');
vm.runInContext("dash.role_id='president'; part5Sections.clear(); showPart5('assistants13-settings')", context);
assert.equal(vm.runInContext('reachedGuard', context), false, 'alias still requires current canonical permission');


assert.deepEqual([...menu].sort(), [...known].sort(), 'menu and route inventory differ');
assert.deepEqual(Object.keys(titles).sort(), [...known].sort(), 'title inventory differs');
assert.deepEqual([...context.window.GuildSectionCatalog.registryIds].sort(), known.filter(id=>!['dashboard','search'].includes(id)).sort(), 'dashboard catalogue inventory differs');
for (const route of routes) {
  for (const id of route.sections) {
    assert.equal(vm.runInContext(`part5Enabled(${JSON.stringify(id)}, {})`, context), false, id + ' is disabled in older modes');
    assert.equal(vm.runInContext(`part5Enabled(${JSON.stringify(id)}, {${route.part}:true})`, context), true, id + ' is enabled in own mode');
  }
}
assert.ok(scripts.indexOf('flow_record_ui.js') > scripts.indexOf('control9_schedule_ui.js'), 'shared record engine loads after its primitives');
for (const consumer of ['discipline10_ui.js', 'legal10_ui.js', 'governance12_ui.js']) {
  assert.ok(scripts.indexOf('flow_record_ui.js') < scripts.indexOf(consumer), 'record engine loads before ' + consumer);
  assert.doesNotMatch(read(consumer), /window\.FlowRecordUI\s*=/, 'no duplicate record engine in ' + consumer);
}
assert.match(read('flow_record_ui.js'), /window\.FlowRecordUI\s*=/);
assert.ok(html.includes('href="/flow_record_ui.css"'));
assert.match(read('flow_record_ui.css'), /\.flow-record/);
for(const file of ['discipline10_ui.css','governance12_ui.css'])assert.doesNotMatch(read(file), /\.flow-record\s*\{/);
console.log('Frontend module/route inventory and deferred script ordering: PASS');
