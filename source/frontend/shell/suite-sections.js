'use strict';
// Общий инвентарь UI. Список маршрутов не выдаёт прав: реальные разрешённые записи приходят от API.
// Название и порядок меню задаются отдельно от профильного маршрута. Серверный список
// доступных реестров пересекается с включёнными частями; неизвестные разделы не рендерятся.
const PART5_NAV_GROUPS = [
  ['Рабочие разделы', [
    'dashboard',
    'cabinet7',
    'membership7',
    'organizations',
    'contracts',
    'objects',
    'selfcontrol7',
    'documents6',
    'tasks6',
    'action6',
    'notifications6',
    'notifications-r',
    'search'
  ]],
  ['КАУ', ['portfolio8-contracts', 'portfolio8-objects', 'portfolio8-parties', 'signals8', 'risks8', 'import8']],
  ['Контроль', [
    'control9-profiles',
    'control9-plans',
    'control9-checklists',
    'control9-inspections',
    'control9-findings',
    'control9-acts',
    'control9-member-requests'
  ]],
  ['Финансы', [
    'finance11-overview',
    'finance11-vv',
    'finance11-odo',
    'finance11-movements',
    'finance11-imports',
    'finance11-reconciliations',
    'finance11-obligations',
    'finance11-loans',
    'finance11-security',
    'finance11-review',
    'finance11-acts',
    'finance11-member',
    'finance11-case'
  ]],
  ['Дисциплина и право', ['discipline10-cases', 'legal10-cases', 'legal10-actions', 'legal10-finance-packets']],
  ['Органы и службы', [
    'governance12-calendar',
    'governance12-agendas',
    'governance12-meetings',
    'governance12-records',
    'governance12-orders',
    'governance12-decisions',
    'governance12-execution',
    'governance12-reports',
    'governance12-services-overview',
    'governance12-services',
    'governance12-mandates'
  ]],
  ['Обмен и помощники', [
    'exchange13-sources',
    'exchange13-runs',
    'monitor13-overview',
    'monitor13-runs',
    'monitor13-findings',
    'assistants13-passports',
    'assistants13-jobs',
    'assistants13-settings',
    'bulletin13-articles',
    'bulletin13-issues'
  ]],
  ['Справочные данные', ['reference13-summary', 'reference13-documents', 'reference13-organizations', 'reference13-sources']],
  ['Управление', ['my-access', 'access', 'representatives7', 'risk-rules8', 'risk-assignments8']]
];
const PART5_BASE_SECTIONS = ['organizations', 'contracts', 'objects', 'my-access', 'access'];
const PART5_DOCUMENT_SECTIONS = ['documents6', 'tasks6', 'notifications6', 'action6'];
const PART5_PROFILE_ROUTES = [
  {part: 'part07', module: 'Membership7UI', sections: ['membership7'], error: 'Модуль членства недоступен'},
  {
    part: 'part07',
    module: 'Cabinet7UI',
    sections: ['cabinet7', 'selfcontrol7', 'representatives7'],
    error: 'Модуль кабинета недоступен'
  },
  {
    part: 'part08',
    module: 'Portfolio8UI',
    sections: ['portfolio8-contracts', 'portfolio8-objects', 'portfolio8-parties'],
    error: 'Модуль портфеля недоступен'
  },
  {
    part: 'part08',
    module: 'Risks8UI',
    sections: ['risks8', 'signals8', 'risk-rules8', 'risk-assignments8'],
    error: 'Модуль рисков недоступен'
  },
  {part: 'part08', module: 'Import8UI', sections: ['import8'], error: 'Модуль импорта недоступен'},
  {
    part: 'part08',
    module: 'NotificationsR',
    sections: ['notifications-r'],
    error: 'Раздел уведомлений недоступен'
  },
  {
    part: 'part09',
    module: 'Control9ScheduleUI',
    sections: ['control9-profiles', 'control9-plans', 'control9-checklists', 'control9-inspections'],
    error: 'Раздел КК недоступен'
  },
  {
    part: 'part09',
    module: 'Control9FindingsUI',
    sections: ['control9-findings'],
    error: 'Раздел КК недоступен'
  },
  {part: 'part09', module: 'Control9ActsUI', sections: ['control9-acts'], error: 'Раздел КК недоступен'},
  {
    part: 'part09',
    module: 'Control9MemberUI',
    sections: ['control9-member-requests'],
    error: 'Раздел КК недоступен'
  },
  {
    part: 'part10',
    module: 'Discipline10UI',
    sections: ['discipline10-cases'],
    error: 'Раздел ДК недоступен'
  },
  {
    part: 'part10',
    module: 'Legal10UI',
    sections: ['legal10-cases', 'legal10-actions', 'legal10-finance-packets'],
    error: 'Юридический раздел недоступен'
  },
  {
    part: 'part11',
    module: 'Finance11UI',
    sections: [
      'finance11-overview',
      'finance11-vv',
      'finance11-odo',
      'finance11-movements',
      'finance11-imports',
      'finance11-reconciliations',
      'finance11-obligations',
      'finance11-loans',
      'finance11-security',
      'finance11-review',
      'finance11-acts',
      'finance11-member',
      'finance11-case'
    ],
    error: 'Финансовый раздел недоступен'
  },
  {
    part: 'part12',
    module: 'Governance12UI',
    sections: [
      'governance12-calendar',
      'governance12-agendas',
      'governance12-meetings',
      'governance12-records',
      'governance12-orders',
      'governance12-decisions',
      'governance12-execution',
      'governance12-reports',
      'governance12-services-overview',
      'governance12-services',
      'governance12-mandates'
    ],
    error: 'Раздел управления недоступен'
  },
  {
    part: 'part13',
    module: 'Part13UI',
    sections: [
      'exchange13-sources',
      'exchange13-runs',
      'monitor13-overview',
      'monitor13-runs',
      'monitor13-findings',
      'assistants13-passports',
      'assistants13-jobs',
      'assistants13-settings',
      'bulletin13-articles',
      'bulletin13-issues'
    ],
    error: 'Раздел обмена недоступен'
  },
  {
    part: 'part13',
    module: 'Reference13UI',
    sections: ['reference13-summary', 'reference13-documents', 'reference13-organizations', 'reference13-sources'],
    error: 'Справочный раздел недоступен'
  }
];
const PART5_ROUTE_BY_SECTION = new Map(PART5_PROFILE_ROUTES.flatMap(route => route.sections.map(section => [section, route])));

