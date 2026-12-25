'use strict';
// Маршруты, меню и контекст текущего экрана. Разрешения определяет сервер.
function part5Enabled(id, mode = dash) {
  if (PART5_BASE_SECTIONS.includes(id)) return true;
  if (PART5_DOCUMENT_SECTIONS.includes(id)) return !!mode?.part06;
  const route = PART5_ROUTE_BY_SECTION.get(id);
  return !!route && !!mode?.[route.part];
}

function canOpenPart5Section(id) {
  if (id === 'dashboard') return true;
  if (id === 'search') return true;
  return part5Enabled(id) && part5Sections.has(id);
}

function applyDashboardPermissions(data) {
  part5AsOf = data.as_of ?? null;
  part5Sections = new Set((data.registries || []).map(r => r.section).filter(id => part5Enabled(id)));
  const navigation = part5NavigationState();
  navigation.pinned = allowedPart5Navigation(navigation.pinned);
  navigation.recent = allowedPart5Navigation(navigation.recent);
  if (dash?.part06 && data.part06) $('part6Unread').textContent = String(data.unread ?? 0);
  buildNav();
}

function part5NavTitle(id) {
  if (id === 'action6') return dash?.part13 ? 'Мои действия': 'Требует действия';
  if (id === 'risks8' && dash?.role_id === 'member') return 'Результаты рисков';
  return part5Title(id);
}

// Только идентификаторы разделов в памяти текущего сеанса. resetPart5 очищает их
// при выходе и смене рабочей роли; серверные права не зависят от этих списков.
const PART5_NAV_SHORTCUT_LIMIT = 5;
function part5NavigationState() {
  return part5ViewState.navigation ??= {pinned: [], recent: []};
}

function isPart5MenuRoute(id) {
  return PART5_NAV_GROUPS.some(([, ids]) => ids.includes(id)) && canOpenPart5Section(id);
}

function allowedPart5Navigation(ids) {
  return [...new Set(ids)].filter(isPart5MenuRoute).slice(0, PART5_NAV_SHORTCUT_LIMIT);
}

function part5MenuButton(id, quickKind = '') {
  const sessionToken = token;
  const b = button('', () => {
    if (!sessionToken || token !== sessionToken || !b.isConnected || !isPart5MenuRoute(id)) return;
    return show(id).catch(e => {
      if (token === sessionToken) notify(e.message, true);
    });
  }, '');
  const title = part5NavTitle(id);
  if (quickKind) {
    b.dataset.quickKind = quickKind;
    b.dataset.quickSection = id;
  } else b.dataset.section = id;
  b.title = title;
  b.setAttribute('aria-label', title);
  append(b, Workspace5.icon(id), el('span', title));
  if (section === id) {
    b.classList.add('active');
    // Основная навигация отмечает текущую страницу, быстрые переходы — только визуально.
    if (!quickKind) b.setAttribute('aria-current', 'page');
  }
  return b;
}

function part5NavTools() {
  return Array.from($('nav').children).find(n => n.dataset.employeeNavTools === 'true');
}

function part5MenuSearch(value) {
  const needle = String(value).trim().toLocaleLowerCase('ru').replace(/ё/g, 'е');
  const nav = $('nav'), tools = part5NavTools();
  if (!tools) return;
  // Ищем исключительно по разрешённым названиям разделов, уже построенным для роли.
  let heading = null, found = 0;
  for (const item of nav.children) {
    if (item.className === 'design-nav-heading') {
      heading = item;
      heading.hidden = true;
    } else if (item.dataset.section) {
      const match = part5NavTitle(item.dataset.section).toLocaleLowerCase('ru').replace(/ё/g, 'е').includes(needle);
      item.hidden = !match;
      if (match) {
        found++;
        if (heading) heading.hidden = false;
      }
    }
  }
  tools.children[2].hidden = !!needle;
  tools.children[3].hidden = found > 0;
}

function clearPart5MenuSearch() {
  const search = part5NavTools()?.children[0];
  if (!search) return;
  search.value = '';
  part5MenuSearch('');
}

