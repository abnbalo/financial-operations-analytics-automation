// ---------- calcs ----------
const num = (v) => (v === null || v === undefined || v === '') ? null : +v;
const latestTwo = (rows) => {
  const c = rows.filter((r) => String(r.is_complete_month) === 'true').sort((a, b) => a.month_start < b.month_start ? -1 : 1);
  return [c[c.length - 1], c[c.length - 2]];
};
// Rates change by percentage points (difference); counts and money by percent (ratio).
const cardRow = (kpi, fmt, cur, prev, better) => ({ kpi, fmt, better, current: cur, prior: prev,
  change_type: fmt === 'pct' ? 'points' : 'percent',
  change: (cur == null || prev == null || prev === 0) ? null : (fmt === 'pct' ? cur - prev : cur / prev - 1) });

dash.calc('exec_cards', {
  title: 'Executive KPI cards', description: 'Latest complete month against the month before, from the monthly KPI file.',
  inputs: ['kpi_monthly'],
  fn: (monthly) => {
    const [c, p] = latestTwo(monthly);
    if (!c) return [];
    return [
      cardRow('transactions', 'int', num(c.transactions), num(p.transactions), 'up'),
      cardRow('success_rate', 'pct', num(c.success_rate), num(p.success_rate), 'up'),
      cardRow('operating_cost_gbp', 'gbp', num(c.operating_cost_gbp), num(p.operating_cost_gbp), 'down'),
      cardRow('csat_rate', 'pct', num(c.csat_rate), num(p.csat_rate), 'up'),
      cardRow('processing_sla_rate', 'pct', num(c.processing_sla_rate), num(p.processing_sla_rate), 'up'),
      cardRow('service_sla_rate', 'pct', num(c.service_sla_rate), num(p.service_sla_rate), 'up'),
      { ...cardRow('txn_growth_mom', 'pct', num(c.txn_growth_mom), num(p.txn_growth_mom), 'up'), change: null },
    ];
  },
});

dash.calc('ops_cards', {
  title: 'Operational KPI cards', description: 'Latest complete month against the month before; pending is all transactions still pending.',
  inputs: ['kpi_monthly', 'kpi_dept_monthly'],
  fn: (monthly, depts) => {
    const [c, p] = latestTwo(monthly);
    if (!c) return [];
    const perFte = (m) => {
      const rows = depts.filter((d) => d.month_start === m && num(d.txns_per_fte) > 0);
      const t = d3.sum(rows, (d) => num(d.transactions)), f = d3.sum(rows, (d) => num(d.transactions) / num(d.txns_per_fte));
      return f ? t / f : null;
    };
    return [
      cardRow('avg_processing_minutes', 'min', num(c.avg_processing_minutes), num(p.avg_processing_minutes), 'down'),
      cardRow('failed', 'int', num(c.failed), num(p.failed), 'down'),
      cardRow('failure_rate', 'pct', num(c.failure_rate), num(p.failure_rate), 'down'),
      cardRow('cost_per_completed_txn_gbp', 'gbp', num(c.cost_per_completed_txn_gbp), num(p.cost_per_completed_txn_gbp), 'down'),
      { kpi: 'pending', fmt: 'int', current: d3.sum(monthly, (r) => num(r.pending)), prior: null, change: null },
      cardRow('txns_per_fte', 'num1', perFte(c.month_start), perFte(p.month_start), 'up'),
    ];
  },
});

dash.calc('cs_cards', {
  title: 'Customer service KPI cards', description: 'Latest complete month against the month before; open complaints counts every complaint still open.',
  inputs: ['kpi_monthly', 'kpi_service_category_monthly'],
  fn: (monthly, cats) => {
    const [c, p] = latestTwo(monthly);
    if (!c) return [];
    const m = (month, f) => d3.sum(cats.filter((r) => r.month_start === month), f);
    const compEsc = (month) => { const r = cats.find((x) => x.month_start === month && x.category === 'Complaint'); return r ? num(r.escalated) / num(r.requests) : null; };
    return [
      cardRow('service_requests', 'int', num(c.service_requests), num(p.service_requests), 'none'),
      cardRow('avg_resolution_hours', 'hrs', num(c.avg_resolution_hours), num(p.avg_resolution_hours), 'down'),
      cardRow('sla_breaches', 'int', m(c.month_start, (r) => num(r.sla_breaches)), m(p.month_start, (r) => num(r.sla_breaches)), 'down'),
      { kpi: 'open_complaints', fmt: 'int', current: d3.sum(cats.filter((r) => r.category === 'Complaint'), (r) => num(r.still_open)), prior: null, change: null },
      cardRow('csat_rate', 'pct', num(c.csat_rate), num(p.csat_rate), 'up'),
      cardRow('complaint_escalation_rate', 'pct', compEsc(c.month_start), compEsc(p.month_start), 'down'),
    ];
  },
});