const part5Titles = {
  dashboard: 'Рабочая панель',
  organizations: 'Организации',
  contracts: 'Договоры',
  objects: 'Объекты',
  'my-access': 'Мои назначения',
  access: 'Сотрудники и доступы',
  documents6: 'Документы',
  tasks6: 'Поручения',
  notifications6: 'Уведомления',
  action6: 'Требует моего действия',
  search: 'Поиск',
  membership7: 'Дела членства',
  cabinet7: 'Личный кабинет',
  selfcontrol7: 'Самоконтроль',
  representatives7: 'Представители',
  'portfolio8-contracts': 'Портфель договоров',
  'portfolio8-objects': 'Портфель объектов',
  'portfolio8-parties': 'Заказчики и участники',
  risks8: 'Риски КАУ',
  signals8: 'Сигналы КАУ',
  'risk-rules8': 'Правила сигналов',
  'risk-assignments8': 'Назначения КАУ',
  import8: 'Импорт и сверка',
  'notifications-r': 'Уведомления членов СРО',
  'control9-profiles': 'Категории риска контроля',
  'control9-plans': 'График КК',
  'control9-checklists': 'Программы и чек-листы',
  'control9-inspections': 'Проверки',
  'control9-findings': 'Несоответствия',
  'control9-acts': 'Акты КК',
  'control9-member-requests': 'Запросы документов',
  'finance11-overview': 'Финансовый обзор',
  'finance11-vv': 'КФ ВВ',
  'finance11-odo': 'КФ ОДО',
  'finance11-movements': 'Движения',
  'finance11-imports': 'Импорт и сверка',
  'finance11-reconciliations': 'Сверка счетов',
  'finance11-obligations': 'Начисления и взносы',
  'finance11-loans': 'Исторические займы',
  'finance11-security': 'Обеспечение',
  'finance11-review': 'Очередь рассмотрения',
  'finance11-acts': 'Акты сверки',
  'finance11-member': 'Мои взносы',
  'finance11-case': 'Финансовое основание дела',
  'discipline10-cases': 'Дисциплинарные дела',
  'legal10-cases': 'Юридические дела',
  'legal10-actions': 'Юридические действия',
  'legal10-finance-packets': 'Финансовые основания',
  'governance12-records': 'Регистрация протоколов',
  'governance12-orders': 'Распоряжения Президента и ГД',
  'governance12-calendar': 'Календарь',
  'governance12-agendas': 'Повестки',
  'governance12-meetings': 'Заседания и протоколы',
  'governance12-decisions': 'Реестр решений',
  'governance12-execution': 'Исполнение решений',
  'governance12-reports': 'Сводный отчёт',
  'governance12-services-overview': 'Нагрузка служб',
  'governance12-services': 'АХО, агенты и комитеты',
  'governance12-mandates': 'Назначения органов',
  'exchange13-sources': 'Источники обмена',
  'exchange13-runs': 'Пакеты и сверка',
  'monitor13-overview': 'Мониторинг',
  'monitor13-runs': 'История мониторинга',
  'monitor13-findings': 'Наблюдения',
  'assistants13-passports': 'Помощники',
  'assistants13-jobs': 'Черновики помощников',
  'assistants13-settings': 'Управление помощниками',
  'bulletin13-articles': 'Материалы вестника',
  'bulletin13-issues': 'Выпуски вестника',
  'reference13-summary': 'Официальные показатели',
  'reference13-documents': 'Официальные документы',
  'reference13-organizations': 'Исторический справочник организаций',
  'reference13-sources': 'Справочный пакет'
};
// Порядок ранних учебных экранов в каталоге сохраняется; следующие группы добавляются из меню.
const PART5_CATALOGUE_GROUPS = PART5_NAV_GROUPS.map(([group, ids]) => group === 'Рабочие разделы'
? ['Работа', [
  'organizations',
  'contracts',
  'objects',
  'documents6',
  'tasks6',
  'notifications6',
  'action6',
  'membership7',
  'cabinet7',
  'selfcontrol7',
  'notifications-r'
]]
: [group, ids]);
window.GuildSectionCatalog = Object.freeze({
  titles: Object.freeze(part5Titles),
  catalogueGroups: PART5_CATALOGUE_GROUPS,
  registryIds: PART5_CATALOGUE_GROUPS.flatMap(([, ids]) => ids)
});
