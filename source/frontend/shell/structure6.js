/* Приложение 5.1 ТЗ (стр. 24): функциональная оргсхема; не источник полномочий. */
(function() {
  'use strict';
  const h = (tag, text, cls) => {
    const a = document.createElement(tag);
    if (text != null) a.textContent = String(text);
    if (cls) a.className = cls;
    return a;
  };
  const nodes = Object.freeze({
    assembly: {title: 'Общее собрание членов Ассоциации', detail: 'Компетенция и решения в соответствии с Уставом'},
    president: {title: 'Президент', detail: 'Председатель Совета; представление кандидата ГД, стратегия и контроль'},
    council: {title: 'Совет', detail: 'Коллегиальные решения; заместитель председателя; секретариат'},
    gd: {title: 'Генеральный директор', detail: 'Исполнительный орган'},
    pControl: {title: 'Управленческий контроль', detail: 'Поручения Президента; сводки Совета, КК, ДК и ГД; вопросы на решение'},
    kk: {title: 'Контрольный комитет (КК)', detail: 'Самостоятельное принятие решений'},
    dk: {title: 'ДК', detail: 'Самостоятельное принятие решений'},
    committees: {title: 'Комитеты', detail: 'Направления Совета'},
    technical: {title: 'Технический комитет', detail: 'Методическая и техническая экспертиза'},
    inspection: {title: 'Общественная инспекция', detail: 'В рамках утверждённой компетенции'},
    deputies: {title: 'Первый заместитель ГД и заместители', detail: 'Руководители АПУ и КАУ, иные службы по структуре'},
    apu: {title: 'АПУ', detail: 'Административно-правовое управление; начальник — заместитель ГД'},
    kau: {title: 'КАУ', detail: 'Контрольно-аналитическое управление; начальник — заместитель ГД, руководители проектов'},
    uit: {title: 'ОИТО (УИТ)', detail: 'Отдел информационно-технического обеспечения; технические реестровые действия'},
    accounts: {title: 'Бухгалтерия', detail: 'Отдел бухгалтерского учёта и финансового анализа'},
    legal: {title: 'Юридический отдел', detail: 'Правовая экспертиза'},
    admin: {title: 'АХО', detail: 'Административно-хозяйственная работа'},
    secretariat: {title: 'Секретариаты', detail: 'Документооборот и организационное сопровождение'},
    sed: {title: 'Единая СЭД', detail: 'Карточки, поручения, акты и решения, права доступа, журнал и подтверждение исполнения'}
  });
  // Состояние учебного модуля зависит от включённых частей, а не от прав
  // текущей роли. Part11 не подразумевает Part10. Ни один маршрут не выдаёт права.
  const link = (section, roles) => ({section, roles});
  const stage = (part, status, detail, ...routes) => ({part, status, detail, routes});
  const shared = (sections, roles) => sections.map(section => link(section, roles));
  const councilRoles = ['president', 'council', 'council_secretary', 'deputy_council', 'director', 'uit'];
  const assemblyRoles = ['president', 'assembly_secretary', 'assembly_commission', 'member', 'director', 'uit'];
  const directorRoles = ['president', 'director', 'first_deputy', 'exec_secretary'];
  const committeeRoles = ['president', 'committee_chair', 'committee_expert'];
  const secretaries = ['president', 'council_secretary', 'assembly_secretary', 'exec_secretary'];
  const organs = ['governance12-meetings', 'governance12-records', 'governance12-decisions', 'governance12-calendar'];
  // Порядок: профильный раздел наиболее новой включённой части, затем
  // действительно относящийся к органу прежний раздел. Совмещённые реестры
  // открывают только разрешённую сервером область, без имитации отдельного кабинета.
  const features = {
    assembly: [stage('part12', 'implemented', 'Повестка, материалы, фиксация принятого решения и протокола.', ...shared(organs, assemblyRoles))],
    president: [
      stage('part12', 'implemented', 'Документально оформленные распоряжения и контроль исполнения.', link('governance12-orders', ['president', 'council_secretary'])),
      stage('part06', 'implemented', 'Учебные поручения и панель действий.', link('action6', ['president']), link('tasks6', ['president']))
    ],
    council: [
      stage('part12', 'implemented', 'Заседания и решения в пределах документированных полномочий.', ...shared(organs, councilRoles)),
      stage('part07', 'partial', 'Решения по делам членства; общий контур Совета — позже.', link('membership7', ['president', 'council', 'council_secretary', 'deputy_council']))
    ],
    gd: [
      stage('part12', 'implemented', 'Документы исполнительного органа и контроль поручений.', ...shared(['governance12-orders', 'governance12-execution', 'governance12-mandates'], directorRoles)),
      stage('part07', 'partial', 'Доступные учебные действия в делах членства.', link('membership7', ['president', 'director']))
    ],
    pControl: [
      // Предпочтителен сводный отчёт, а не мониторинг отдельного направления.
      stage('part12', 'implemented', 'Сводный отчёт и исполнение решений.', ...shared(['governance12-reports', 'governance12-execution'], ['president', 'director', 'first_deputy'])),
      stage('part06', 'partial', 'Учебный контроль поручений.', link('action6', ['president']), link('tasks6', ['president']))
    ],
    kk: [
      stage('part09', 'implemented', 'График, проверка, чек-листы, несоответствия, акты и запросы документов.',
        ...shared(['control9-inspections', 'control9-plans', 'control9-acts', 'control9-findings', 'control9-checklists', 'control9-profiles', 'control9-member-requests'])),
      stage('part07', 'partial', 'Заключение КК по делам членства; профильный контур контроля — позже.', link('membership7', ['president', 'cc']))
    ],
    dk: [stage('part10', 'implemented', 'Дисциплинарные дела, пакеты доказательств и принятые решения.', link('discipline10-cases'))],
    committees: [stage('part12', 'implemented', 'Учебные заявки, рекомендации и отчёты комитетов. Совмещённый реестр показывает лишь разрешённые службы.', ...shared(['governance12-services', 'governance12-services-overview'], committeeRoles))],
    technical: [stage('part12', 'implemented', 'Учебные рекомендации технического комитета. В совмещённом реестре отображаются только назначенные комитеты.', ...shared(['governance12-services', 'governance12-services-overview'], committeeRoles))],
    inspection: [stage('part12', 'partial', 'Учебные рекомендации комитета общественного контроля закупок; не отдельная внешняя инспекция и не акт КК. Совмещённый реестр ограничен назначениями.', ...shared(['governance12-services', 'governance12-services-overview'], committeeRoles))],
    deputies: [
      stage('part12', 'implemented', 'Документарная сверка первого заместителя ГД и сводки исполнительного органа.', ...shared(['governance12-reports', 'governance12-orders', 'governance12-execution'], directorRoles)),
      stage('part06', 'partial', 'Учебные направления АПУ и КАУ.', link('organizations', ['apu']), link('contracts', ['kau']))
    ],
    apu: [
      stage('part07', 'implemented', 'Организации и дела членства.', link('organizations'), link('membership7', ['apu', 'president'])),
      stage('part06', 'implemented', 'Карточки организаций.', link('organizations'))
    ],
    kau: [
      stage('part08', 'implemented', 'Портфель, объекты, риски и сигналы.', ...shared(['portfolio8-contracts', 'portfolio8-objects', 'portfolio8-parties', 'risks8', 'signals8'])),
      stage('part06', 'implemented', 'Договоры и объекты.', link('contracts'), link('objects'))
    ],
    uit: [
      stage('part13', 'implemented', 'Технические назначения и локальный обмен.', ...shared(['access', 'exchange13-sources', 'exchange13-runs'], ['uit', 'president'])),
      stage('part06', 'implemented', 'Сотрудники и доступы.', link('access', ['uit', 'president']))
    ],
    accounts: [
      stage('part11', 'implemented', 'Финансовый обзор, фонды, движения, сверка, взносы и исторические займы.',
        ...shared(['finance11-overview', 'finance11-obligations', 'finance11-vv', 'finance11-odo', 'finance11-movements', 'finance11-review', 'finance11-reconciliations', 'finance11-imports', 'finance11-acts', 'finance11-loans', 'finance11-security', 'finance11-member', 'finance11-case'])),
      stage('part07', 'partial', 'Финансовая сверка дела членства; самостоятельный контур финансов — позже.', link('membership7', ['accountant', 'president']))
    ],
    legal: [stage('part10', 'implemented', 'Юридические дела, действия и пакеты финансовых оснований.', ...shared(['legal10-cases', 'legal10-actions', 'legal10-finance-packets']))],
    admin: [stage('part12', 'implemented', 'Учебные хозяйственные заявки, назначения, отчёты и нагрузка; без внешних закупок.', ...shared(['governance12-services', 'governance12-services-overview'], ['president', 'aho_worker', 'aho_supervisor']))],
    secretariat: [
      stage('part12', 'implemented', 'Повестки, регистрация протоколов и документы исполнительного органа в назначенной сфере.',
        ...shared(['governance12-agendas', 'governance12-records', 'governance12-meetings'], ['president', 'assembly_secretary', 'council_secretary']),
        link('governance12-orders', secretaries)),
      stage('part06', 'partial', 'Документооборот и учебные поручения.', link('documents6', secretaries))
    ],
    sed: [
      stage('part13', 'implemented', 'Локальные документы, поручения и обмен; рабочая СЭД не затрагивается.', link('documents6'), link('tasks6'), link('exchange13-sources'), link('exchange13-runs')),
      stage('part06', 'implemented', 'Учебные документы, поручения и уведомления.', link('documents6'), link('tasks6'), link('notifications6'))
    ]
  };
  const direction = {
    assembly: ['assembly', 'member', 'assembly_commission'], president: ['president'],
    council: ['council', 'deputy_council'], gd: ['director'], kk: ['cc'], dk: ['dk', 'dk_participant'],
    committees: ['committee_expert', 'committee_chair'], deputies: ['first_deputy', 'agent_supervisor', 'guild_agent'],
    apu: ['apu'], kau: ['kau'], uit: ['uit'], accounts: ['accountant', 'finance_operator', 'finance_deputy', 'finance_chief'],
    legal: ['legal_counsel', 'legal_lead', 'legal_representative'], admin: ['aho_worker', 'aho_supervisor'],
    secretariat: ['council_secretary', 'assembly_secretary', 'exec_secretary']
  };
  const statusText = {implemented: 'Реализовано', partial: 'Частично', future: 'В разработке'};
  // Граф из приложения ТЗ; позиции и маршруты хранятся в координатах схемы, не экрана.
  const W = 1440, H = 884;
  const boxes = {
    assembly: [545, 18, 350, 68],
    president: [40, 140, 250, 72],
    council: [450, 140, 256, 72],
    gd: [998, 140, 256, 72],
    pControl: [40, 285, 250, 82],
    kk: [350, 285, 190, 72],
    dk: [600, 285, 212, 72],
    committees: [350, 400, 190, 72],
    technical: [600, 400, 212, 72],
    inspection: [350, 515, 190, 72],
    deputies: [998, 285, 256, 82],
    apu: [884, 422, 210, 65],
    kau: [1160, 422, 226, 65],
    uit: [884, 520, 210, 65],
    accounts: [1160, 520, 226, 65],
    legal: [884, 618, 210, 65],
    admin: [1160, 618, 226, 65],
    secretariat: [884, 716, 210, 65],
    sed: [520, 792, 350, 70]
  };
  const labels = {
    kk: ['Контрольный', 'комитет (КК)'],
    uit: ['ОИТО (УИТ)'],
    assembly: ['Общее собрание', 'членов Ассоциации'],
    gd: ['Генеральный директор'],
    pControl: ['Управленческий', 'контроль'],
    technical: ['Технический', 'комитет'],
    inspection: ['Общественная', 'инспекция'],
    deputies: ['Первый заместитель ГД', 'и заместители'],
    legal: ['Юридический отдел']
  };
  const port = (key, side) => {
    const [x, y, w, h] = boxes[key];
    return side === 'top' ? [x + w / 2, y]: side === 'bottom' ? [x + w / 2, y + h]: side === 'left' ? [x, y + h / 2]: [x + w, y + h / 2];
  };
  const route = [];
  function edge(from, to, points, kind = 'functional', both = false) {
    route.push({from, to, points, kind, both});
  }
  for (const key of ['president', 'council']) {
    const a = port('assembly', 'bottom'), b = port(key, 'top');
    edge('assembly', key, [a, [a[0], 110], [b[0], 110], b]);
  }
  edge('president', 'gd', [port('president', 'top'), [165, 102], [1126, 102], port('gd', 'top')], 'nomination');
  edge('council', 'gd', [port('council', 'right'), [860, 176], port('gd', 'left')], 'appointment');
  edge('gd', 'council', [port('gd', 'top'), [1126, 124], [578, 124], port('council', 'top')], 'accountability');
  edge('president', 'council', [port('president', 'right'), port('council', 'left')], 'functional');
  edge('president', 'pControl', [port('president', 'bottom'), port('pControl', 'top')]);
  for (const key of ['kk', 'dk', 'committees', 'technical', 'inspection']) {
    const a = port('council', 'bottom'), b = port(key, boxes[key][0] < 560 ? 'right': 'left');
    edge('council', key, [a, [a[0], b[1]], b]);
  }
  edge('gd', 'deputies', [port('gd', 'bottom'), port('deputies', 'top')], 'operational');
  for (const key of ['apu', 'kau', 'uit', 'accounts', 'legal', 'admin', 'secretariat']) {
    const a = port('deputies', 'bottom'), b = port(key, boxes[key][0] < 1100 ? 'right': 'left');
    edge('deputies', key, [a, [a[0], b[1]], b], 'operational');
  }
  edge('pControl', 'sed', [port('pControl', 'bottom'), [165, 827], port('sed', 'left')], 'functional', true);
  edge('council', 'sed', [port('council', 'left'), [320, 176], [320, 750], [695, 750], port('sed', 'top')], 'functional', true);
  edge('deputies', 'sed', [port('deputies', 'right'), [1410, 326], [1410, 827], port('sed', 'right')], 'functional', true);
  function pathData(points) {
    const p = points.filter((v, i) => !i || v[0] !== points[i - 1][0] || v[1] !== points[i - 1][1]);
    let out = 'M ' + p[0].join(' ');
    for (let i = 1; i < p.length - 1; i++) {
      const a = p[i - 1], b = p[i], c = p[i + 1], ab = Math.hypot(b[0] - a[0], b[1] - a[1]), bc = Math.hypot(c[0] - b[0], c[1] - b[1]);
      const radius = Math.min(10, ab / 2, bc / 2);
      const before = b.map((v, j) => v + (a[j] - v) * radius / ab), after = b.map((v, j) => v + (c[j] - v) * radius / bc);
      out += ' L ' + before.join(' ') + ' Q ' + b.join(' ') + ' ' + after.join(' ');
    }
    return out + ' L ' + p.at( -1).join(' ');
  }
  const S = (tag, attrs = {}, text) => {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text != null) e.textContent = text;
    return e;
  };
  let diagramCounter = 0;
  function render(root, {role, mode = {part06: true}, allowedSections, navigate, isActive = () => true, canNavigate = () => true}) {
    const allowed = new Set(allowedSections || []);
    const activeStages = key => (features[key] || []).filter(stage => mode[stage.part] === true);
    const visibleNode = key => {
      const n = nodes[key], first = activeStages(key)[0];
      return {...n, status: first?.status || 'future', detail: n.detail + (first ? ' · ' + first.detail : '')};
    };
    const current = Object.keys(nodes).find(k => direction[k]?.includes(role)) || 'assembly';
    const isCurrent = key => direction[key]?.includes(role) === true;
    const target = key => {
      if (!isActive() || typeof navigate !== 'function') return null;
      const candidates = activeStages(key).flatMap(stage => stage.routes);
      return candidates.find(x => allowed.has(x.section) && (!x.roles || x.roles.includes(role)) && canNavigate(x.section))?.section || null;
    };
    const open = key => {
      if (!root.isConnected || selected !== key) return;
      const section = target(key);
      if (section) navigate(section, undefined, undefined, 'all');
    };
    const activate = key => {
      if (!isActive() || !root.isConnected) return;
      select(key);
      open(key);
    };
    let selected = current, scale = 1, cx = W / 2, cy = H / 2;
    const block = h('details', null, 'w5-panel structure6');
    block.open = true;
    const summary = h('summary', null, 'structure6-summary');
    summary.append(h('h2', 'Организационная структура'), h('span', 'Приложение 5.1 · стр. 24 ТЗ', 'structure6-source'));
    block.append(summary, h(
      'p',
      'Проект структуры. Стрелки различают представление, назначение, подотчётность, функциональные связи и оперативное руководство, но не передают юридическую компетенцию.',
      'structure6-intro'
    ));
    const toolbar = h('div', null, 'structure6-toolbar'), zoomText = h('output', '100%', 'structure6-zoom');
    zoomText.setAttribute('aria-live', 'polite');
    const tool = (id, title, fn) => {
      const b = h('button', title, 'structure6-tool');
      b.type = 'button';
      b.setAttribute('data-structure-tool', id);
      b.addEventListener('click', fn);
      return b;
    };
    function redraw() {
      const w = W / scale, h = H / scale;
      cx = Math.max(w / 2, Math.min(W - w / 2, cx));
      cy = Math.max(h / 2, Math.min(H - h / 2, cy));
      svg.setAttribute('viewBox', [cx - w / 2, cy - h / 2, w, h].join(' '));
      svg.setAttribute('data-zoomed', String(scale > 1));
      zoomText.textContent = Math.round(scale * 100) + '%';
    }
    function zoom(mult) {
      if (scale === 1 && mult > 1) {
        const [x, y, w, h] = boxes[selected];
        cx = x + w / 2;
        cy = y + h / 2;
      }
      scale = Math.max(1, Math.min(4, scale * mult));
      redraw();
    }
    function pan(dx, dy) {
      cx += dx * W / scale;
      cy += dy * H / scale;
      redraw();
    }
    function fit() {
      scale = 1;
      cx = W / 2;
      cy = H / 2;
      redraw();
    }
    toolbar.append(
      tool('zoom-out', 'Уменьшить', () => zoom(1 / 1.35)),
      zoomText,
      tool('zoom-in', 'Увеличить', () => zoom(1.35)),
      tool('fit', 'Вместить', fit),
      tool('reset', 'Сброс', () => {
        fit();
        select(current);
      }),
      tool('pan-left', 'Влево', () => pan( -.15, 0)),
      tool('pan-right', 'Вправо', () => pan(.15, 0)),
      tool('pan-up', 'Вверх', () => pan(0, -.15)),
      tool('pan-down', 'Вниз', () => pan(0, .15))
    );
    block.append(toolbar);
    const frame = h('div', null, 'structure6-frame'),
      svg = S('svg', {
        'data-structure-diagram': 'true',
        role: 'group',
        'aria-label': 'Организационная структура. Нажмите на доступный узел для перехода или на закрытый для сведений.',
        'preserveAspectRatio': 'xMidYMid meet',
        tabindex: '0'
      });
    const uid = 's6-' + (++diagramCounter), defs = S('defs');
    for (const kind of ['functional', 'operational', 'appointment', 'nomination', 'accountability', 'selected']) {
      const m = S('marker', {
        id: uid + '-' + kind,
        viewBox: '0 0 10 10',
        refX: '9',
        refY: '5',
        markerWidth: '6',
        markerHeight: '6',
        orient: 'auto-start-reverse'
      });
      m.append(S('path', {d: 'M 0 0 L 10 5 L 0 10 z', class: 'structure6-arrow ' + kind}));
      defs.append(m);
    }
    svg.append(defs);
    const edgeEls = route.map(r => {
      const p = S('path', {
        'data-edge': r.from + '-' + r.to,
        'data-kind': r.kind,
        d: pathData(r.points),
        'marker-end': 'url(#' + uid + '-' + r.kind + ')',
        class: 'structure6-edge ' + r.kind
      });
      if (r.both) p.setAttribute('marker-start', 'url(#' + uid + '-' + r.kind + ')');
      svg.append(p);
      return [r, p];
    });
    const nodeEls = {};
    for (const key of Object.keys(nodes)) {
      const n = visibleNode(key);
      const [x, y, w, height] = boxes[key];
      const g = S('g', {
        'data-node': key,
        tabindex: '0',
        role: 'button',
        'data-status': n.status,
        'data-can-open': String(!!target(key)),
        'aria-label': n.title + ', ' + statusText[n.status] + (target(key) ? ', открыть доступный раздел' : ', переход недоступен') + (isCurrent(key) ? ', ваше направление': '')
      });
      if (isCurrent(key)) g.setAttribute('data-current', 'true');
      g.append(S('rect', {x, y, width: w, height, rx: 9, class: 'structure6-box'}));
      const lines = labels[key] || [n.title];
      const baseline = y + height / 2 - (lines.length - 1) * 10 - 8;
      for (let i = 0; i < lines.length; i++) g.append(S('text', {x: x + w / 2, y: baseline + 6 + i * 20, 'text-anchor': 'middle', class: 'structure6-label'}, lines[i]));
      g.append(S(
        'text',
        {x: x + w / 2, y: y + height - 10, 'text-anchor': 'middle', class: 'structure6-subtitle'},
        n.status === 'future' ? 'В разработке' : (n.status === 'partial' ? 'Частично' : 'Готово') + (target(key) ? ' · открыть' : ' · закрыто')
      ));
      g.addEventListener('click', () => activate(key));
      g.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          activate(key);
        }
      });
      g.addEventListener('focus', () => {
        const [x, y, w, h] = boxes[key];
        if (scale > 1) {
          cx = x + w / 2;
          cy = y + h / 2;
          redraw();
        }
      });
      nodeEls[key] = g;
      svg.append(g);
    }
    const detail = h('section', null, 'structure6-selection');
    detail.setAttribute('aria-live', 'polite');
    function select(key) {
      selected = key;
      for (const [k, g] of Object.entries(nodeEls)) {
        g.setAttribute('data-selected', String(k === selected));
        g.setAttribute('aria-pressed', String(k === selected));
      }
      for (const [r, p] of edgeEls) {
        const hi = r.from === key || r.to === key;
        p.setAttribute('data-highlight', String(hi));
        const m = 'url(#' + uid + '-' + (hi ? 'selected': r.kind) + ')';
        p.setAttribute('marker-end', m);
        if (r.both) p.setAttribute('marker-start', m);
      }
      const n = visibleNode(key);
      detail.replaceChildren(h('strong', n.title), h('p', n.detail));
      if (isCurrent(key)) detail.append(h('p', 'Ваше направление', 'structure6-status'));
      const label = n.status === 'implemented' ? 'Реализовано в учебном режиме.' : n.status === 'partial' ? 'Частично реализовано в учебном режиме.' : 'В разработке в выбранной версии.';
      detail.append(h('p', label, 'structure6-status'));
      if (target(key)) {
        const b = h('button', 'Открыть доступный раздел', 'structure6-open');
        b.type = 'button';
        b.setAttribute('data-structure-action', 'open');
        b.addEventListener('click', () => {
          if (b.isConnected) open(key);
        });
        detail.append(b);
      } else detail.append(h('p', 'Переход из текущей роли недоступен.', 'structure6-future'));
    }
    svg.addEventListener('keydown', e => {
      if (e.target && e.target !== svg) return;
      const directions = {ArrowLeft: [ -.12, 0], ArrowRight: [.12, 0], ArrowUp: [0, -.12], ArrowDown: [0, .12]};
      if (directions[e.key]) {
        e.preventDefault();
        pan(...directions[e.key]);
      } else if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        zoom(1.35);
      } else if (e.key === '-') {
        e.preventDefault();
        zoom(1 / 1.35);
      } else if (e.key === 'Home') {
        e.preventDefault();
        fit();
      }
    });
    let drag = null;
    svg.addEventListener('pointerdown', e => {
      if (scale <= 1 || e.button !== 0 || e.target?.closest?.('[data-node]')) return;
      drag = {x: e.clientX, y: e.clientY, id: e.pointerId};
      svg.setPointerCapture?.(e.pointerId);
    });
    svg.addEventListener('pointermove', e => {
      if (!drag || drag.id !== e.pointerId) return;
      const r = svg.getBoundingClientRect(), unit = Math.max(W / scale / r.width, H / scale / r.height);
      cx -= (e.clientX - drag.x) * unit;
      cy -= (e.clientY - drag.y) * unit;
      drag.x = e.clientX;
      drag.y = e.clientY;
      redraw();
    });
    for (const evt of ['pointerup', 'pointercancel', 'lostpointercapture']) svg.addEventListener(evt, () => {
      drag = null;
    });
    frame.append(svg);
    block.append(frame, detail);
    const legend = h('div', null, 'structure6-legend');
    legend.append(
      h('span', 'Оперативное руководство', 'structure6-key-op'),
      h('span', 'Функциональные связи', 'structure6-key-fn'),
      h('span', 'Назначение', 'structure6-key-ap'),
      h('span', 'Представление кандидата', 'structure6-key-no'),
      h('span', 'Подотчётность', 'structure6-key-ac')
    );
    block.append(legend);
    const alternatives = h('details', null, 'structure6-alternative');
    alternatives.open = !!window.matchMedia?.('(max-width: 700px)').matches;
    alternatives.append(h('summary', 'Список органов и связей (текстовая схема)'));
    const list = h('ul', null, 'structure6-relations');
    list.setAttribute('data-structure-relations', 'true');
    for (const e of route) {
      const li = h('li', null);
      li.append(h('strong', nodes[e.from].title), h('span', (e.both ? ' — взаимная функциональная связь с ': e.kind === 'operational' ? ' — оперативное руководство: ': e.kind === 'appointment' ? ' — назначение: ': e.kind === 'nomination' ? ' — представление кандидата: ': e.kind === 'accountability' ? ' — подотчётность: ': ' — функциональная связь: ') + nodes[e.to].title));
      list.append(li);
    }
    alternatives.append(list);
    block.append(alternatives, h(
      'p',
      'КК и ДК сохраняют самостоятельное принятие решений; ГД обеспечивает организационные условия, не заменяя их решения. Заместитель председателя Совета не управляет аппаратом вместо ГД. Схема не выдаёт права доступа.',
      'structure6-footnote'
    ));
    root.replaceChildren(block);
    redraw();
    select(current);
  }
  window.Structure6 = Object.freeze({render});
})();
