/* Публичные датированные справочные сведения внутри авторизованного кабинета, отдельно от рабочих данных. */
(() => {
  'use strict';
  const BASE = '/api/reference13',
    label = 'Официальный источник · справочно',
    notice = 'Датированный публичный снимок, не рабочие сведения и не текущий банковский остаток.';
  const h = (tag, text = '', cls = '') => {
    let n = document.createElement(tag);
    if (text) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  };
  const button = (txt, fn) => {
    let b = h('button', txt, 'ref13-btn');
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const names = {
    members_reported: 'Члены по данным сайта',
    nrs_specialists_reported: 'Специалисты НРС по данным сайта',
    kf_vv_reported_size: 'Опубликованный размер КФ ВВ',
    kf_odo_reported_size: 'Опубликованный размер КФ ОДО'
  },
    categories = {
      about: 'Об Ассоциации',
      documents: 'Документы',
      governance: 'Органы управления',
      control: 'Контроль',
      finance: 'Финансы',
      membership: 'Членство',
      registry: 'Реестр',
      disciplinary: 'Дисциплина',
      news_and_feedback: 'Информация'
    },
    states = {
      verified_link_metadata_only: 'Проверена ссылка, не содержимое',
      previously_verified_document: 'Документ ранее проверен, редакция требует сверки',
      historical_reference_current_status_unknown: 'Историческая запись, текущий статус неизвестен',
      verified_local_snapshot: 'Целостность локального снимка подтверждена',
      integrity_verified: 'Целостность подтверждена',
      current_status_unknown: 'Текущий статус неизвестен',
      not_live: 'Публичный датированный снимок',
      integrity_verified_not_exhaustive_privacy_review: 'Целостность файла проверена; не исчерпывающая проверка приватности'
    };
  const show = x => x == null || x === '' ? 'Не установлено': String(x);
  function source(url, text = 'Открыть первоисточник') {
    try {
      const p = new URL(url);
      if (p.protocol !== 'https:' || !['gilds.ru', 'www.gilds.ru', 'reestr.nostroy.ru'].includes(p.host) || p.username || p.password) throw Error();
      const a = h('a', text, 'ref13-link');
      a.href = p.href;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      return a;
    } catch (_) {
      return h('span', 'Ссылка недоступна', 'ref13-muted');
    }
  }
  function headline(node, title, desc = notice) {
    node.append(h('p', label, 'ref13-label'), h('h2', title, 'ref13-title'), h('p', desc, 'ref13-muted'));
  }
  function metricGrid(items) {
    const g = h('div', '', 'ref13-metrics');
    for (const m of items || []) {
      const c = h('section', '', 'ref13-metric');
      let v = m.value_minor != null ? new Intl.NumberFormat('ru-RU', {style: 'currency', currency: 'RUB'}).format(m.value_minor / 100): new Intl.NumberFormat('ru-RU').format(m.value);
      c.append(h('h3', names[m.metric] || 'Публичный показатель'), h('strong', v), h('p', 'На ' + show(m.as_of)), h('p', m.interpretation || notice, 'ref13-muted'), source(m.source_url));
      g.append(c);
    }
    return g;
  }
  const stamps = new WeakMap();
  function session(root, o) {
    const id = {};
    stamps.set(root, id);
    return () => stamps.get(root) === id && root.isConnected !== false && (!o.isActive || o.isActive());
  }
  async function dashboard(root, o) {
    const active = session(root, o);
    try {
      if (!active()) return;
      // Рабочая панель уже получает разрешённый справочный срез от analytics.
      // Отдельные вызовы без этого среза по-прежнему запрашивают summary.
      const d = o.summary?.data_kind === 'official_public_reference' && Array.isArray(o.summary.metrics)
        ? o.summary : await o.api(BASE + '/summary');
      if (!active() || !d.metrics?.length) return;
      const s = h('section', '', 'ref13-panel');
      headline(s, 'Публичные показатели Ассоциации');
      s.append(metricGrid(d.metrics));
      root.replaceChildren(s);
    } catch (_) {
      if (active()) root.replaceChildren(h('p', 'Справочные данные недоступны', 'ref13-muted'));
    }
  }
  async function render(root, o) {
    const active = session(root, o);
    let generation = 0;
    const section = o.section.replace('reference13-', '');
    const p = h('section', '', 'ref13-panel');
    root.replaceChildren(p);
    const title = {
      summary: 'Публичные показатели Ассоциации',
      documents: 'Официальные документы',
      organizations: 'Исторический справочник организаций',
      sources: 'Состояние справочного пакета'
    }[section];
    headline(
      p,
      title || 'Справочные сведения',
      section === 'organizations' ? 'Исторические записи плана проверок 2026 года. Текущий статус членства неизвестен. Не рабочий реестр.': notice
    );
    const content = h('div');
    p.append(content);
    let filter = '', category = '', year = '', offset = 0;
    function fail() {
      if (active()) content.replaceChildren(h('p', 'Справочные сведения недоступны или назначение изменилось.', 'ref13-muted'));
    }
    async function download(id, file, detailGen) {
      if (!o.token || !active()) return;
      try {
        const r = await fetch(BASE + '/documents/' + encodeURIComponent(id) + '/file', {headers: {Authorization: 'Bearer ' + o.token}, cache: 'no-store', credentials: 'same-origin'});
        if (!r.ok) throw Error();
        const blob = await r.blob();
        if (!active() || generation !== detailGen) return;
        let url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = file.filename;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (_) {
        if (active() && generation === detailGen) content.append(h('p', 'PDF недоступен.', 'ref13-muted'));
      }
    }
    async function detail(id) {
      const gen = ++generation;
      try {
        const d = await o.api(BASE + '/' + section + '/' + encodeURIComponent(id));
        if (!active() || gen !== generation) return;
        o.onNavigate?.(undefined, d.legal_entity_name || d.title || 'Справочная запись');
        content.replaceChildren(button('Назад к списку', list), h('h3', d.legal_entity_name || d.title));
        const rows = section === 'organizations' ? [
          ['ИНН', d.inn],
          ['В источнике', d.inn_as_displayed],
          ['Дата документа', d.source_document_date],
          ['Версия', d.source_version],
          ['Строка источника', d.source_row_number],
          ['Текущий статус членства', 'Неизвестен'],
          ['Проверка', states[d.verification_state]]
        ]: [
          ['Категория', categories[d.category]],
          ['Дата документа', d.document_date],
          ['Дата публикации', d.publication_date],
          ['Отчётный период', d.reporting_period],
          ['Редакция', d.version],
          ['Проверка', states[d.verification_state] || d.verification_state]
        ];
        rows.push(['Дата наблюдения', d.observed_on]);
        const dl = h('dl', '', 'ref13-details');
        for (const [k, v] of rows) dl.append(h('dt', k), h('dd', show(v)));
        content.append(dl, source(d.source_url));
        if (section === 'organizations') content.append(source(d.registry_url, 'Официальный переход к полному реестру'));
        if (d.local_file && o.token) content.append(button('Скачать проверенный по SHA PDF (справочно)', () => download(id, d.local_file, gen)));
      } catch (_) {
        if (gen === generation) fail();
      }
    }
    async function list() {
      const gen = ++generation;
      try {
        const query = new URLSearchParams({q: filter, category, year, offset: String(offset), limit: '20'});
        const d = await o.api(BASE + '/' + section + '?' + query);
        if (!active() || gen !== generation) return;
        o.onNavigate?.(undefined, '');
        content.replaceChildren();
        if (!d.items?.length) {
          content.append(h('p', 'Нет доступных записей по запросу.'));
          return;
        }
        content.append(h('p', 'Записей в доступной выборке: ' + show(d.total), 'ref13-muted'));
        const table = h('table', '', 'ref13-table'), head = h('thead'), hr = h('tr');
        for (const name of section === 'organizations' ? ['Организация', 'ИНН', 'Документ', 'Статус']: ['Название', 'Раздел', 'Дата / период', 'Проверка']) {
          const th = h('th', name);
          th.setAttribute('scope', 'col');
          hr.append(th);
        }
        head.append(hr);
        table.append(head);
        const tbody = h('tbody');
        for (const x of d.items) {
          const tr = h('tr'), td = h('td');
          td.append(button(x.legal_entity_name || x.title, () => detail(x.id)));
          tr.append(td);
          for (const value of section === 'organizations' ? [x.inn, x.source_document_date, 'Неизвестен']: [categories[x.category], x.document_date || x.reporting_period, states[x.verification_state] || x.verification_state]) tr.append(h('td', show(value)));
          tbody.append(tr);
        }
        table.append(tbody);
        const wrap = h('div', '', 'ref13-scroll');
        wrap.append(table);
        content.append(wrap);
        if (offset > 0) content.append(button('Предыдущие', () => {
          offset = Math.max(0, offset - 20);
          return list();
        }));
        if (d.next_offset != null) content.append(button('Следующие', () => {
          offset = d.next_offset;
          return list();
        }));
      } catch (_) {
        if (gen === generation) fail();
      }
    }
    try {
      if (section === 'summary') {
        const d = await o.api(BASE + '/summary');
        if (active()) content.append(metricGrid(d.metrics));
        return;
      }
      if (section === 'sources') {
        const d = await o.api(BASE + '/sources');
        if (!active()) return;
        content.append(
          h('h3', states[d.state] || show(d.state)),
          h('p', 'Последнее наблюдение: ' + show(d.last_success_observed_on)),
          h('p', 'Проверенных файлов: ' + show(d.files_verified)),
          h('p', 'Автоматической сетевой синхронизации нет.')
        );
        for (const x of d.items || []) content.append(h('p', x.key + ': ' + (states[x.state] || show(x.state))));
        return;
      }
      const f = h('form', '', 'ref13-filters'), input = h('input');
      input.type = 'search';
      input.placeholder = section === 'organizations' ? 'Название или ИНН': 'Название или редакция';
      input.setAttribute('aria-label', 'Поиск по справочнику');
      f.append(input);
      let sel, yr;
      if (section === 'documents') {
        sel = h('select');
        sel.setAttribute('aria-label', 'Категория');
        for (const [k, v] of [['', 'Все разрешённые категории'], ...Object.entries(categories)]) {
          const opt = h('option', v);
          opt.value = k;
          sel.append(opt);
        }
        yr = h('input');
        yr.type = 'number';
        yr.min = '1900';
        yr.max = '2100';
        yr.placeholder = 'Год';
        yr.setAttribute('aria-label', 'Год документа или отчёта');
        f.append(sel, yr);
      }
      const submit = h('button', 'Найти', 'ref13-btn');
      submit.type = 'submit';
      f.append(submit);
      f.addEventListener('submit', e => {
        e.preventDefault();
        filter = input.value;
        category = sel?.value || '';
        year = yr?.value || '';
        offset = 0;
        return list();
      });
      p.append(f, content);
      // Глобальный поиск передаёт только непрозрачный ID локального снимка.
      // Доступность записи проверяется тем же detail GET, что обычный список.
      const linked=typeof o.initialFilter === 'string' && /^ref:[A-Za-z0-9_-]{1,100}$/.test(o.initialFilter);
      if (linked) await detail(o.initialFilter.slice(4)); else await list();
    } catch (_) {
      fail();
    }
  }
  window.Reference13UI = Object.freeze({render, dashboard});
})();
