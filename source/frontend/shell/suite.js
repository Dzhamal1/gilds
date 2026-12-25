'use strict';
const $ = id => document.getElementById(id);
let token = '',
  dash = null,
  schemas = [],
  section = 'dashboard',
  activeReg = null,
  offset = 0,
  query = '',
  toastTimer,
  frame = null;
let loginPending = false, sidebarCollapsed = false;
const trainingMode = document.body.dataset.trainingPicker === 'true';
const trainingPath = '/api/training-role-picker';
let trainingPending = false, trainingDisplayLabel = '';
let part5Sections = new Set(),
  part5ViewState = {},
  part5Trail = [],
  part5Current = null,
  part5AsOf = null,
  part5SavedKey = undefined,
  dirtyCheck = null;
const el = (tag, txt, cls) => {
  let e = document.createElement(tag);
  if (txt !== undefined && txt !== null) e.textContent = String(txt);
  if (cls) e.className = cls;
  return e
};
const append = (p, ...children) => {
  p.append(...children);
  return p
};
const button = (txt, fn, cls = 'secondary') => {
  let b = el('button', txt, cls);
  b.type = 'button';
  b.onclick = fn;
  return b
};
const panel = (title, desc) => {
  let p = el('section', null, 'panel'), head = el('div', null, 'panel-head'), a = el('div');
  append(a, el('h2', title));
  if (desc) append(a, el('p', desc));
  append(head, a);
  append(p, head);
  return p
};
const label = (txt, control) => append(el('label', txt), control);
const input = (type = 'text', value = '') => {
  let x = el('input');
  x.type = type;
  x.value = value;
  return x
};
const select = (options) => {
  let x = el('select');
  for (const [v, t] of options) x.add(new Option(t, v));
  return x
};
const table = (heads, rows) => {
  let t = el('table'), h = el('thead'), r = el('tr');
  heads.forEach(v => r.append(el('th', v)));
  h.append(r);
  t.append(h);
  let body = el('tbody');
  rows.forEach(row => {
    let tr = el('tr');
    row.forEach(v => {
      let td = el('td');
      if (v instanceof Node) td.append(v); else td.textContent = v ?? '—';
      tr.append(td)
    });
    body.append(tr)
  });
  t.append(body);
  return append(el('div', null, 'tablewrap'), t)
};
function notify(txt, bad = false) {
  let n = $('notice');
  n.textContent = txt;
  n.classList.toggle('bad', bad);
  n.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => n.hidden = true, 7000)
}
// Токен хранится только в памяти. Ответ старого сеанса нельзя применять к новому.
async function api(path, body) {
  const requestToken = token;
  const headers = {'Content-Type': 'application/json'};
  if (path === trainingPath) {
    headers['X-Guild-Training'] = '1';
    if (requestToken) headers.Authorization = 'Bearer ' + requestToken;
  } else headers.Authorization = 'Bearer ' + requestToken;
  const res = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store'
  });
  const d = await res.json();
  // При смене роли может вернуться новый токен уже после выхода; changeRole должен его отозвать.
  const tokenOperation = ['/api/login', '/api/logout', '/api/access/switch', trainingPath].includes(path);
  if (!tokenOperation && token !== requestToken) throw Error('Сеанс завершён');
  if (!res.ok) {
    if (res.status === 401 && path !== '/api/login' && token === requestToken) endSession();
    const error = Error(d.error || 'Ошибка запроса');
    error.status = res.status;
    throw error;
  }
  return d;
}

// Отзыв конкретного токена, а не текущего: поздний ответ не должен завершать другой сеанс.
async function revokeToken(sessionToken) {
  if (!sessionToken) return;
  try {
    await fetch('/api/logout', {
      method: 'POST',
      headers: {Authorization: 'Bearer ' + sessionToken, 'Content-Type': 'application/json'},
      body: '{}',
      cache: 'no-store'
    });
  } catch { /* Сеанс уже очищен локально, сервер может быть недоступен. */ }
}

