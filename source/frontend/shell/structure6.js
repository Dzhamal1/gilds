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
    assembly: {
      title: 'Общее собрание членов Ассоциации',
      detail: 'Компетенция и решения в соответствии с Уставом',
      role: 'member',
      future: true
    },
    president: {
      title: 'Президент',
      detail: 'Председатель Совета; представление кандидата ГД, стратегия и контроль',
      role: 'president',
      section: 'action6'
    },
    council: {title: 'Совет', detail: 'Коллегиальные решения; заместитель председателя; секретариат', future: true},
    gd: {title: 'Генеральный директор', detail: 'Исполнительный орган', future: true},
    pControl: {
      title: 'Управленческий контроль',
      detail: 'Поручения Президента; сводки Совета, КК, ДК и ГД; вопросы на решение'
    },
    kk: {title: 'Контрольный комитет (КК)', detail: 'Самостоятельное принятие решений', future: true},
    dk: {title: 'ДК', detail: 'Самостоятельное принятие решений', future: true},
    committees: {title: 'Комитеты', detail: 'Направления Совета', future: true},
    technical: {title: 'Технический комитет', detail: 'Методическая и техническая экспертиза', future: true},
    inspection: {title: 'Общественная инспекция', detail: 'В рамках утверждённой компетенции', future: true},
    deputies: {
      title: 'Первый заместитель ГД и заместители',
      detail: 'Руководители АПУ и КАУ, иные службы по структуре',
      future: true
    },
    apu: {
      title: 'АПУ',
      detail: 'Административно-правовое управление; начальник — заместитель ГД',
      role: 'apu',
      section: 'organizations'
    },
    kau: {
      title: 'КАУ',
      detail: 'Контрольно-аналитическое управление; начальник — заместитель ГД, руководители проектов',
      role: 'kau',
      section: 'contracts'
    },
    uit: {
      title: 'ОИТО (УИТ)',
      detail: 'Отдел информационно-технического обеспечения; технические реестровые действия',
      role: 'uit',
      section: 'access'
    },
    accounts: {title: 'Бухгалтерия', detail: 'Отдел бухгалтерского учёта и финансового анализа', future: true},
    legal: {title: 'Юридический отдел', detail: 'Правовая экспертиза', future: true},
    admin: {title: 'АХО', detail: 'Административно-хозяйственная работа', future: true},
    secretariat: {title: 'Секретариаты', detail: 'Документооборот и организационное сопровождение', future: true},
    sed: {
      title: 'Единая СЭД',
      detail: 'Карточки, поручения, акты и решения, права доступа, журнал и подтверждение исполнения',
      section: 'documents6'
    }
  });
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
  function render(root, {role, allowedSections, navigate}) {
    const allowed = allowedSections instanceof Set ? allowedSections: new Set(allowedSections || []);
    const baseNodes = nodes, membershipRoles = {kk: 'cc', accounts: 'accountant', council: 'council'};
    const visibleNode = key => {
      const n = baseNodes[key];
      return allowed.has('membership7') && membershipRoles[key] ? {
        ...n,
        role: membershipRoles[key],
        section: 'membership7',
        future: false,
        detail: n.detail + ' · Учебная компетенция ограничена делами членства; полный модуль позднее.'
      }: n;
    };
    const can = key => {
      const n = visibleNode(key);
      return !!n.section && allowed.has(n.section) && (key === 'sed' || role === 'president' || role === n.role) && typeof navigate === 'function';
    };
    const current = Object.keys(nodes).find(k => visibleNode(k).role === role) || 'assembly';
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
        'aria-label': 'Организационная структура. Выберите узел для сведений и разрешённого перехода.',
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
        'aria-label': n.title + (n.future ? ', функции в разработке': '') + (n.role === role ? ', ваше направление': '')
      });
      if (n.role === role) g.setAttribute('data-current', 'true');
      g.append(S('rect', {x, y, width: w, height, rx: 9, class: 'structure6-box'}));
      const lines = labels[key] || [n.title];
      const baseline = y + height / 2 - (lines.length - 1) * 11 - (n.future || n.role === role ? 8: 0);
      for (let i = 0; i < lines.length; i++) g.append(S('text', {x: x + w / 2, y: baseline + 6 + i * 22, 'text-anchor': 'middle', class: 'structure6-label'}, lines[i]));
      if (n.future || n.role === role) g.append(S(
        'text',
        {x: x + w / 2, y: y + height - 10, 'text-anchor': 'middle', class: 'structure6-subtitle'},
        n.role === role ? (n.future ? 'Ваше направление · в разработке': 'Ваше направление'): 'В разработке'
      ));
      g.addEventListener('click', () => select(key));
      g.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          select(key);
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
      if (n.role === role) detail.append(h('p', 'Ваше направление', 'structure6-status'));
      if (n.future) detail.append(h('p', 'Функции в разработке. Переход не предусмотрен.', 'structure6-future'));
      if (can(key)) {
        const b = h('button', 'Открыть доступный раздел', 'structure6-open');
        b.type = 'button';
        b.setAttribute('data-structure-action', 'open');
        b.addEventListener('click', () => navigate(n.section, undefined, undefined, 'all'));
        detail.append(b);
      } else if (!n.future) detail.append(h('p', 'Переход из текущей роли не доступен.', 'structure6-future'));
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