dash.calc('region_rank', {
  title: 'Failure rate by region, last 3 months', description: 'Failed ÷ transactions per region over the last three complete months.',
  inputs: ['kpi_region_monthly', 'kpi_monthly'],
  fn: (regions, monthly) => {
    const months = monthly.filter((r) => String(r.is_complete_month) === 'true').map((r) => r.month_start).sort().slice(-3);
    return d3.rollups(regions.filter((r) => months.includes(r.month_start) && r.region !== 'Unknown'), (v) => ({
      transactions: d3.sum(v, (r) => +r.transactions), failed: d3.sum(v, (r) => +r.failed) }), (r) => r.region)
      .map(([region, a]) => ({ region, transactions: a.transactions, failed: a.failed, failure_rate: a.failed / a.transactions }))
      .sort((a, b) => b.failure_rate - a.failure_rate);
  },
});

dash.calc('headline', {
  title: 'Headline sentence figures', description: 'Latest month volume and success, worst region (3 months) and worst service team (6 months).',
  inputs: ['kpi_monthly', 'region_rank', 'cs_6m'],
  fn: (monthly, regionRank, cs6) => {
    const [c] = latestTwo(monthly);
    if (!c || !regionRank || !regionRank.length || !cs6 || !cs6.length) return [];
    const top = regionRank[0], rest = regionRank.slice(1);
    const worst = cs6.slice().sort((a, b) => a.service_sla_rate - b.service_sla_rate)[0];
    return [{ month_label: d3.utcFormat('%B %Y')(d3.utcParse('%Y-%m-%d')(c.month_start)), transactions: num(c.transactions), success_rate: num(c.success_rate),
      top_region: top.region, top_rate: top.failure_rate,
      rest_rate: d3.sum(rest, (r) => r.failed) / d3.sum(rest, (r) => r.transactions),
      worst_cs: worst.dept_name, worst_cs_sla: worst.service_sla_rate }];
  },
});

dash.calc('dept_6m', {
  title: 'Processing departments, last 6 months', description: 'Totals and weighted rates for each processing department over the last six complete months.',
  inputs: ['kpi_dept_monthly', 'kpi_monthly'],
  fn: (depts, monthly) => {
    const months = monthly.filter((r) => String(r.is_complete_month) === 'true').map((r) => r.month_start).sort().slice(-6);
    return d3.rollups(depts.filter((d) => months.includes(d.month_start)), (v) => {
      const t = d3.sum(v, (r) => +r.transactions), fin = d3.sum(v, (r) => +r.transactions - +r.pending);
      return {
        transactions: t,
        failure_rate: d3.sum(v, (r) => +r.failed) / fin,
        processing_sla_rate: d3.sum(v, (r) => +r.processing_sla_rate * (+r.transactions - +r.pending)) / fin,
        avg_processing_minutes: d3.sum(v, (r) => +r.avg_processing_minutes * (+r.transactions - +r.pending)) / fin,
        cost_per_txn_gbp: d3.sum(v, (r) => +r.cost_gbp) / t,
        txns_per_fte: d3.mean(v, (r) => +r.txns_per_fte),
      };
    }, (d) => d.dept_name).map(([dept_name, a]) => ({ dept_name, ...a })).sort((a, b) => a.processing_sla_rate - b.processing_sla_rate);
  },
});