function resetPart5() {
  part5Sections = new Set();
  part5ViewState = {};
  part5Trail = [];
  part5Current = null;
  part5AsOf = null;
  part5SavedKey = undefined;
  dirtyCheck = null;
  $('part6Unread').textContent = '0';
  $('workspaceQuery').value = '';
  $('workspaceBreadcrumbs').replaceChildren();
}
function narrowRole7() {
  return !!dash?.part07 && (dash.control9_narrow || dash.finance11_narrow || dash.next12_narrow || ['applicant', 'cc', 'accountant', 'council', 'council_secretary', 'deputy_council', 'director'].includes(dash.role_id))
}
// Обновляем локальные напоминания только для текущего открытого кабинета.
let notificationTimer = null, notificationEpoch = 0;
const NOTIFICATION_INTERVAL = 60000;
function stopNotificationRefresh() {
  notificationEpoch++;
  if (notificationTimer !== null) clearTimeout(notificationTimer);
  notificationTimer = null;
}
function startNotificationRefresh() {
  stopNotificationRefresh();
  if (!token || !dash?.part06 || narrowRole7()) return;
  const epoch = notificationEpoch, session = token;
  const active = () => epoch === notificationEpoch && token === session && !!dash?.part06 && !narrowRole7();
  const schedule = () => {
    if (active()) notificationTimer = setTimeout(poll, NOTIFICATION_INTERVAL);
  };
  async function poll() {
    notificationTimer = null;
    if (!active()) return;
    try {
      // Не загружаем данные закрытой вкладки. Не меняем открытую форму.
      if (document.visibilityState !== 'hidden') {
        const d = await api('/api/notifications6');
        if (active() && Number.isSafeInteger(d?.unread) && d.unread >= 0)
          $('part6Unread').textContent = String(d.unread);
      }
    } catch { /* Сохраняем предыдущий счётчик; следующая попытка не раньше минуты. */ }
    finally { schedule(); }
  }
  schedule();
}

function part5Chrome(enabled) {
  window.GuildPageHelp?.setEnabled(enabled);
  document.body.classList.toggle('part05', typeof Workspace5 !== 'undefined' ? Workspace5.usesLightChrome(enabled, document.body.dataset.mode): !!enabled);
  for (const id of ['workspaceSearch', 'workspaceExit', 'activeRoleHeader', 'workspaceBreadcrumbs']) $(id).hidden = !enabled;
  $('part6NotificationButton').hidden = !(enabled && dash?.part06 && !narrowRole7());
  if (enabled) startNotificationRefresh(); else stopNotificationRefresh();
  $('workspaceQuery').placeholder = dash?.part06 ? 'Название или номер доступной записи': 'ИНН, договор, адрес или название';
  $('profileMenu').open = !enabled;
  if (enabled) {
    $('activeRoleHeader').textContent = dash?.role || '';
    $('profileSummary').setAttribute('aria-label', 'Профиль и рабочая роль: ' + (dash?.role || ''));
    $('profileAccount').textContent = trainingMode ? trainingDisplayLabel : (dash?.login || '');
  } else {
    $('activeRoleHeader').textContent = '';
    $('profileSummary').removeAttribute?.('aria-label');
    $('profileAccount').textContent = '';
  }
  applySidebarDensity(sidebarCollapsed);
}
function guardDirty(clear = true) {
  if (!dash?.part05 || !dirtyCheck) return true;
  try {
    if (dirtyCheck({clear}) === false) return false;
  } catch{
    return false;
  }
  if (clear) dirtyCheck = null;
  return true;
}
window.addEventListener('beforeunload', event => {
  if (dash?.part05 && dirtyCheck?.isDirty?.()) {
    event.preventDefault();
    event.returnValue = '';
  }
});
// Скрытый диалог также содержит данные, в том числе однократно показываемые пароли.
let dialogReturnFocus = null;
function finishDialog() {
  $('dialogContent').replaceChildren();
  const saved = dialogReturnFocus;
  dialogReturnFocus = null;
  if (saved?.session === token && saved.element?.isConnected && !saved.element.hidden)
    saved.element.focus?.();
}
function closeDialog() {
  if ($('dialog').open) $('dialog').close();
  finishDialog();
}

