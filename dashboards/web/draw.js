// ---------- drawings ----------
(function () {
  const H = window.FS;
  const fmtKpi = (row, v) => (H.fmtBy[row.fmt] || H.num1)(v);
  const findRow = (el) => {
    const src = el.dataset.source, kpi = (el.dataset.where || '').split('=')[1];
    const d = dash.data(src);
    return { d, row: d.status === 'ok' && Array.isArray(d.data) ? d.data.find((r) => r.kpi === kpi) : null };
  };

  dash.draw('kv', (el) => {
    const { d, row } = findRow(el);
    el.classList.toggle('dash-skeleton', d.status === 'loading');
    el.textContent = row && row.current != null ? fmtKpi(row, row.current) : '—';
  });
  dash.draw('kc', (el) => {
    const { d, row } = findRow(el);
    el.classList.toggle('dash-skeleton', d.status === 'loading');
    el.classList.remove('fs-good', 'fs-bad');
    if (!row || row.change == null) { el.textContent = row && row.kpi === 'txn_growth_mom' ? 'transactions vs the month before' : '—'; return; }
    const up = row.change > 0;
    el.textContent = `${up ? '▲' : '▼'} ${d3.format('+.1%')(row.change)}${row.change_type === 'points' ? ' pts' : ''} vs the month before`;
    if (row.better === 'up' || row.better === 'down') el.classList.add((up === (row.better === 'up')) ? 'fs-good' : 'fs-bad');
  });

  const head = (field, fmt) => (el) => {
    const d = dash.data('headline');
    el.classList.toggle('dash-skeleton', d.status === 'loading');
    const r = d.status === 'ok' && d.data && d.data[0];
    el.textContent = r ? fmt(r[field]) : '—';
  };
  dash.draw('month', head('month_label', String));
  dash.draw('h_txn', head('transactions', H.int));
  dash.draw('h_succ', head('success_rate', (v) => H.pct(v)));
  dash.draw('h_region', head('top_region', String));
  dash.draw('h_rrate', head('top_rate', (v) => H.pct(v)));
  dash.draw('h_rest', head('rest_rate', (v) => H.pct(v)));
  dash.draw('h_cs', head('worst_cs', String));
  dash.draw('h_cssla', head('worst_cs_sla', (v) => H.pct(v)));

  // --- Executive charts
  dash.draw('ch_volume', (el) => {
    if (!H.ok('kpi_monthly')) return H.placeholder(el, ['kpi_monthly']);
    el.classList.remove('dash-skeleton');
    H.barsV(el, H.complete(dash.data('kpi_monthly').data).map((r) => ({ x: H.d(r.month_start), y: +r.transactions })), { fmt: d3.format('~s'), unit: ' transactions', label: 'Monthly transactions bar chart' });
  });
  dash.draw('ch_rates', (el) => {
    if (!H.ok('kpi_monthly')) return H.placeholder(el, ['kpi_monthly']);
    el.classList.remove('dash-skeleton');
    const rows = H.complete(dash.data('kpi_monthly').data);
    const defs = [['Transaction success', 'success_rate'], ['Processing SLA', 'processing_sla_rate'], ['Service SLA', 'service_sla_rate'], ['CSAT 4–5', 'csat_rate']];
    H.lines(el, defs.map(([name, f], i) => ({ name, color: dash.colors[i], points: rows.map((r) => ({ x: H.d(r.month_start), y: +r[f] })) })),
      { cap: 1, fmt: d3.format('.0%'), label: 'Monthly success, SLA and CSAT rates' });
  });
  dash.draw('ch_region_rank', (el) => {
    if (!H.ok('region_rank')) return H.placeholder(el, ['region_rank']);
    el.classList.remove('dash-skeleton');
    H.barsH(el, dash.data('region_rank').data.map((r) => ({ label: r.region, value: r.failure_rate, bad: r.failure_rate > H.TARGETS.failure, extra: [`${H.int(r.failed)} failed of ${H.int(r.transactions)}`] })),
      { fmt: (v) => H.pct(v), ref: H.TARGETS.failure, label: 'Failure rate by region, last three months' });
  });
  dash.draw('ch_cost_growth', (el) => {
    if (!H.ok('cost_growth')) return H.placeholder(el, ['cost_growth']);
    el.classList.remove('dash-skeleton');
    const rows = dash.data('cost_growth').data;
    H.barsH(el, rows.map((r) => ({ label: r.category, value: r.cost_growth, extra: [`Volume growth: ${H.pct(r.volume_growth)}`] })),
      { fmt: (v) => H.pct(v, 0), ref: rows.length ? rows[0].volume_growth : null, label: 'Cost growth by category' });
  });
  dash.draw('tb_depts', (tb) => {
    const d = dash.data('dept_6m');
    tb.replaceChildren();
    if (d.status !== 'ok') return;
    d.data.forEach((r) => {
      const tr = document.createElement('tr');
      [[r.dept_name], [H.int(r.transactions)], [H.pct(r.failure_rate), r.failure_rate > H.TARGETS.failure], [H.pct(r.processing_sla_rate), r.processing_sla_rate < H.TARGETS.psla],
        [H.num1(r.avg_processing_minutes)], ['£' + d3.format(',.2f')(r.cost_per_txn_gbp)], [H.num1(r.txns_per_fte)]].forEach(([t, bad]) => {
        const td = document.createElement('td'); td.textContent = t; if (bad) td.className = 'fs-bad'; tr.append(td); });
      tb.append(tr);
    });
  });

  // --- Operations charts
  const REGIONS = ['North', 'South', 'East', 'West', 'Central'];
  const regionLines = (field, o) => (el) => {
    if (!H.ok('kpi_region_monthly', 'kpi_monthly')) return H.placeholder(el, ['kpi_region_monthly', 'kpi_monthly']);
    el.classList.remove('dash-skeleton');
    const done = new Set(H.complete(dash.data('kpi_monthly').data).map((r) => r.month_start));
    const rows = dash.data('kpi_region_monthly').data.filter((r) => done.has(r.month_start));
    H.lines(el, REGIONS.map((reg, i) => ({ name: reg, color: dash.colors[i], points: rows.filter((r) => r.region === reg).map((r) => ({ x: H.d(r.month_start), y: +r[field] })) })), o);
  };
  dash.draw('ch_region_time', regionLines('avg_processing_minutes', { fmt: d3.format('.1f'), label: 'Average processing minutes by region per month' }));
  dash.draw('ch_region_fail', regionLines('failure_rate', { fmt: d3.format('.1%'), yMin: 0, ref: 0.025, label: 'Failure rate by region per month' }));

  dash.draw('ch_heatmap', (el) => {
    if (!H.ok('kpi_dept_monthly', 'kpi_monthly')) return H.placeholder(el, ['kpi_dept_monthly', 'kpi_monthly']);
    el.classList.remove('dash-skeleton'); el.replaceChildren();
    const months = H.complete(dash.data('kpi_monthly').data).map((r) => r.month_start).sort().slice(-12);
    const rows = dash.data('kpi_dept_monthly').data.filter((r) => months.includes(r.month_start));
    const depts = [...new Set(rows.map((r) => r.dept_name))].sort();
    const W = Math.max(300, el.clientWidth), ch = 30, mt = 22;
    const svg = d3.select(el).append('svg').attr('height', depts.length * ch + mt).attr('role', 'img').attr('aria-label', 'Heatmap of processing SLA compliance by department and month');
    const ml = H.textW(svg, depts) + 10;
    const x = d3.scaleBand().domain(months).range([ml, W]).padding(0.06), y = d3.scaleBand().domain(depts).range([mt, mt + depts.length * ch]).padding(0.08);
    const every = x.bandwidth() < 34 ? 2 : 1;
    svg.append('g').selectAll('text').data(months.filter((_, i) => i % every === 0)).join('text').attr('x', (m) => x(m) + x.bandwidth() / 2).attr('y', 12).attr('text-anchor', 'middle').text((m) => H.monS(H.d(m)));
    svg.append('g').selectAll('text').data(depts).join('text').attr('x', ml - 6).attr('y', (d) => y(d) + y.bandwidth() / 2).attr('dy', '0.35em').attr('text-anchor', 'end').text((d) => d);
    const tip = H.tip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g');
    g.append('rect').attr('x', (r) => x(r.month_start)).attr('y', (r) => y(r.dept_name)).attr('width', x.bandwidth()).attr('height', y.bandwidth()).attr('rx', 2)
      .style('fill', (r) => +r.processing_sla_rate >= H.TARGETS.psla ? 'var(--color-ok)' : 'var(--color-bad)')
      .attr('fill-opacity', (r) => { const v = +r.processing_sla_rate; return v >= H.TARGETS.psla ? 0.18 + (v - 0.95) * 6 : Math.min(0.95, 0.35 + (0.95 - v) * 9); })
      .on('mousemove', (ev, r) => tip.show(ev, `${r.dept_name} · ${H.mon(H.d(r.month_start))}`, [`Processing SLA: ${H.pct(+r.processing_sla_rate)}`, `Failure rate: ${H.pct(+r.failure_rate)}`, `Avg time: ${H.num1(+r.avg_processing_minutes)} min`]))
      .on('mouseleave', () => tip.hide());
    if (x.bandwidth() >= 36) g.append('text').attr('x', (r) => x(r.month_start) + x.bandwidth() / 2).attr('y', (r) => y(r.dept_name) + y.bandwidth() / 2).attr('dy', '0.35em').attr('text-anchor', 'middle').attr('pointer-events', 'none')
      .style('fill', 'var(--color-fg)').text((r) => d3.format('.0%')(+r.processing_sla_rate));
  });

  dash.draw('ch_scatter', (el) => {
    if (!H.ok('dept_6m')) return H.placeholder(el, ['dept_6m']);
    el.classList.remove('dash-skeleton'); el.replaceChildren();
    const rows = dash.data('dept_6m').data;
    const W = Math.max(300, el.clientWidth), Hh = 260, mt = 10, mb = 36, mr = 12;
    const svg = d3.select(el).append('svg').attr('height', Hh).attr('role', 'img').attr('aria-label', 'Scatter of cost per transaction against transactions per FTE by department');
    const y = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.cost_per_txn_gbp) * 1.12]).nice(5);
    const ml = H.textW(svg, y.ticks(5).map((v) => '£' + v)) + 10;
    const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.txns_per_fte) * 1.12]).nice(5).range([ml, W - mr]);
    y.range([Hh - mb, mt]);
    svg.append('g').attr('class', 'grid').attr('transform', `translate(${ml},0)`).call(d3.axisLeft(y).ticks(5).tickSize(-(W - ml - mr)).tickFormat((v) => '£' + v)).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${Hh - mb})`).call(d3.axisBottom(x).ticks(5));
    svg.append('text').attr('x', W - mr).attr('y', Hh - 4).attr('text-anchor', 'end').text('Transactions per FTE per month →');
    const tip = H.tip(el);
    svg.append('g').selectAll('circle').data(rows).join('circle').attr('cx', (r) => x(r.txns_per_fte)).attr('cy', (r) => y(r.cost_per_txn_gbp)).attr('r', 6)
      .style('fill', (r) => r.processing_sla_rate < H.TARGETS.psla ? 'var(--cds-chart-status-critical)' : dash.colors[0]).attr('fill-opacity', 0.85)
      .on('mousemove', (ev, r) => tip.show(ev, r.dept_name, [`Cost / txn: £${d3.format(',.2f')(r.cost_per_txn_gbp)}`, `Txns / FTE: ${H.num1(r.txns_per_fte)}`, `Processing SLA: ${H.pct(r.processing_sla_rate)}`])).on('mouseleave', () => tip.hide());
    svg.append('g').selectAll('text').data(rows).join('text').attr('x', (r) => x(r.txns_per_fte) + (x(r.txns_per_fte) > W * 0.7 ? -9 : 9)).attr('y', (r) => y(r.cost_per_txn_gbp)).attr('dy', '0.35em')
      .attr('text-anchor', (r) => x(r.txns_per_fte) > W * 0.7 ? 'end' : 'start').text((r) => r.dept_name.replace('Payments Operations - ', 'Payments ').replace(' Operations', ''));
  });

  dash.draw('ch_exc', (el) => {
    if (!H.ok('exc_mix')) return H.placeholder(el, ['exc_mix']);
    el.classList.remove('dash-skeleton'); el.replaceChildren();
    const rows = dash.data('exc_mix').data, keys = [['north_share', 'North'], ['other_share', 'Other regions']];
    const leg = document.createElement('div'); leg.className = 'fs-leg';
    keys.forEach(([, n], i) => { const s = document.createElement('span'); s.style.fontSize = 'var(--cds-font-size-caption)'; const b = document.createElement('i'); b.style.background = dash.colors[i]; b.style.cssText += ';width:12px;height:8px;display:inline-block;margin-right:5px;border-radius:2px'; s.append(b, document.createTextNode(n)); leg.append(s); });
    el.append(leg);
    const W = Math.max(300, el.clientWidth), gh = 44, mt = 4, mb = 22;
    const Hh = rows.length * gh + mt + mb;
    const svg = d3.select(el).append('svg').attr('height', Hh).attr('role', 'img').attr('aria-label', 'Exception type share, North against other regions');
    const ml = H.textW(svg, rows.map((r) => r.exception_type)) + 10;
    const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => Math.max(r.north_share, r.other_share))]).nice().range([ml, W - 44]);
    const y = d3.scaleBand().domain(rows.map((r) => r.exception_type)).range([mt, Hh - mb]).padding(0.18);
    const y2 = d3.scaleBand().domain(keys.map((k) => k[0])).range([0, y.bandwidth()]).padding(0.08);
    svg.append('g').attr('transform', `translate(0,${Hh - mb})`).call(d3.axisBottom(x).ticks(4).tickFormat(d3.format('.0%')));
    svg.append('g').selectAll('text').data(rows).join('text').attr('x', ml - 6).attr('y', (r) => y(r.exception_type) + y.bandwidth() / 2).attr('dy', '0.35em').attr('text-anchor', 'end').text((r) => r.exception_type);
    const tip = H.tip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r) => `translate(0,${y(r.exception_type)})`);
    keys.forEach(([k, n], i) => {
      g.append('rect').attr('x', ml).attr('y', y2(k)).attr('height', y2.bandwidth()).attr('width', (r) => x(r[k]) - ml).attr('rx', 2).style('fill', dash.colors[i])
        .on('mousemove', (ev, r) => tip.show(ev, r.exception_type, [`${n}: ${H.pct(r[k])} of exceptions`])).on('mouseleave', () => tip.hide());
      g.append('text').attr('x', (r) => x(r[k]) + 4).attr('y', y2(k) + y2.bandwidth() / 2).attr('dy', '0.35em').text((r) => d3.format('.0%')(r[k]));
    });
  });

  // --- Service charts
  dash.draw('ch_complaints', (el) => {
    if (!H.ok('kpi_monthly')) return H.placeholder(el, ['kpi_monthly']);
    el.classList.remove('dash-skeleton');
    H.barsV(el, H.complete(dash.data('kpi_monthly').data).map((r) => ({ x: H.d(r.month_start), y: +r.complaints })), { fmt: d3.format(',.0f'), unit: ' complaints', label: 'Complaints per month' });
  });
  dash.draw('ch_resolution', (el) => {
    if (!H.ok('kpi_monthly')) return H.placeholder(el, ['kpi_monthly']);
    el.classList.remove('dash-skeleton');
    const rows = H.complete(dash.data('kpi_monthly').data);
    H.lines(el, [{ name: 'Average resolution hours', color: dash.colors[0], points: rows.map((r) => ({ x: H.d(r.month_start), y: +r.avg_resolution_hours })) }], { fmt: d3.format('.0f'), yMin: 0, label: 'Average resolution hours per month' });
  });
  dash.draw('ch_cs_sla', (el) => {
    if (!H.ok('kpi_service_dept_monthly', 'kpi_monthly')) return H.placeholder(el, ['kpi_service_dept_monthly', 'kpi_monthly']);
    el.classList.remove('dash-skeleton');
    const done = new Set(H.complete(dash.data('kpi_monthly').data).map((r) => r.month_start));
    const rows = dash.data('kpi_service_dept_monthly').data.filter((r) => done.has(r.month_start));
    const teams = [...new Set(rows.map((r) => r.dept_name))].sort();
    H.lines(el, teams.map((t, i) => ({ name: t.replace('Customer Service - ', ''), color: dash.colors[i], points: rows.filter((r) => r.dept_name === t).map((r) => ({ x: H.d(r.month_start), y: +r.service_sla_rate })) })),
      { cap: 1, fmt: d3.format('.0%'), ref: H.TARGETS.ssla, label: 'Service SLA compliance by team per month' });
  });
  dash.draw('ch_cs_rank', (el) => {
    if (!H.ok('cs_6m')) return H.placeholder(el, ['cs_6m']);
    el.classList.remove('dash-skeleton');
    H.barsH(el, dash.data('cs_6m').data.map((r) => ({ label: r.dept_name.replace('Customer Service - ', ''), value: r.service_sla_rate, bad: r.service_sla_rate < H.TARGETS.ssla,
      extra: [`CSAT 4–5: ${H.pct(r.csat_rate)}`, `Escalation: ${H.pct(r.escalation_rate)}`, `${H.int(r.requests)} requests`] })), { fmt: (v) => H.pct(v), ref: H.TARGETS.ssla, label: 'Service SLA by team, last six months' });
  });
  dash.draw('tb_cats', (tb) => {
    const d = dash.data('cat_12m');
    tb.replaceChildren();
    if (d.status !== 'ok') return;
    d.data.forEach((r) => {
      const tr = document.createElement('tr');
      [r.category, H.int(r.requests), H.pct(r.escalation_rate), H.pct(r.sla_breach_rate), H.num1(r.avg_resolution_hours), H.pct(r.csat_rate)].forEach((t) => { const td = document.createElement('td'); td.textContent = t; tr.append(td); });
      tb.append(tr);
    });
  });
})();
