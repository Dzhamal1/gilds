'use strict';
// Дополнительные блоки рабочей панели, не заменяющие аналитику.
function renderPart6Inbox(root, data, navigate) {
  const p = panel(data.employee_actions ? 'Мои действия': 'Требует моего действия', data.employee_actions ? 'Единая очередь доступных следующих шагов текущей роли.': 'Документы и поручения, по которым у вашей активной роли доступен следующий обязательный шаг.');
  p.classList.add('part6-inbox');
  const top = p.firstElementChild;
  top.append(button('Все действия · ' + String(data.action_count ?? 0), () => navigate('action6', undefined, undefined, 'action')));
  const list = el('div', null, 'part6-inbox-list');
  for (const r of data.action_items || []) {
    const b = button('', () => navigate(r.section, r.id, undefined, r.initial_filter || undefined), 'part6-inbox-row');
    append(b, el('span', r.title ?? 'Карточка №' + r.id), el('small', (r.section_title || (r.section === 'documents6' ? 'Документ': 'Поручение')) + ' · ' + (r.reason ? r.reason + ' · ': '') + (r.deadline || 'Срок не задан')));
    list.append(b);
  }
  if (!list.children.length) list.append(el('p', 'Нет доступных обязательных действий', 'empty'));
  p.append(list);
  root.replaceChildren(p);
}
// Дополнительные блоки следуют после аналитики и не восстанавливаются при прекращённом доступе.
function clearDashboardExtras(page) {
  if (!page) return;
  for (const cls of ['.design-dashboard-inbox', '.design-dashboard-structure', '.design-dashboard-reference13']) {
    const node = page.querySelector(cls);
    if (node) node.remove();
  }
}
function mountDashboardExtras(page, data, navigate, args = {}) {
  if (!dash?.part06 || !data?.part06 || !page) return;
  const chart = page.querySelector('.w5-analytics');
  if (!chart || chart.parentElement !== page) return;
  clearDashboardExtras(page);
  const box = el('div', null, 'design-dashboard-inbox'), structure = el('div', null, 'design-dashboard-structure');
  if (data.employee_actions || !narrowRole7()) renderPart6Inbox(box, data, navigate);
  if (!data.employee_actions && data.part07 && Array.isArray(data.membership_action_items)) {
    const panel7 = panel('Дела членства: требуют действия', 'Следующий доступный шаг по назначенному делу.');
    panel7.classList.add('part6-inbox');
    const top7 = panel7.firstElementChild;
    top7.append(button('Все дела · ' + String(data.membership_action_count ?? 0), () => navigate('membership7', undefined, undefined, 'action')));
    const list7 = el('div', null, 'part6-inbox-list');
    for (const r of data.membership_action_items) {
      list7.append(button(r.title ?? 'Дело №' + r.id, () => navigate('membership7', r.id, undefined, undefined), 'part6-inbox-row'));
    }
    if (!list7.children.length) list7.append(el('p', 'Нет действий', 'empty'));
    panel7.append(list7);
    box.append(panel7);
  }
  if (!data.employee_actions && data.part08 && Array.isArray(data.risk_action_items)) {
    const p8 = panel('Риски: рабочие действия', 'Сигналы и дела, доступные назначенной функции.');
    p8.classList.add('part6-inbox');
    p8.firstElementChild.append(button('Все риски · ' + String(data.risk_action_count ?? 0), () => navigate('risks8', undefined, undefined, 'action')));
    const l8 = el('div', null, 'part6-inbox-list');
    for (const r of data.risk_action_items) l8.append(button(r.title, () => navigate('risks8', r.id, undefined, undefined), 'part6-inbox-row'));
    if (!l8.children.length) l8.append(el('p', 'Нет действий', 'empty'));
    p8.append(l8);
    box.append(p8);
  }
  Structure6.render(structure, {
    role: dash.role_id, mode: dash,
    allowedSections: [...part5Sections].filter(isPart5MenuRoute),
    navigate, isActive: args.isActive,
    canNavigate: id => args.isActive?.() !== false && isPart5MenuRoute(id)
  });
  page.insertBefore(box, chart.nextElementSibling);
  page.append(structure);
  if (dash?.part13 && data.reference13 && window.Reference13UI) {
    const ref = el('section', null, 'design-dashboard-reference13'), links = el('div', null, 'design-dashboard-reference-links');
    const label = el('h3', 'Официальные справочные сведения');
    ref.append(label, el('p', 'Опубликованные сведения с указанием источника и даты; отдельно от учебных рабочих показателей.', 'w5-muted'));
    if (data.reference13.metrics?.length) {
      const metrics = el('div');
      ref.append(metrics);
      Reference13UI.dashboard(metrics, {api: args.api, isActive: args.isActive, token: args.token, summary: data.reference13}).catch (() => {});
    }
    for (const [section, title, count] of [['reference13-documents', 'Официальные документы', data.reference13.documents_total], ['reference13-organizations', 'Исторические организации', data.reference13.organizations_total]]) if (count !== null && count !== undefined && part5Sections.has(section)) links.append(button(title + ' · ' + count, () => navigate(section)));
    if (data.reference13.can_sources && part5Sections.has('reference13-sources')) links.append(button('Состояние справочного пакета', () => navigate('reference13-sources')));
    if (links.children.length) ref.append(links);
    page.insertBefore(ref, box);
  }

}
