/* TЗ Appendix 5.1, p24. Project functional diagram; never a source of authorization. */
(function(){'use strict';
const h=(tag,text,cls)=>{const a=document.createElement(tag);if(text!=null)a.textContent=String(text);if(cls)a.className=cls;return a;};
const nodes=Object.freeze({
  assembly:{title:'Общее собрание членов Ассоциации',detail:'Компетенция и решения в соответствии с Уставом',role:'member',future:true},
  president:{title:'Президент',detail:'Стратегия, поручения и контроль',role:'president',section:'action6'},
  council:{title:'Совет',detail:'Коллегиальные решения; заместитель председателя; секретариат',future:true},
  gd:{title:'Генеральный директор',detail:'Исполнительный орган',future:true},
  pControl:{title:'Управленческий контроль',detail:'Поручения Президента; сводки Совета, КК, ДК и ГД; вопросы на решение'},
  kk:{title:'КК',detail:'Самостоятельное принятие решений',future:true},dk:{title:'ДК',detail:'Самостоятельное принятие решений',future:true},
  committees:{title:'Комитеты',detail:'Направления Совета',future:true},technical:{title:'Технический совет',detail:'Методическая и техническая экспертиза',future:true},inspection:{title:'Общественная инспекция',detail:'В рамках утверждённой компетенции',future:true},
  deputies:{title:'Первый заместитель ГД и заместители',detail:'Руководители АПУ и КАУ, иные службы по структуре',future:true},
  apu:{title:'АПУ',detail:'Работа с членами и административно-правовое направление',role:'apu',section:'organizations'},
  kau:{title:'КАУ',detail:'Контроль договоров и объектов',role:'kau',section:'contracts'},uit:{title:'УИТ',detail:'Информационные технологии и реестровые действия',role:'uit',section:'access'},
  accounts:{title:'Бухгалтерия',detail:'Финансовый учёт',future:true},legal:{title:'Юридический отдел',detail:'Правовая экспертиза',future:true},admin:{title:'АХО',detail:'Административно-хозяйственная работа',future:true},secretariat:{title:'Секретариаты',detail:'Документооборот и организационное сопровождение',future:true},
  sed:{title:'Единая СЭД',detail:'Карточки, поручения, акты и решения, права доступа, журнал и подтверждение исполнения',section:'documents6'}
});
function render(root,{role,allowedSections,navigate}){
 const allowed=allowedSections instanceof Set?allowedSections:new Set(allowedSections||[]);
 const block=h('details',null,'w5-panel structure6');block.open=true;const summary=h('summary',null,'structure6-summary');summary.append(h('h2','Организационная структура'),h('span','Приложение 5.1 · стр. 24 ТЗ','structure6-source'));block.append(summary);
 block.append(h('p','Проект структуры. Стрелки показывают функциональные связи и оперативное руководство, но не передают юридическую компетенцию.','structure6-intro'));
 function card(key,primary=false){const n=nodes[key],can=!!n.section&&allowed.has(n.section)&&(key==='sed'||role==='president'||role===n.role)&&typeof navigate==='function';const e=h(can?'button':'article',null,'structure6-node'+(primary?' structure6-node-primary':'')+(n.role===role?' structure6-current':''));e.setAttribute('data-node',key);if(n.role===role)e.setAttribute('data-current','true');if(can){e.type='button';e.addEventListener('click',()=>navigate(n.section,undefined,undefined,'all'));}e.append(h('strong',n.title),h('span',n.detail));if(n.role===role)e.append(h('small','Ваше направление','structure6-status'));if(n.future)e.append(h('small','Функции в разработке','structure6-future'));if(can)e.append(h('small','Открыть доступный раздел →','structure6-link'));return e;}
 const assembly=h('div',null,'structure6-assembly');assembly.append(card('assembly',true));block.append(assembly);
 const connective=h('p','↓ Взаимодействие органов управления и исполнение решений','structure6-connector structure6-functional');block.append(connective);
 const cols=h('div',null,'structure6-columns');
 const column=(key,tag,children)=>{const lane=h('section',null,'structure6-lane');lane.append(card(key,true),h('p',tag,'structure6-connector '+(key==='gd'?'structure6-operational':'structure6-functional')));children(lane);return lane;};
 cols.append(column('president','↓ Панель управления и контроль',lane=>{lane.append(card('pControl'),h('p','↔ Документы и отчётность','structure6-connector structure6-functional'));}));
 cols.append(column('council','↓ Связь с органами Совета',lane=>{const grid=h('div',null,'structure6-subgrid');for(const key of ['kk','dk','committees','technical','inspection'])grid.append(card(key));lane.append(grid,h('p','↔ Контроль и материалы','structure6-connector structure6-functional'));}));
 cols.append(column('gd','↓ Оперативное руководство',lane=>{lane.append(card('deputies'),h('p','↓ Исполнительный аппарат','structure6-connector structure6-operational'));const grid=h('div',null,'structure6-subgrid');for(const key of ['apu','kau','uit','accounts','legal','admin','secretariat'])grid.append(card(key));lane.append(grid);}));
 block.append(cols);const sed=h('div',null,'structure6-integration');sed.append(h('p','↔ Общий контур документов и исполнения','structure6-connector structure6-functional'),card('sed',true));block.append(sed);
 const legend=h('div',null,'structure6-legend');legend.append(h('span','↓ Оперативное руководство','structure6-key-op'),h('span','↔ Функциональные связи и отчётность','structure6-key-fn'));block.append(legend,h('p','КК и ДК сохраняют самостоятельное принятие решений; ГД обеспечивает организационные условия, не заменяя их решения. Заместитель председателя Совета не управляет аппаратом вместо ГД. Схема не выдаёт права доступа.','structure6-footnote'));root.replaceChildren(block);
}
window.Structure6=Object.freeze({render});
})();