function refreshPart5QuickNavigation() {
  const tools = part5NavTools();
  if (!tools) return;
  const {pinned, recent} = part5NavigationState();
  const pin = tools.children[1], quick = tools.children[2];
  const canPin = isPart5MenuRoute(section);
  const isPinned = canPin && pinned.includes(section);
  pin.disabled = !canPin;
  pin.setAttribute('aria-pressed', String(isPinned));
  pin.title = canPin ? (isPinned ? 'Открепить: ' : 'Закрепить: ') + part5NavTitle(section) : 'Нет доступного раздела';
  pin.setAttribute('aria-label', pin.title);
  pin.replaceChildren(el('span', isPinned ? '★' : '☆', 'employee-nav-star'), el('span', isPinned ? 'Открепить раздел' : 'Закрепить раздел'));
  quick.replaceChildren();
  const groups = [
    ['Закреплённое', allowedPart5Navigation(pinned), 'pinned'],
    ['Недавние', allowedPart5Navigation(recent).filter(id => !pinned.includes(id)), 'recent']
  ];
  for (const [label, ids, kind] of groups) {
    if (!ids.length) continue;
    const group = el('div', null, 'employee-nav-group');
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', label);
    group.append(el('div', label, 'design-nav-heading'));
    for (const id of ids) group.append(part5MenuButton(id, kind));
    quick.append(group);
  }
  part5MenuSearch(tools.children[0].value);
}

function buildPart5NavTools(nav) {
  const state = part5NavigationState();
  const tools = el('div', null, 'employee-nav-tools');
  tools.dataset.employeeNavTools = 'true';
  const search = el('input', null, 'employee-nav-search');
  search.type = 'search';
  search.placeholder = 'Найти раздел';
  search.autocomplete = 'off';
  search.setAttribute('aria-label', 'Поиск по разделам меню');
  search.oninput = () => {
    if (part5NavigationState() === state && part5NavTools() === tools) part5MenuSearch(search.value);
  };
  const pin = button('', () => {
    if (part5NavigationState() !== state || part5NavTools() !== tools || !isPart5MenuRoute(section)) return;
    if (state.pinned.includes(section)) state.pinned = state.pinned.filter(id => id !== section);
    else {
      state.pinned = allowedPart5Navigation(state.pinned);
      if (state.pinned.length >= PART5_NAV_SHORTCUT_LIMIT) {
        notify('Можно закрепить не более пяти разделов. Сначала открепите один из них.');
        return;
      }
      state.pinned.push(section);
    }
    refreshPart5QuickNavigation();
  }, 'employee-nav-pin');
  pin.dataset.navPin = 'true';
  const empty = el('p', 'Разделы не найдены', 'employee-nav-empty');
  empty.hidden = true;
  empty.setAttribute('role', 'status');
  append(tools, search, pin, el('div', null, 'employee-nav-quick'), empty);
  nav.append(tools);
}

function rememberPart5Navigation(id) {
  if (!isPart5MenuRoute(id)) return;
  const state = part5NavigationState();
  state.recent = allowedPart5Navigation([id, ...state.recent]);
}

function buildNav() {
  let n = $('nav');
  n.replaceChildren();
  if (dash?.part05) {
    buildPart5NavTools(n);
    for (const [group, ids] of PART5_NAV_GROUPS) {
      const visible = ids.filter(canOpenPart5Section);
      if (!visible.length) continue;
      n.append(el('div', group, 'design-nav-heading'));
      for (const id of visible) n.append(part5MenuButton(id));
    }
    refreshPart5QuickNavigation();
    return;
  }
  let items = [['dashboard', 'Панель управления', '◈']];
  if (dash.part02) {
    items.push(['organizations', 'Организации', '▤']);
    if (dash.part03) {
      items.push(['contracts', dash.role_id === 'member' ? 'Мои договоры': 'Договоры', '▧'], ['objects', dash.role_id === 'member' ? 'Мои объекты': 'Объекты', '◇'])
    }
    if (dash.part04) {
      items.push(['my-access', 'Мои назначения', '♙']);
      if (['uit', 'president'].includes(dash.role_id)) items.push(['access', 'Сотрудники и доступы', '▣'])
    }
    for (const [id, title, icon] of items) {
      let b = button('', () => show(id).catch (e => notify(e.message, true)), '');
      b.dataset.section = id;
      append(b, el('span', icon, 'nav-icon'), el('span', title));
      n.append(b)
    }
    return
  }
  if (dash.role_id !== 'member') items.push(['registries', 'Реестры и карточки', '▤']);
  for (let m of dash.modules) items.push(['module:' + m.id, m.name, '▧']);
  if (dash.role_id !== 'member') items.push(['assistant', 'Локальный помощник', '✦']);
  if (!dash.restricted) items.push(['imports', 'Загрузка и сверка', '⇅']);
  if (dash.role_id === 'uit') items.push(['accounts', 'Пользователи и доступы', '♙']);
  for (const [id, title, icon] of items) {
    let b = button('', () => show(id).catch (e => notify(e.message, true)), '');
    b.dataset.section = id;
    append(b, el('span', icon, 'nav-icon'), el('span', title));
    n.append(b)
  }
}
// Один контекст на экран: ни ответ, ни сохранение старой формы не применяются к новой странице.
function pageContext(mount) {
  const sessionToken = token;
  const alive = () => token === sessionToken && mount.isConnected;
  const subapi = async (path, method = 'GET', body) => {
    if (!alive()) throw Error('Экран или сеанс завершён');
    const result = await api(path, method === 'GET' ? undefined : body ?? {});
    if (!alive()) throw Error('Экран или сеанс завершён');
    return result;
  };
  const safeNotify = (message, bad) => {
    if (alive()) notify(message, bad);
  };
  return {token: sessionToken, alive, api: subapi, notify: safeNotify};
}