function clearProtectedDisplay() {
  dash = null;
  trainingDisplayLabel = '';
  schemas = [];
  activeReg = null;
  offset = 0;
  query = '';
  section = 'dashboard';
  frame = null;
  resetPart5();
  closeDialog();
  $('content').replaceChildren();
  $('nav').replaceChildren();
  $('roleLabel').textContent = '';
  $('userLabel').textContent = '';
  $('roleSwitchButton').hidden = true;
  $('pageTitle').textContent = 'Панель управления';
  $('notice').textContent = '';
  $('notice').hidden = true;
  clearTimeout(toastTimer);
  part5Chrome(false);
  closeSidebar();
}

function endSession() {
  token = '';
  clearProtectedDisplay();
  $('workspace').hidden = true;
  $('loginScreen').hidden = false;
  $('password').value = '';
  $('loginError').textContent = '';
  setPasswordVisible(false);
  if (trainingMode) refreshTrainingLogin();
  else $('login').focus();
}

function dialog(title, content) {
  let p = $('dialogContent');
  p.replaceChildren();
  let top = el('div', null, 'toolbar');
  const heading = el('h2', title), close = button('Закрыть', closeDialog);
  heading.id = 'dialogTitle';
  $('dialog').setAttribute('aria-labelledby', heading.id);
  append(top, heading, close);
  append(p, top, content);
  if (!$('dialog').open) {
    dialogReturnFocus = {session:token, element:document.activeElement};
    $('dialog').showModal();
    close.focus?.();
  }
}
// Единственное значение в localStorage — плотность меню; не токен, пользователь или карточки.
$('dialog').addEventListener?.('close', () => {
  if (!$('dialog').open) finishDialog();
});
const SIDEBAR_PREFERENCE = 'guild-sidebar-density';
function applySidebarDensity(collapsed, persist = false) {
  sidebarCollapsed = !!collapsed;
  $('workspace').classList?.toggle('sidebar-collapsed', sidebarCollapsed);
  const control = $('sidebarToggle'), text = sidebarCollapsed ? 'Развернуть меню': 'Свернуть меню';
  control.setAttribute('aria-expanded', String(!sidebarCollapsed));
  control.setAttribute('aria-label', text);
  control.title = text;
  const caption = control.querySelector?.('.design-collapse-label');
  if (caption) caption.textContent = text;
  if (sidebarCollapsed && dash?.part05) clearPart5MenuSearch();
  if (persist) try {
    localStorage.setItem(SIDEBAR_PREFERENCE, sidebarCollapsed ? 'collapsed': 'expanded')
  } catch{}
}
try {
  sidebarCollapsed = localStorage.getItem(SIDEBAR_PREFERENCE) === 'collapsed'
} catch{}
applySidebarDensity(sidebarCollapsed);
$('sidebarToggle').onclick = () => applySidebarDensity(!sidebarCollapsed, true);
function setPasswordVisible(visible) {
  let control = $('loginPasswordToggle');
  $('password').type = visible ? 'text': 'password';
  control.setAttribute('aria-pressed', String(visible));
  control.setAttribute('aria-label', visible ? 'Скрыть пароль': 'Показать пароль');
  control.title = visible ? 'Скрыть пароль': 'Показать пароль';
}
$('loginPasswordToggle').onclick = () => setPasswordVisible($('password').type === 'password');
$('loginForm').onsubmit = async e => {
  e.preventDefault();
  if (trainingMode || loginPending) return;
  loginPending = true;
  $('loginError').textContent = '';
  const submit = $('loginSubmit');
  submit.disabled = true;
  submit.textContent = 'Вход…';
  $('loginStatus').textContent = 'Проверка учётной записи';
  $('loginForm').setAttribute('aria-busy', 'true');
  try {
    token = (await api('/api/login', {login: $('login').value, password: $('password').value})).token;
    $('password').value = '';
    setPasswordVisible(false);
    dash = await api('/api/suite/dashboard');
    schemas = dash.part02 || dash.role_id === 'member' ? []: await api('/api/registries');
    $('loginScreen').hidden = true;
    $('workspace').hidden = false;
    $('roleLabel').textContent = dash.role;
    $('userLabel').textContent = dash.login;
    $('roleSwitchButton').hidden = !dash.part04;
    resetPart5();
    part5Chrome(!!dash.part05);
    if (dash.part05) {
      const keyToken = token;
      const key = await Workspace5.savedViewKey(dash.login);
      if (token !== keyToken) return;
      part5SavedKey = key;
    }
    buildNav();
    await show('dashboard')
  }
  catch (e) {
    if (token) {
      try {
        await api('/api/logout', {})
      } catch{}
    }
    endSession();
    $('loginError').textContent = e.message;
    $('password').focus()
  }
  finally {
    loginPending = false;
    submit.disabled = false;
    submit.textContent = 'Войти';
    $('loginStatus').textContent = '';
    $('loginForm').removeAttribute?.('aria-busy')
  }
};
$('logout').onclick = async () => {
  if (!guardDirty()) return;
  const oldToken = token;
  endSession();
  await revokeToken(oldToken);
};
if (document.body.dataset.mode === 'part05' && typeof Workspace5 !== 'undefined') $('menuToggle').replaceChildren(Workspace5.icon('menu'));
function closeProfile(focus = false) {
  if (dash?.part05 || document.body.dataset.mode === 'part05') {
    $('profileMenu').open = false;
    if (focus) $('profileSummary').focus()
  }
}
function setDrawer(open, focus = false) {
  const side = $('workspaceSidebar'), trigger = $('menuToggle');
  side.classList?.toggle('open', open);
  trigger.setAttribute('aria-expanded', String(open));
  trigger.setAttribute('aria-label', open ? 'Закрыть меню': 'Открыть меню');
  $('drawerBackdrop').hidden = !open;
  $('workspaceMain').inert = !!(open && dash?.part05 && window.matchMedia?.('(max-width: 700px)').matches);
  if (focus) trigger.focus();
}
function closeSidebar(focus = false) {
  setDrawer(false, focus);
  closeProfile();
}
$('menuToggle').onclick = () => {
  const open = !$('workspaceSidebar').classList?.contains?.('open');
  closeProfile();
  setDrawer(open);
  if (dash?.part05 && open) {
    const search = part5NavTools()?.children[0];
    (search || $('nav').querySelector('button'))?.focus();
  }
};
$('drawerClose').onclick = () => closeSidebar(true);
$('drawerBackdrop').onclick = () => closeSidebar(true);
$('workspaceSidebar').addEventListener('keydown', e => {
  if (!dash?.part05 || $('menuToggle').getAttribute?.('aria-expanded') !== 'true') return;
  if (e.key === 'Escape') {
    e.preventDefault();
    closeSidebar(true);
    return;
  }
  if (e.key === 'Tab' && window.matchMedia?.('(max-width: 700px)').matches) {
    const list = Array.from($('workspaceSidebar').querySelectorAll('button:not([disabled]), input:not([disabled])')).filter(b => b.getClientRects().length);
    const first = list[0], last = list.at( - 1);
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last?.focus()
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first?.focus()
    }
  }
});
window.addEventListener('resize', () => {
  if (!window.matchMedia?.('(max-width: 700px)').matches && $('menuToggle').getAttribute?.('aria-expanded') === 'true') closeSidebar()
});
$('profileMenu').addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('profileMenu').open && dash?.part05) {
    e.preventDefault();
    closeProfile(true)
  }
});
document.addEventListener?.('click', e => {
  if (dash?.part05 && $('profileMenu').open && !$('profileMenu').contains?.(e.target)) closeProfile()
});
$('workspaceExit').onclick = () => $('logout').click();
$('part6NotificationButton').onclick = () => {
  if (dash?.part06) show('notifications6').catch (e => notify(e.message, true));
};
$('workspaceSearch').onsubmit = e => {
  e.preventDefault();
  if (dash?.part05) show('search', {query: $('workspaceQuery').value.trim()}).catch (x => notify(x.message, true));
};
$('passwordButton').onclick = () => {
  if (trainingMode) return;
  closeProfile(true);
  let p = el('div'), old = input('password'), n = input('password'), n2 = input('password');
  old.autocomplete = 'current-password';
  n.autocomplete = n2.autocomplete = 'new-password';
  append(
    p,
    label('Действующий пароль', old),
    label('Новый пароль (12–128 символов)', n),
    label('Повтор нового пароля', n2),
    button(
      'Сохранить',
      async() => {
        if (n.value !== n2.value) return notify('Пароли не совпадают', true);
        if (!guardDirty(false)) return;
        try {
          const requestToken = token;
          await api('/api/suite/password', {old: old.value, new: n.value});
          if (token !== requestToken) return;
          endSession();
          notify('Пароль изменён. Войдите заново.')
        } catch (e) {
          notify(e.message, true)
        }
      },
      'primary'
    )
  );
  dialog('Изменение пароля', p)
};
const roleLabels = {president: 'Президент', uit: 'УИТ', apu: 'АПУ', kau: 'КАУ', member: 'Член'};
async function changeRole(role) {
  if (!guardDirty(false)) return;
  const oldToken = token;
  const result = await api('/api/access/switch', {role});
  return completeRoleChange(result, oldToken);
}
async function completeRoleChange(result, oldToken) {
  if (token !== oldToken) {
    if (result?.token && result.token !== token) await revokeToken(result.token);
    return;
  }
  if (!result?.token) throw Error('Не удалось сменить роль');

  const roleToken = result.token;
  token = roleToken;
  // Старый доступ уже прекращён на сервере; не показываем его экран даже на время загрузки.
  clearProtectedDisplay();
  trainingDisplayLabel = trainingMode ? (result.label || '') : '';
  $('content').append(el('p', 'Загрузка полномочий выбранной роли…', 'help'));
  try {
    const current = await api('/api/suite/dashboard');
    if (token !== roleToken) return;
    dash = current;
    $('roleLabel').textContent = dash.role;
    $('userLabel').textContent = trainingMode ? trainingDisplayLabel : dash.login;
    $('loginScreen').hidden = true;
    $('workspace').hidden = false;
    $('roleSwitchButton').hidden = !dash.part04;
    part5Chrome(!!dash.part05);
    if (dash.part05) {
      const key = await Workspace5.savedViewKey(dash.login);
      if (token !== roleToken) return;
      part5SavedKey = key;
    }
    buildNav();
    await show('dashboard');
    if (token === roleToken && dash) notify('Рабочая роль: ' + dash.role);
  } catch (error) {
    if (token === roleToken) {
      endSession();
      $(trainingMode ? 'trainingError' : 'loginError').textContent = 'Не удалось загрузить полномочия выбранной роли. Войдите заново.';
      await revokeToken(roleToken);
      throw error;
    }
    // Например, сервер уже сообщил 401 и api завершил этот сеанс.
  }
}
$('roleSwitchButton').onclick = async() => {
  if (trainingMode) return openTrainingSwitch();
  closeProfile(true);
  const requestToken = token;
  try {
    const me = await api('/api/access/me');
    if (token !== requestToken) return;
    const choices = Array.isArray(me.roles) ? me.roles: [];
    let p = el('div'),
      selection = select(choices.map(x => typeof x === 'string' ? [x, roleLabels[x] || x]: [x.id || x.role, x.name || roleLabels[x.role] || x.role]));
    selection.value = me.role || dash.role_id;
    let save = button(
      'Переключить',
      async() => {
        save.disabled = true;
        try {
          await changeRole(selection.value)
        } catch (e) {
          notify(e.message, true)
        } finally {
          save.disabled = false
        }
      },
      'primary'
    );
    append(p, el('p', 'Работайте только в выбранной роли. Доступ проверяется при каждом запросе.', 'help'), label('Действующая роль', selection), save);
    save.disabled = !choices.length;
    dialog('Смена рабочей роли', p)
  } catch (e) {
    notify(e.message, true)
  }
};