dash.calc('cs_6m', {
  title: 'Service teams, last 6 months', description: 'Service SLA, CSAT and escalation per customer service team over the last six complete months, weighted by requests.',
  inputs: ['kpi_service_dept_monthly', 'kpi_monthly'],
  fn: (cs, monthly) => {
    const months = monthly.filter((r) => String(r.is_complete_month) === 'true').map((r) => r.month_start).sort().slice(-6);
    return d3.rollups(cs.filter((d) => months.includes(d.month_start)), (v) => {
      const n = d3.sum(v, (r) => +r.requests);
      return { requests: n,
        service_sla_rate: d3.sum(v, (r) => +r.service_sla_rate * +r.requests) / n,
        csat_rate: d3.sum(v, (r) => +r.csat_rate * +r.requests) / n,
        escalation_rate: d3.sum(v, (r) => +r.escalation_rate * +r.requests) / n };
    }, (d) => d.dept_name).map(([dept_name, a]) => ({ dept_name, ...a })).sort((a, b) => a.service_sla_rate - b.service_sla_rate);
  },
});

dash.calc('cost_growth', {
  title: 'Cost growth by category', description: 'Jun–Nov 2026 cost against Jun–Nov 2025 for each category, with transaction volume growth.',
  inputs: ['kpi_cost_category_monthly', 'kpi_monthly'],
  fn: (costs, monthly) => {
    const inP = (m, y) => m >= `${y}-06-01` && m <= `${y}-11-01`;
    const vol = (y) => d3.sum(monthly.filter((r) => inP(r.month_start, y)), (r) => +r.transactions);
    const volume_growth = vol(2026) / vol(2025) - 1;
    return d3.rollups(costs, (v) => d3.sum(v.filter((r) => inP(r.month_start, 2026)), (r) => +r.cost_gbp) / d3.sum(v.filter((r) => inP(r.month_start, 2025)), (r) => +r.cost_gbp) - 1, (r) => r.category)
      .map(([category, cost_growth]) => ({ category, cost_growth, volume_growth })).sort((a, b) => b.cost_growth - a.cost_growth);
  },
});

dash.calc('exc_mix', {
  title: 'Exception mix Jun–Dec 2026', description: 'Share of processing exceptions by type since June 2026, North against other regions.',
  inputs: ['kpi_exceptions_monthly'],
  fn: (exc) => {
    const rows = exc.filter((r) => r.month_start >= '2026-06-01');
    const tot = d3.rollup(rows, (v) => d3.sum(v, (r) => +r.exceptions), (r) => r.area);
    return d3.rollups(rows, (v) => d3.sum(v, (r) => +r.exceptions), (r) => r.exception_type, (r) => r.area)
      .map(([exception_type, a]) => { const m = new Map(a); return { exception_type,
        north_share: (m.get('North') || 0) / tot.get('North'), other_share: (m.get('Other regions') || 0) / tot.get('Other regions') }; })
      .sort((a, b) => b.north_share - a.north_share);
  },
});

dash.calc('cat_12m', {
  title: 'Request categories, last 12 months', description: 'Requests, escalation, SLA breach, resolution time and CSAT per category over the last twelve complete months.',
  inputs: ['kpi_service_category_monthly', 'kpi_monthly'],
  fn: (cats, monthly) => {
    const months = monthly.filter((r) => String(r.is_complete_month) === 'true').map((r) => r.month_start).sort().slice(-12);
    return d3.rollups(cats.filter((r) => months.includes(r.month_start)), (v) => ({
      requests: d3.sum(v, (r) => +r.requests),
      escalation_rate: d3.sum(v, (r) => +r.escalated) / d3.sum(v, (r) => +r.requests),
      sla_breach_rate: d3.sum(v, (r) => +r.sla_breaches) / d3.sum(v, (r) => +r.resolved_valid),
      avg_resolution_hours: d3.sum(v, (r) => +r.resolution_hours_sum) / d3.sum(v, (r) => +r.resolved_valid),
      csat_rate: d3.sum(v, (r) => +r.csat_satisfied) / d3.sum(v, (r) => +r.csat_responses),
    }), (r) => r.category).map(([category, a]) => ({ category, ...a })).sort((a, b) => b.escalation_rate - a.escalation_rate);
  },
});