async function legacyShow(id, options = {}) {
  section = id;
  frame = null;
  closeSidebar();
  for (let b of $('nav').children) b.classList.toggle('active', b.dataset.section === id);
  const content = el('div');
  $('content').replaceChildren(content);
  const context = pageContext(content);
  let title = $('nav').querySelector('[data-section="' + id + '"]')?.lastElementChild?.textContent || 'Реестр';
  $('pageTitle').textContent = title;
  try {
    if (id === 'dashboard') {
      const current = await api('/api/suite/dashboard');
      if (!context.alive()) return;
      dash = current;
      if (dash.part02) {
        let q = panel(dash.part04 ? 'Часть 4 · Назначения, полномочия и рабочее пространство': dash.part03 ? 'Часть 3 · Организации, договоры и объекты': 'Часть 2 · Учебная карточка организации', dash.part03 ? 'Только вымышленные данные. Черновики, проверка КАУ, связи; реальные риски, финансовая сверка и официальный обмен не подключены.': 'Только вымышленные данные. Договоры, контроль, финансовая сверка и официальный обмен будут реализованы в следующих частях.');
        let m = el('div', null, 'metrics');
        for (let x of dash.counts) append(m, metric(x.name, x.count, x.registry === 1));
        append(q, m, button('Открыть организации', () => show('organizations'), 'primary'));
        if (dash.part03) append(q, button('Открыть договоры', () => show('contracts'), 'primary'), button('Открыть объекты', () => show('objects'), 'secondary'));
        if (dash.part04) {
          let n = el('section', null, 'panel');
          n.append(el('h2', 'Назначения, истекающие в течение 3 дней'));
          for (let a of dash.access_notices || []) {
            n.append(el('p', typeof a === 'string' ? a: (a.message || [(a.role || ''), (a.scope_kind || ''), (a.end || '')].join(' · ')), 'help'))
          }
          if (!(dash.access_notices || []).length) n.append(el('p', 'Нет уведомлений', 'empty'));
          n.append(button('Мои назначения', () => show('my-access'), 'secondary'));
          content.append(q, n)
        } else content.append(q)
      } else renderDashboard(content)
    } else if (dash.part02 && (id === 'organizations' || dash.part03 && ['contracts', 'objects'].includes(id) || dash.part04 && ['access', 'my-access'].includes(id))) {
      const mount = content;
      const {alive, api: subapi, notify: safeNotify, token: sessionToken} = context;
      const navigate = (section, initialId, orgId) => {
        if (alive()) return show(section, {initialId, orgId}).catch (e => safeNotify(e.message, true))
      };
      const args = {
        api: subapi,
        token: sessionToken,
        role: dash.role_id,
        notify: safeNotify,
        initialId: options.initialId,
        orgId: options.orgId,
        part4: !!dash.part04
      };
      if (id === 'organizations') {
        if (dash.part03) Object.assign(args, {
          openContracts: orgId => navigate('contracts', undefined, orgId),
          openObjects: orgId => navigate('objects', undefined, orgId)
        });
        await OrganizationUI.render(mount, args)
      } else if (['access', 'my-access'].includes(id)) await AccessUI.render(mount, {
        ...args,
        section: id,
        onSwitch: role => alive() ? changeRole(role): Promise.reject(Error('Сеанс завершён'))
      }); else await ContractUI.render(mount, {...args, section: id, navigate, openOrganization: id => navigate('organizations', id)})
    } else if (id === 'registries') {
      await renderRegistries(content, context)
    } else if (id === 'accounts') {
      await renderAccounts(content, context)
    } else if (id === 'assistant') {
      await renderAssistant(content, context)
    } else if (id === 'imports') {
      await renderImports(content, context)
    } else if (id.startsWith('module:')) {
      let m = dash.modules.find(x => x.id === id.slice(7));
      if (!m) throw Error('Раздел недоступен');
      let f = el('iframe', null, 'module-frame');
      f.title = m.name;
      f.src = '/module/' + m.id;
      frame = f;
      f.onload = () => {
        if (frame === f && token) f.contentWindow.postMessage({type: 'guild-session', token}, location.origin)
      };
      append(content, f)
    }
  } catch (error) {
    if (context.alive()) throw error;
  }
}
function part5Title(id) {
  if (id === 'action6' && dash?.part13) return 'Мои действия';
  return dash?.role_id === 'member' && id === 'contracts' ? 'Мои договоры': dash?.role_id === 'member' && id === 'objects' ? 'Мои объекты': part5Titles[id] || 'Раздел';
}
function drawBreadcrumbs() {
  const n = $('workspaceBreadcrumbs');
  n.replaceChildren();
  if (!dash?.part05 || !part5Current) return;
  const chain = [...part5Trail, part5Current];
  if (chain[0]?.id !== 'dashboard') chain.unshift({id: 'dashboard', options: {}, synthetic: true});
  for (let i = 0; i < chain.length; i++) {
    const c = chain[i];
    if (i > 0) n.append(Workspace5.icon('chevron'));
    const title = part5Title(c.id) + (c.label ? ' · ' + c.label: '');
    if (i === chain.length - 1) n.append(el('span', title, 'w5-crumb-current')); else {
      const b = button(
        title,
        () => {
          let index = part5Trail.indexOf(c);
          const {initialFilter, ...restore} = c.options;
          show(c.id, {...restore, backIndex: index}).catch (e => notify(e.message, true))
        },
        'w5-crumb-link'
      );
      n.append(b)
    }
  }
}
async function showPart5(id, options = {}) {
  // Старый пункт меню Президента ведёт на единый каталог; права проверяются как обычно.
  if (id === 'assistants13-settings' && dash?.role_id === 'president') id = 'assistants13-passports';
  if (!canOpenPart5Section(id)) {
    notify('Раздел недоступен для текущего назначения', true);
    return false;
  }
  if (!guardDirty()) return false;
  // Уже открытая справка относится к предыдущему экрану; фокус ниже перейдёт к заголовку.
  window.GuildPageHelp?.close(false);
  if (Number.isInteger(options.backIndex)) {
    part5Trail = part5Trail.slice(0, Math.max(0, options.backIndex))
  } else if (options.via && part5Current) {
    part5Trail.push(part5Current);
    if (part5Trail.length > 12) part5Trail.shift();
  } else part5Trail = [];
  const currentOptions = {
    initialId: options.initialId,
    orgId: options.orgId,
    initialFilter: options.initialFilter,
    query: options.query
  };
  part5Current = {id, options: currentOptions, label: ''};
  section = id;
  frame = null;
  closeSidebar();
  for (let b of $('nav').children) {
    const active = b.dataset.section === id;
    b.classList.toggle('active', active);
    if (active) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current')
  }
  clearPart5MenuSearch();
  refreshPart5QuickNavigation();
  $('pageTitle').textContent = part5Title(id);
  $('pageTitle').tabIndex = - 1;
  $('pageTitle').focus();
  if (id === 'search') $('workspaceQuery').value = options.query ?? $('workspaceQuery').value;
  drawBreadcrumbs();
  const content = $('content'), mount = el('div');
  content.replaceChildren(mount);
  const {alive, api: subapi, notify: safeNotify, token: sessionToken} = pageContext(mount);
  const navigate = (target, initialId, orgId, initialFilter) => {
    if (alive()) return show(target, {initialId, orgId, initialFilter, via: true}).catch (e => safeNotify(e.message, true))
  };
  const onNavigate = (initialId, label) => {
    if (!alive() || !part5Current || part5Current.id !== id) return;
    const nextId = initialId ?? undefined;
    // В модуле открылась другая карточка, а не просто обновился её заголовок.
    if (part5Current.options.initialId !== nextId || nextId == null && part5Current.label !== (label || '')) window.GuildPageHelp?.close();
    part5Current.options.initialId = nextId;
    part5Current.label = label || '';
    drawBreadcrumbs();
  };
  const registerDirty = fn => {
    if (alive()) dirtyCheck = typeof fn === 'function' ? fn: null;
  };
  const args = {
    api: subapi,
    token: sessionToken,
    login: dash.login,
    role: dash.role_id,
    notify: safeNotify,
    part4: true,
    part5: true,
    part6: !!dash?.part06,
    part9: !!dash?.part09,
    part11: !!dash?.part11,
    part10: !!dash?.part10,
    part12: !!dash?.part12,
    part13: !!dash?.part13,
    viewState: part5ViewState,
    initialId: options.initialId,
    orgId: options.orgId,
    initialFilter: options.initialFilter,
    asOf: part5AsOf,
    savedViewsKey: part5SavedKey,
    navigate,
    onNavigate,
    registerDirty,
    isActive: alive
  };
  try {
    await renderPart5Page(id, mount, args, options);
    if (alive()) {
      rememberPart5Navigation(id);
      refreshPart5QuickNavigation();
    }
  } catch (error) {
    if (alive()) throw error;
  }
}