// Сервер включает этот интерфейс только в проверенном учебном запуске.
// Список содержит непрозрачные ID исходных персон, а не пароли или логины.
function fillTrainingChoices(control, choices) {
  control.replaceChildren();
  const placeholder = el('option', 'Выберите сотрудника');
  placeholder.value = '';
  placeholder.disabled = true;
  control.append(placeholder);
  const groups = new Map();
  for (const choice of choices) {
    if (!groups.has(choice.group)) {
      const group = el('optgroup');
      group.label = choice.group;
      groups.set(choice.group, group);
      control.append(group);
    }
    const option = el('option', choice.label);
    option.value = choice.id;
    groups.get(choice.group).append(option);
  }
  control.value = '';
}

async function refreshTrainingLogin() {
  const requestToken = token;
  const choice = $('trainingChoice'), submit = $('trainingSubmit');
  submit.disabled = true;
  fillTrainingChoices(choice, []);
  $('trainingError').textContent = '';
  $('trainingStatus').textContent = 'Загрузка учебных персон';
  try {
    const data = await api(trainingPath);
    if (token !== requestToken || token) return;
    const choices = Array.isArray(data.choices) ? data.choices : [];
    fillTrainingChoices(choice, choices);
    if (!choices.length) $('trainingError').textContent = 'Нет доступных учебных ролей.';
    else choice.focus();
  } catch (e) {
    if (token === requestToken && !token) $('trainingError').textContent = e.message;
  } finally {
    if (token === requestToken && !token) $('trainingStatus').textContent = '';
  }
}
async function changeTrainingRole(id) {
  if (!trainingMode || !id || trainingPending || !guardDirty(false)) return;
  const oldToken = token;
  trainingPending = true;
  try {
    const result = await api(trainingPath, {id});
    await completeRoleChange(result, oldToken);
  } finally {
    trainingPending = false;
  }
}
async function openTrainingSwitch() {
  closeProfile(true);
  if (!token || trainingPending) return;
  const requestToken = token;
  try {
    const data = await api(trainingPath);
    if (token !== requestToken) return;
    const body = el('div'), selection = el('select');
    fillTrainingChoices(selection, Array.isArray(data.choices) ? data.choices : []);
    const save = button('Переключить', async () => {
      if (token !== requestToken || !$('dialog').open || save.isConnected === false) return;
      save.disabled = true;
      try { await changeTrainingRole(selection.value); }
      catch (e) { if (token === requestToken) notify(e.message, true); }
      finally { save.disabled = !selection.value; }
    }, 'primary');
    save.disabled = true;
    selection.onchange = () => { save.disabled = !selection.value || trainingPending; };
    append(body, el('p', 'Войдите как другой учебный сотрудник. Прежний сеанс будет завершён.', 'help'),
      label('Учебная персона и роль', selection), save);
    dialog('Сменить роль', body);
    selection.focus();
  } catch (e) {
    if (token === requestToken) notify(e.message, true);
  }
}
if (trainingMode) {
  $('loginForm').hidden = true;
  $('trainingPickerForm').hidden = false;
  $('passwordButton').hidden = true;
  $('roleSwitchButton').textContent = 'Сменить роль';
  $('trainingChoice').onchange = () => {
    $('trainingSubmit').disabled = !$('trainingChoice').value || trainingPending;
  };
  $('trainingPickerForm').onsubmit = async e => {
    e.preventDefault();
    if (trainingPending || !$('trainingChoice').value) return;
    const submit = $('trainingSubmit');
    submit.disabled = true;
    $('trainingError').textContent = '';
    $('trainingStatus').textContent = 'Открываем рабочее пространство';
    try { await changeTrainingRole($('trainingChoice').value); }
    catch (error) { if (!token) $('trainingError').textContent = error.message; }
    finally {
      submit.disabled = !$('trainingChoice').value;
      $('trainingStatus').textContent = '';
    }
  };
  refreshTrainingLogin();
}
window.addEventListener('message', e => {
  if (e.origin !== location.origin || !frame || e.source !== frame.contentWindow || !token) return;
  if (e.data?.type === 'guild-module-ready') frame.contentWindow.postMessage({type: 'guild-session', token}, location.origin); else if (e.data?.type === 'guild-navigate' && dash.modules.some(m => m.id === e.data.module)) show('module:' + e.data.module).catch (e => notify(e.message, true))
});

// Справка работает только в авторизованном современном рабочем пространстве.
window.GuildPageHelp?.init({getContext: () => {
  if (!token || !dash?.part05 || !canOpenPart5Section(section)) return null;
  return {id: section, detail: part5Current?.options.initialId != null || Boolean(part5Current?.label)};
}});
