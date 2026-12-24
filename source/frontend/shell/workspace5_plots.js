/* Графики рабочего среза: локальный SVG/ECharts, доступный текст и освобождение ресурсов. */
(function() {
  'use strict';
  function create({h, add, svg, nf, num, figure, dateText, button, msg, route, sections, icon}) {
    function svgText(n, x, y, t, cls = 'w5-axis-label', anchor = 'start') {
      const a = svg('text', {x, y, class: cls, 'text-anchor': anchor});
      a.textContent = String(t);
      n.append(a);
      return a;
    }
    const shorten = (s, n) => {
      const a = Array.from(String(s ?? ''));
      return a.length > n ? a.slice(0, n - 1).join('') + '…': a.join('');
    };
    function pointDate(v) {
      return typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v.slice(8, 10) + '.' + v.slice(5, 7): '—';
    }
    function currentDrill(navigate, chart, b) {
      return route(navigate, chart.section, undefined, undefined, b.filter || 'all');
    }
    function categoryData(chart) {
      return (Array.isArray(chart.buckets) ? chart.buckets: []).filter(b => b && typeof b === 'object').map(b => ({...b, label: String(b.label || 'Категория'), value: num(b.value)}));
    }
    function lineData(series) {
      return (Array.isArray(series?.points) ? series.points: []).filter(p => p && typeof p.date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(p.date)).map(p => ({date: p.date, value: num(p.value)}));
    }
    function plotWidth(host) {
      const w = host?.getBoundingClientRect?.().width;
      return Number.isFinite(w) && w >= 280 ? Math.min(760, Math.max(280, Math.round(w))): 640;
    }
    function barsSvg(chart, buckets, navigate, alive, host) {
      const valid = buckets.filter(b => b.value !== null),
        max = Math.max(1, ...valid.map(b => b.value)),
        width = plotWidth(host),
        rowH = 42,
        height = Math.max(168, buckets.length * rowH + 42),
        left = Math.round(width * .294),
        plot = Math.max(100, width - left - 100),
        top = 12;
      const n = svg('svg', {viewBox: `0 0 ${width} ${height}`, class: 'w5-plot-svg', 'aria-hidden': 'true', focusable: 'false'});
      const ticks = [0, Math.ceil(max / 2), max].filter((v, i, a) => a.indexOf(v) === i);
      for (const tick of ticks) {
        const x = left + tick / max * plot;
        n.append(svg('line', {x1: x, y1: top, x2: x, y2: height - 27, class: 'w5-grid-line'}));
        svgText(n, x, height - 8, nf.format(tick), 'w5-axis-label', 'middle');
      }
      for (let i = 0; i < buckets.length; i++) {
        const b = buckets[i], y = top + i * rowH + 5;
        svgText(n, left - 12, y + 16, shorten(b.label, Math.max(11, Math.floor((left - 12) / 7))), 'w5-category-label', 'end');
        const g = svg('g', {class: 'w5-plot-category'});
        const hit = svg('rect', {x: left, y, width: plot + 66, height: 34, fill: 'transparent'});
        g.append(hit);
        if (b.value !== null && b.value > 0) g.append(svg('rect', {
          x: left,
          y: y + 4,
          width: (b.value / max * plot).toFixed(3).replace(/\.?0+$/, ''),
          height: 22,
          rx: 3,
          class: 'w5-bar-fill'
        }));
        const tip = svg('title');
        tip.textContent = b.label + ': ' + figure(b.value);
        g.append(tip);
        svgText(g, left + Math.min(plot, b.value === null ? 0: b.value / max * plot) + 9, y + 19, figure(b.value), 'w5-value-label');
        g.addEventListener('click', () => {
          if (alive()) currentDrill(navigate, chart, b);
        });
        n.append(g);
      }
      return n;
    }
    function historySvg(points, host) {
      const width = plotWidth(host),
        n = svg('svg', {viewBox: `0 0 ${width} 264`, class: 'w5-plot-svg', 'aria-hidden': 'true', focusable: 'false'}),
        valid = points.filter(p => p.value !== null),
        max = Math.max(1, ...valid.map(p => p.value)),
        left = 48,
        right = width - 30,
        top = 20,
        bottom = 222;
      const x = i => points.length > 1 ? left + i / (points.length - 1) * (right - left): (left + right) / 2;
      const y = v => bottom - v / max * (bottom - top);
      for (const val of [...new Set([0, Math.ceil(max / 2), max])]) {
        const yy = y(val);
        n.append(svg('line', {x1: left, y1: yy, x2: right, y2: yy, class: 'w5-grid-line'}));
        svgText(n, left - 9, yy + 4, nf.format(val), 'w5-axis-label', 'end');
      }
      let chain = [];
      const flush = () => {
        if (chain.length > 1) n.append(svg('polyline', {
          points: chain.join(' '),
          fill: 'none',
          class: 'w5-series-line',
          'stroke-linejoin': 'round',
          'stroke-linecap': 'round'
        }));
        chain = [];
      };
      points.forEach((p, i) => {
        if (p.value === null) flush(); else chain.push(x(i) + ',' + y(p.value));
      });
      flush();
      for (const [i, p] of points.entries()) if (p.value !== null) {
        const marker = svg('circle', {cx: x(i), cy: y(p.value), r: 3.7, class: 'w5-series-point'}), tip = svg('title');
        tip.textContent = dateText(p.date) + ': ' + figure(p.value) + ' событий';
        marker.append(tip);
        n.append(marker);
      }
      const ticks = [0, Math.floor((points.length - 1) / 2), points.length - 1].filter((v, i, a) => v >= 0 && a.indexOf(v) === i && points[v]);
      for (const i of ticks) svgText(n, x(i), 247, pointDate(points[i].date), 'w5-axis-label', 'middle');
      return n;
    }
    function reducedMotion() {
      try {
        return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      } catch{
        return true;
      }
    }
    function installPlot(host, opts, fallback, click, alive) {
      const lib = window.echarts;
      let instance = null, resize = null, watch = null;
      host.replaceChildren(fallback);
      if (!lib || typeof lib.init !== 'function' || !alive()) return () => {};
      // Для узкого или отключённого контейнера оставляем штатный доступный SVG-график.
      if (typeof host.getBoundingClientRect !== 'function' || host.getBoundingClientRect().width < 120) return () => {};
      const cleanup = () => {
        try {
          resize?.disconnect();
          watch?.disconnect();
          instance?.dispose();
        } catch{}
        instance = null;
      };
      try {
        host.replaceChildren();
        instance = lib.init(host, null, {renderer: 'svg'});
        instance.setOption(opts, {notMerge: true});
        if (click) instance.on('click', params => {
          if (alive() && Number.isInteger(params?.dataIndex)) click(params.dataIndex);
        });
        if (typeof ResizeObserver === 'function') {
          resize = new ResizeObserver(() => {
            if (alive()) instance?.resize(); else cleanup();
          });
          resize.observe(host);
        }
        if (typeof MutationObserver === 'function' && typeof document.body !== 'undefined') {
          watch = new MutationObserver(() => {
            if (!alive() || !host.isConnected) cleanup();
          });
          watch.observe(document.body, {childList: true, subtree: true});
        }
        return cleanup;
      } catch{
        cleanup();
        host.replaceChildren(fallback);
        return () => {};
      }
    }
    const chartPalette = {blue: '#2468C9', line: '#dbe3ee', text: '#182330', muted: '#667384'};
    function baseOptions() {
      return {
        animation: !reducedMotion(),
        animationDuration: 160,
        animationDurationUpdate: 120,
        aria: {enabled: true},
        textStyle: {
          fontFamily: 'Golos Text Variable, system-ui, -apple-system, Segoe UI, sans-serif',
          color: chartPalette.text
        },
        tooltip: {
          trigger: 'axis',
          renderMode: 'richText',
          confine: true,
          backgroundColor: '#fff',
          borderColor: chartPalette.line,
          textStyle: {color: chartPalette.text},
          axisPointer: {type: 'shadow'}
        },
        color: [chartPalette.blue]
      };
    }
    function chartOptions(buckets, host) {
      return {
        ...baseOptions(),
        grid: {left: 12, right: 56, top: 12, bottom: 28, containLabel: true},
        xAxis: {
          type: 'value',
          min: 0,
          minInterval: 1,
          axisLabel: {color: chartPalette.muted},
          splitLine: {lineStyle: {color: chartPalette.line}},
          axisLine: {show: false}
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: buckets.map(b => b.label),
          axisLabel: {color: chartPalette.text, width: Math.min(180, Math.floor(plotWidth(host) * .3)), overflow: 'truncate'},
          axisTick: {show: false},
          axisLine: {show: false}
        },
        series: [{
          type: 'bar',
          barMaxWidth: 22,
          data: buckets.map(b => b.value),
          itemStyle: {borderRadius: [0, 3, 3, 0]},
          label: {show: true, position: 'right', color: chartPalette.text},
          emphasis: {focus: 'self'}
        }]
      };
    }
    function historyOptions(points) {
      return {
        ...baseOptions(),
        tooltip: {...baseOptions().tooltip, axisPointer: {type: 'line'}},
        grid: {left: 14, right: 24, top: 18, bottom: 30, containLabel: true},
        xAxis: {
          type: 'category',
          data: points.map(p => pointDate(p.date)),
          axisLabel: {color: chartPalette.muted},
          axisLine: {lineStyle: {color: chartPalette.line}},
          axisTick: {show: false}
        },
        yAxis: {
          type: 'value',
          min: 0,
          minInterval: 1,
          axisLabel: {color: chartPalette.muted},
          splitLine: {lineStyle: {color: chartPalette.line}}
        },
        series: [{
          type: 'line',
          data: points.map(p => p.value),
          connectNulls: false,
          showSymbol: points.length <= 14,
          symbolSize: 6,
          lineStyle: {width: 2.5},
          itemStyle: {color: chartPalette.blue}
        }]
      };
    }
    function currentPlot(chart, navigate, alive) {
      const buckets = categoryData(chart), card = h('section', null, 'w5-chart');
      card.append(h('h3', chart.title || 'Текущий срез', 'w5-chart-title'));
      if (!buckets.length) {
        card.append(msg('Нет доступных данных для графика'));
        return {node: card, mount: () => () => {}};
      }
      const valid = buckets.filter(b => b.value !== null), host = h('div', null, 'w5-plot-host'), list = h('div', null, 'w5-chart-rows');
      host.style && (host.style.height = Math.max(260, 42 * buckets.length + 42) + 'px');
      host.setAttribute('aria-hidden', 'true');
      card.append(h('p', valid.length ? 'Количество доступных записей по состояниям': 'Нет подтверждённых числовых значений', 'w5-chart-caption'), host);
      const accessible = add(h('div', null, 'w5-chart-values'), h('h4', 'Данные графика', 'w5-list-title'));
      for (const b of buckets) {
        const item = button('', () => {
          if (alive()) currentDrill(navigate, chart, b);
        }, 'w5-chart-row');
        if (!sections.has(chart.section)) item.disabled = true;
        add(item, h('span', b.label, 'w5-bucket-label'), h('strong', figure(b.value), 'w5-bucket-value'), icon('chevron'));
        item.setAttribute('aria-label', b.label + ': ' + figure(b.value) + (b.filter ? ', открыть выборку': ', открыть раздел'));
        list.append(item);
      }
      accessible.append(list);
      card.append(accessible);
      return {
        node: card,
        mount: () => installPlot(host, chartOptions(buckets, host), barsSvg(chart, buckets, navigate, alive, host), i => {
          if (buckets[i]) currentDrill(navigate, chart, buckets[i]);
        }, alive)
      };
    }
    function historyPlot(series, alive) {
      const card = h('section', null, 'w5-chart');
      card.append(h('h3', series?.label || 'История событий', 'w5-chart-title'));
      const points = lineData(series), known = points.filter(p => p.value !== null);
      if (series?.note) card.append(h('p', series.note, 'w5-chart-caption'));
      if (series?.availability !== 'available' || !known.length) {
        card.append(msg(series?.availability === 'not_applicable' ? 'История для этого показателя не применяется': 'Нет накопленной истории событий для этой выборки'));
        return {node: card, mount: () => () => {}};
      }
      const host = h('div', null, 'w5-plot-host w5-history-host');
      host.setAttribute('aria-hidden', 'true');
      card.append(h('p', 'События по датам UTC · неизвестные точки не считаются нулями', 'w5-chart-caption'), host);
      const values = add(h('details', null, 'w5-history-values'), h('summary', 'Данные по датам · ' + nf.format(points.length)));
      const table = h('table', null, 'w5-data-table'), thead = h('thead'), head = h('tr');
      for (const label of ['Дата', 'События']) {
        const th = h('th', label);
        th.setAttribute('scope', 'col');
        head.append(th);
      }
      thead.append(head);
      table.append(thead);
      const body = h('tbody');
      for (const p of points) body.append(add(h('tr'), h('td', dateText(p.date)), h('td', figure(p.value))));
      table.append(body);
      values.append(table);
      card.append(values);
      return {node: card, mount: () => installPlot(host, historyOptions(points), historySvg(points, host), null, alive)};
    }
    return Object.freeze({currentPlot, historyPlot});
  }
  window.Workspace5Plots = Object.freeze({create});
})();
