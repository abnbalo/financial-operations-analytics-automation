// ---------- shared helpers ----------
(function () {
  const parse = d3.utcParse('%Y-%m-%d');
  const H = window.FS = {};
  H.TARGETS = { failure: 0.025, psla: 0.95, ssla: 0.90 };
  H.d = (s) => parse(String(s).slice(0, 10));
  H.mon = d3.utcFormat('%b %Y');
  H.monS = d3.utcFormat('%b %y');
  H.pct = (v, dp = 1) => v == null || isNaN(v) ? '—' : d3.format(`.${dp}%`)(v);
  H.int = (v) => v == null || isNaN(v) ? '—' : d3.format(',.0f')(v);
  H.gbp = (v) => v == null || isNaN(v) ? '—' : (Math.abs(v) >= 1e4 ? '£' + d3.format('.3~s')(v).replace('G', 'B') : '£' + d3.format(',.2f')(v));
  H.num1 = (v) => v == null || isNaN(v) ? '—' : d3.format(',.1f')(v);
  H.complete = (rows) => rows.filter((r) => String(r.is_complete_month) === 'true');
  H.ok = (...ids) => ids.every((i) => dash.data(i).status === 'ok');
  H.failed = (...ids) => ids.some((i) => dash.data(i).status === 'error');
  H.placeholder = (el, ids) => {
    el.classList.toggle('dash-skeleton', ids.some((i) => dash.data(i).status === 'loading'));
    el.replaceChildren();
    if (H.failed(...ids)) { const p = document.createElement('p'); p.className = 'fs-err'; p.textContent = 'This chart could not load its data.'; el.append(p); }
  };
  H.tip = (el) => {
    let t = el.querySelector(':scope > .fs-tip');
    if (!t) { t = document.createElement('div'); t.className = 'fs-tip'; el.append(t); }
    return {
      show(ev, title, lines) {
        t.replaceChildren();
        const a = document.createElement('div'); a.className = 't'; a.textContent = title; t.append(a);
        lines.forEach((l) => { const d = document.createElement('div'); d.textContent = l; t.append(d); });
        t.style.display = 'block';
        const [x, y] = d3.pointer(ev, el);
        const w = t.offsetWidth, W = el.clientWidth;
        t.style.left = Math.max(0, Math.min(W - w, x + 12)) + 'px';
        t.style.top = Math.max(0, y - t.offsetHeight - 8) + 'px';
      },
      hide() { t.style.display = 'none'; },
    };
  };
  H.textW = (svg, strs) => {
    const g = svg.append('g').attr('opacity', 0);
    const w = d3.max(strs, (s) => g.append('text').text(s).node().getComputedTextLength()) || 0;
    g.remove(); return w;
  };

  // Multi-series line chart. series: [{name, color, points:[{x:Date, y}]}]
  H.lines = (el, series, o = {}) => {
    el.replaceChildren();
    const W = Math.max(280, el.clientWidth), Hh = o.height || 240;
    let picked = new Set(el._picked || []);
    if (series.length > 1) {
      const leg = document.createElement('div'); leg.className = 'fs-leg'; el.append(leg);
      series.forEach((s) => {
        const b = document.createElement('button'); b.type = 'button';
        const i = document.createElement('i'); i.style.background = s.color; b.append(i, document.createTextNode(s.name));
        b.setAttribute('aria-pressed', picked.has(s.name)); b.dataset.name = s.name;
        b.addEventListener('click', () => { picked.has(s.name) ? picked.delete(s.name) : picked.add(s.name); el._picked = [...picked]; b.setAttribute('aria-pressed', picked.has(s.name)); emph(); });
        b.addEventListener('mouseenter', () => emph(s.name)); b.addEventListener('mouseleave', () => emph());
        b.addEventListener('focus', () => { if (b.matches(':focus-visible')) emph(s.name); }); b.addEventListener('blur', () => emph());
        leg.append(b);
      });
    }
    const svg = d3.select(el).append('svg').attr('height', Hh).attr('role', 'img').attr('aria-label', o.label || 'Line chart');
    const all = series.flatMap((s) => s.points);
    const yMin = o.yMin != null ? o.yMin : d3.min(all, (p) => p.y) * 0.95;
    let yMax = Math.max(d3.max(all, (p) => p.y), o.ref || -Infinity) * 1.03;
    if (o.cap != null) yMax = Math.min(yMax, o.cap);
    const y = d3.scaleLinear().domain([yMin, yMax]).nice(5);
    const ticks = y.ticks(5).map(o.fmt);
    const ml = H.textW(svg, ticks) + 10, mr = 14, mt = 8, mb = 24;
    const x = d3.scaleUtc().domain(d3.extent(all, (p) => p.x)).range([ml, W - mr]);
    y.range([Hh - mb, mt]);
    svg.append('g').attr('class', 'grid').attr('transform', `translate(${ml},0)`).call(d3.axisLeft(y).ticks(5).tickSize(-(W - ml - mr)).tickFormat(o.fmt)).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${Hh - mb})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor((W - ml) / 80))).tickFormat(H.monS));
    if (o.ref != null) svg.append('line').attr('x1', ml).attr('x2', W - mr).attr('y1', y(o.ref)).attr('y2', y(o.ref)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
    const line = d3.line().x((p) => x(p.x)).y((p) => y(p.y)).defined((p) => p.y != null && !isNaN(p.y));
    const paths = svg.append('g').selectAll('path').data(series).join('path').attr('fill', 'none').style('stroke', (s) => s.color).attr('stroke-width', 2).attr('d', (s) => line(s.points));
    function emph(hover) {
      const on = new Set(picked); if (hover) on.add(hover);
      paths.attr('opacity', (s) => on.size === 0 || on.has(s.name) ? 1 : 0.2).attr('stroke-width', (s) => on.has(s.name) ? 3 : 2);
    }
    emph();
    const tip = H.tip(el);
    const dates = [...new Set(all.map((p) => +p.x))].sort((a, b) => a - b);
    const guide = svg.append('line').attr('y1', mt).attr('y2', Hh - mb).style('stroke', 'var(--cds-chart-axis)').attr('opacity', 0);
    svg.append('rect').attr('x', ml).attr('y', mt).attr('width', W - ml - mr).attr('height', Hh - mt - mb).attr('fill', 'transparent')
      .on('mousemove', (ev) => {
        const [mx] = d3.pointer(ev); const t = x.invert(mx);
        const d = dates[d3.minIndex(dates, (v) => Math.abs(v - t))];
        guide.attr('x1', x(d)).attr('x2', x(d)).attr('opacity', 1);
        tip.show(ev, H.mon(new Date(d)), series.map((s) => { const p = s.points.find((q) => +q.x === d); return `${s.name}: ${p ? o.fmt(p.y) : '—'}`; }));
      })
      .on('mouseleave', () => { guide.attr('opacity', 0); tip.hide(); });
  };

  // Horizontal bars. rows: [{label, value, bad?}]
  H.barsH = (el, rows, o = {}) => {
    el.replaceChildren();
    const W = Math.max(280, el.clientWidth), bh = 26, mt = 4, mb = 22;
    const Hh = rows.length * bh + mt + mb;
    const svg = d3.select(el).append('svg').attr('height', Hh).attr('role', 'img').attr('aria-label', o.label || 'Bar chart');
    const ml = H.textW(svg, rows.map((r) => r.label)) + 10;
    const valW = H.textW(svg, rows.map((r) => o.fmt(r.value))) + 8;
    const lo = Math.min(0, d3.min(rows, (r) => r.value)), hi = Math.max(d3.max(rows, (r) => r.value), o.ref || 0);
    const x = d3.scaleLinear().domain([lo, hi]).nice().range([ml, W - valW]);
    const y = d3.scaleBand().domain(rows.map((r) => r.label)).range([mt, Hh - mb]).padding(0.25);
    svg.append('g').attr('transform', `translate(0,${Hh - mb})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor((W - ml) / 90))).tickFormat(o.fmt));
    svg.append('g').selectAll('text').data(rows).join('text').attr('x', ml - 6).attr('y', (r) => y(r.label) + y.bandwidth() / 2).attr('dy', '0.35em').attr('text-anchor', 'end').text((r) => r.label);
    const tip = H.tip(el);
    svg.append('g').selectAll('rect').data(rows).join('rect')
      .attr('x', (r) => x(Math.min(0, r.value))).attr('y', (r) => y(r.label)).attr('height', y.bandwidth())
      .attr('width', (r) => Math.abs(x(r.value) - x(0))).attr('rx', 2)
      .style('fill', (r) => r.bad ? 'var(--cds-chart-status-critical)' : dash.colors[0])
      .on('mousemove', (ev, r) => tip.show(ev, r.label, [o.fmt(r.value), ...(r.extra || [])])).on('mouseleave', () => tip.hide());
    svg.append('g').selectAll('text').data(rows).join('text').attr('x', (r) => x(Math.max(0, r.value)) + 4).attr('y', (r) => y(r.label) + y.bandwidth() / 2).attr('dy', '0.35em').text((r) => o.fmt(r.value));
    if (o.ref != null) svg.append('line').attr('x1', x(o.ref)).attr('x2', x(o.ref)).attr('y1', mt).attr('y2', Hh - mb).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3').attr('stroke-width', 1.5);
  };

  // Vertical bars over months. rows: [{x:Date, y}]
  H.barsV = (el, rows, o = {}) => {
    el.replaceChildren();
    const W = Math.max(280, el.clientWidth), Hh = 240, mt = 8, mb = 24;
    const svg = d3.select(el).append('svg').attr('height', Hh).attr('role', 'img').attr('aria-label', o.label || 'Bar chart');
    const y = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.y) * 1.08]).nice(5);
    const ml = H.textW(svg, y.ticks(5).map(o.fmt)) + 10;
    const x = d3.scaleBand().domain(rows.map((r) => +r.x)).range([ml, W - 6]).padding(0.2);
    y.range([Hh - mb, mt]);
    svg.append('g').attr('class', 'grid').attr('transform', `translate(${ml},0)`).call(d3.axisLeft(y).ticks(5).tickSize(-(W - ml - 6)).tickFormat(o.fmt)).call((g) => g.select('.domain').remove());
    const every = Math.ceil(rows.length / Math.max(2, Math.floor((W - ml) / 60)));
    svg.append('g').attr('transform', `translate(0,${Hh - mb})`).call(d3.axisBottom(x).tickValues(x.domain().filter((_, i) => i % every === 0)).tickFormat((d) => H.monS(new Date(d))));
    const tip = H.tip(el);
    svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (r) => x(+r.x)).attr('width', x.bandwidth()).attr('y', (r) => y(r.y)).attr('height', (r) => y(0) - y(r.y)).attr('rx', 1.5)
      .style('fill', dash.colors[0]).on('mousemove', (ev, r) => tip.show(ev, H.mon(r.x), [o.fmt(r.y) + (o.unit || '')])).on('mouseleave', () => tip.hide());
  };

  // Generic KPI card drawing: looks up the row by data-where kpi=..., formats by its fmt column
  H.fmtBy = { int: H.int, pct: (v) => H.pct(v), gbp: H.gbp, min: (v) => H.num1(v) + ' min', hrs: (v) => H.num1(v) + ' h', num1: H.num1, pctpt: (v) => H.pct(v) };
})();