// Общий вход для всех новых профильных модулей. Особые параметры нужны только базовым экранам.
async function renderPart5Page(id, mount, args, options) {
  const {isActive: alive, api: subapi, navigate} = args;
  if (id === 'dashboard') {
    part5Sections = new Set();
    buildNav();
    await Workspace5.renderDashboard(mount, {
      ...args,
      onData: data => {
        if (alive()) applyDashboardPermissions(data);
      },
      onClear: page => {
        if (alive()) clearDashboardExtras(page);
      },
      onRender: (page, data) => {
        if (alive()) mountDashboardExtras(page, data, navigate, args);
      }
    });
    return;
  }
  if (id === 'search') {
    await Workspace5.renderSearch(mount, {
      ...args,
      query: options.query ?? $('workspaceQuery').value,
      onQuery: q => {
        if (alive() && part5Current?.id === 'search') {
          part5Current.options.query = q;
          $('workspaceQuery').value = q;
        }
      }
    });
    return;
  }
  if (id === 'organizations') {
    await OrganizationUI.render(mount, {
      ...args,
      openContracts: orgId => navigate('contracts', undefined, orgId),
      openObjects: orgId => navigate('objects', undefined, orgId)
    });
    return;
  }
  if (['access', 'my-access'].includes(id)) {
    await AccessUI.render(mount, {
      ...args,
      section: id,
      onSwitch: role => alive() ? changeRole(role) : Promise.reject(Error('Сеанс завершён'))
    });
    return;
  }
  if (['contracts', 'objects'].includes(id)) {
    await ContractUI.render(mount, {...args, section: id, openOrganization: id => navigate('organizations', id)});
    return;
  }
  if (dash?.part06 && PART5_DOCUMENT_SECTIONS.includes(id)) {
    const updateUnread = n => {
      if (alive()) $('part6Unread').textContent = String(n ?? 0);
    };
    await Workspace6.render(mount, {
      ...args,
      section: id,
      login: dash.login,
      onUnread: updateUnread,
      onNotificationsChanged: updateUnread
    });
    if (alive()) try {
      const n = await subapi('/api/notifications6');
      updateUnread(n.unread);
    } catch { /* Счётчик уже обновляется из доступных данных профильного экрана. */ }
    return;
  }
  const route = PART5_ROUTE_BY_SECTION.get(id);
  if (!route || !dash?.[route.part]) throw Error('Раздел недоступен');
  const module = window[route.module];
  if (!module || typeof module.render !== 'function') throw Error(route.error);
  await module.render(mount, {...args, section: id});
}

async function show(id, options = {}) {
  if (dash?.part05) return showPart5(id, options);
  return legacyShow(id, options);
}
