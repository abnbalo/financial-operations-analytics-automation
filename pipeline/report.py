"""
report.py - automated Weekly Operations Performance Report
===========================================================
Reads the warehouse built by etl.py, recalculates KPIs for the latest complete
week, compares them with the previous week and the trailing 13-week average,
highlights departments missing their targets, writes rule-based insights and
recommendations, and saves the report as Markdown and HTML.
"""
from __future__ import annotations

import html
import logging
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "weekly"
log = logging.getLogger("finserve.report")

# Performance targets agreed in the BRD (docs/01_business_requirements.md, section 6)
TARGETS = {
    "success_rate": 0.975,          # >= 97.5% of finalised transactions succeed
    "failure_rate": 0.025,          # department failure rate <= 2.5%
    "processing_sla_rate": 0.95,    # >= 95% processed within department SLA
    "service_sla_rate": 0.90,       # >= 90% of service requests resolved within SLA
    "csat_rate": 0.80,              # >= 80% of CSAT responses are 4 or 5
}

WEEK_SQL = """
WITH t AS (
  SELECT week_start,
         COUNT(*) AS transactions,
         COUNT(*) FILTER (WHERE status='Completed') AS completed,
         COUNT(*) FILTER (WHERE status='Failed') AS failed,
         COUNT(*) FILTER (WHERE status='Pending') AS pending,
         COUNT(*) FILTER (WHERE status<>'Pending') AS finalised,
         AVG(processing_minutes) FILTER (WHERE status<>'Pending') AS avg_processing_minutes,
         AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END) FILTER (WHERE within_sla IS NOT NULL) AS processing_sla_rate
  FROM fact_transactions GROUP BY 1),
s AS (
  SELECT week_start,
         COUNT(*) AS service_requests,
         COUNT(*) FILTER (WHERE category='Complaint') AS complaints,
         COUNT(*) FILTER (WHERE escalated) AS escalations,
         AVG(CASE WHEN sla_met THEN 1.0 ELSE 0.0 END) FILTER (WHERE sla_met IS NOT NULL) AS service_sla_rate,
         AVG(resolution_hours) AS avg_resolution_hours,
         AVG(CASE WHEN csat_score>=4 THEN 1.0 ELSE 0.0 END) FILTER (WHERE csat_score IS NOT NULL) AS csat_rate
  FROM fact_service_requests GROUP BY 1)
SELECT t.*, t.completed::DOUBLE/NULLIF(t.finalised,0) AS success_rate,
       s.service_requests, s.complaints, s.escalations, s.service_sla_rate, s.avg_resolution_hours, s.csat_rate
FROM t LEFT JOIN s USING (week_start) ORDER BY week_start
"""

KPI_ROWS = [  # key, label, format, higher_is_better
    ("transactions", "Transactions processed", "{:,.0f}", None),
    ("success_rate", "Transaction success rate", "{:.1%}", True),
    ("failed", "Failed transactions", "{:,.0f}", False),
    ("pending", "Outstanding (pending) transactions", "{:,.0f}", False),
    ("avg_processing_minutes", "Average processing time (min)", "{:.1f}", False),
    ("processing_sla_rate", "Processing SLA compliance", "{:.1%}", True),
    ("service_requests", "Service requests opened", "{:,.0f}", None),
    ("service_sla_rate", "Service SLA compliance (resolved)", "{:.1%}", True),
    ("avg_resolution_hours", "Average resolution time (hrs)", "{:.1f}", False),
    ("csat_rate", "Customer satisfaction (CSAT 4-5)", "{:.1%}", True),
    ("escalations", "Escalated requests", "{:,.0f}", False),
]


def _fmt(v, f):
    return "n/a" if v is None or pd.isna(v) else f.format(v)


def _arrow(cur, prev, better):
    if pd.isna(cur) or pd.isna(prev) or prev == 0:
        return ""
    ch = cur / prev - 1
    sym = "▲" if ch > 0.0005 else ("▼" if ch < -0.0005 else "▬")
    if better is None or sym == "▬":
        tone = ""
    else:
        tone = " ✅" if (ch > 0) == better else " ⚠️"
    return f"{sym} {ch:+.1%}{tone}"


def build(con: duckdb.DuckDBPyConnection, run_id: str, dq_summary: pd.DataFrame) -> Path:
    weeks = con.execute(WEEK_SQL).df()
    # latest complete week = latest Monday with 7 days of data
    max_day = con.execute("SELECT MAX(txn_date) FROM fact_transactions").fetchone()[0]
    complete = weeks[pd.to_datetime(weeks.week_start) + pd.Timedelta(days=6) <= pd.Timestamp(max_day)]
    cur = complete.iloc[-1]
    prev = complete.iloc[-2]
    trail = complete.iloc[-14:-1]
    wk = pd.Timestamp(cur.week_start)
    wk_end = wk + pd.Timedelta(days=6)
    period = f"{wk.day} {wk:%B %Y} – {wk_end.day} {wk_end:%B %Y}"
    params = [cur.week_start]

    region = con.execute("""
        SELECT region, COUNT(*) AS transactions,
               COUNT(*) FILTER (WHERE status='Failed') AS failed,
               COUNT(*) FILTER (WHERE status='Failed')::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE status<>'Pending'),0) AS failure_rate,
               AVG(processing_minutes) FILTER (WHERE status<>'Pending') AS avg_minutes,
               AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END) FILTER (WHERE within_sla IS NOT NULL) AS sla_rate
        FROM fact_transactions WHERE week_start = ? AND region <> 'Unknown'
        GROUP BY 1 ORDER BY failure_rate DESC""", params).df()

    # Departments missing targets: assessed on trailing 4 weeks for statistical stability
    dept_proc = con.execute("""
        SELECT d.dept_name, COUNT(*) AS transactions,
               COUNT(*) FILTER (WHERE status='Failed')::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE status<>'Pending'),0) AS failure_rate,
               AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END) FILTER (WHERE within_sla IS NOT NULL) AS sla_rate
        FROM fact_transactions t JOIN dim_department d ON d.dept_id = t.processing_dept_id
        WHERE week_start BETWEEN ?::DATE - INTERVAL 21 DAY AND ? AND d.processing_sla_minutes IS NOT NULL
        GROUP BY 1 ORDER BY sla_rate""", params * 2).df()
    dept_srv = con.execute("""
        SELECT d.dept_name, COUNT(*) AS requests,
               AVG(CASE WHEN sla_met THEN 1.0 ELSE 0.0 END) FILTER (WHERE sla_met IS NOT NULL) AS sla_rate,
               AVG(CASE WHEN csat_score>=4 THEN 1.0 ELSE 0.0 END) FILTER (WHERE csat_score IS NOT NULL) AS csat_rate,
               AVG(CASE WHEN escalated THEN 1.0 ELSE 0.0 END) AS escalation_rate
        FROM fact_service_requests r JOIN dim_department d USING (dept_id)
        WHERE week_start BETWEEN ?::DATE - INTERVAL 21 DAY AND ?
        GROUP BY 1 ORDER BY sla_rate""", params * 2).df()

    misses = []
    for r in dept_proc.itertuples():
        why = []
        if r.sla_rate < TARGETS["processing_sla_rate"]:
            why.append(f"processing SLA {r.sla_rate:.1%} (target ≥{TARGETS['processing_sla_rate']:.0%})")
        if r.failure_rate > TARGETS["failure_rate"]:
            why.append(f"failure rate {r.failure_rate:.1%} (target ≤{TARGETS['failure_rate']:.1%})")
        if why:
            misses.append((r.dept_name, "; ".join(why)))
    for r in dept_srv.itertuples():
        why = []
        if r.sla_rate < TARGETS["service_sla_rate"]:
            why.append(f"service SLA {r.sla_rate:.1%} (target ≥{TARGETS['service_sla_rate']:.0%})")
        if r.csat_rate < TARGETS["csat_rate"]:
            why.append(f"CSAT {r.csat_rate:.1%} (target ≥{TARGETS['csat_rate']:.0%})")
        if why:
            misses.append((r.dept_name, "; ".join(why)))

    exc = con.execute("""
        SELECT exception_type, COUNT(*) AS n FROM fact_exceptions e
        JOIN fact_transactions t USING (transaction_id)
        WHERE t.week_start BETWEEN ?::DATE - INTERVAL 21 DAY AND ? GROUP BY 1 ORDER BY n DESC""", params * 2).df()

    # ---------------- rule-based insights ----------------
    insights, recs = [], []
    if len(region) > 1:
        top = region.iloc[0]
        others = region.iloc[1:]
        other_rate = others.failed.sum() / max(others.transactions.sum() - 0, 1)
        if top.failure_rate > 1.5 * other_rate:
            insights.append(f"Transaction failure rate is highest in the **{top.region}** region "
                            f"({top.failure_rate:.1%} vs {other_rate:.1%} across other regions), and its average "
                            f"processing time is {top.avg_minutes:.1f} min.")
            recs.append(f"Prioritise a root-cause review of processing failures in the {top.region} region; "
                        f"introduce automated exception alerts when its daily failure rate exceeds "
                        f"{TARGETS['failure_rate']:.1%}.")
    if len(exc):
        insights.append(f"The most common processing exception over the last four weeks was "
                        f"**{exc.iloc[0].exception_type}** ({int(exc.iloc[0].n)} of {int(exc.n.sum())}).")
        if exc.iloc[0].exception_type == "System Timeout":
            recs.append("Escalate system-timeout exceptions to IT Operations with a capacity and integration review.")
    worst_srv = dept_srv.iloc[0] if len(dept_srv) else None
    if worst_srv is not None and worst_srv.sla_rate < TARGETS["service_sla_rate"]:
        insights.append(f"**{worst_srv.dept_name}** has the lowest service SLA compliance over four weeks "
                        f"({worst_srv.sla_rate:.1%}), with an escalation rate of {worst_srv.escalation_rate:.1%}.")
        recs.append(f"Review staffing and case routing in {worst_srv.dept_name}; consider an SLA-breach early-warning "
                    f"queue at 75% of the SLA window.")
    t13 = trail.avg_processing_minutes.mean()
    if cur.avg_processing_minutes > 1.1 * t13:
        insights.append(f"Average processing time ({cur.avg_processing_minutes:.1f} min) is "
                        f"{cur.avg_processing_minutes / t13 - 1:.0%} above the 13-week average ({t13:.1f} min).")
    if not insights:
        insights.append("All monitored KPIs are within tolerance this week.")

    # ---------------- render ----------------
    rows = []
    for key, label, f, better in KPI_ROWS:
        rows.append((label, _fmt(cur[key], f), _fmt(prev[key], f), _fmt(trail[key].mean(), f),
                     _arrow(cur[key], prev[key], better)))

    dq_total = int(dq_summary["records"].sum()) if len(dq_summary) else 0
    md = [f"# Weekly Operations Performance Report",
          f"**FinServe Solutions** · Reporting period: **{period}** · Generated automatically (run `{run_id}`)",
          "", "> Synthetic data for a fictional company. Figures are produced by the project pipeline, not by a real business.",
          "", "## 1. Headline KPIs", "",
          "| KPI | This week | Previous week | 13-week avg | Change vs prev. |", "|---|---:|---:|---:|---|"]
    md += [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in rows]
    md += ["", "*Service SLA and resolution time cover requests already resolved; requests opened late in the week may still be open.*",
           "", "## 2. Regional performance (this week)", "",
           "| Region | Transactions | Failed | Failure rate | Avg processing (min) | Processing SLA |", "|---|---:|---:|---:|---:|---:|"]
    md += [f"| {r.region} | {r.transactions:,} | {r.failed:,} | {r.failure_rate:.1%} | {r.avg_minutes:.1f} | {r.sla_rate:.1%} |"
           for r in region.itertuples()]
    md += ["", "## 3. Departments missing performance targets (trailing 4 weeks)", ""]
    if misses:
        md += ["| Department | Target missed |", "|---|---|"] + [f"| {d} | {w} |" for d, w in misses]
    else:
        md += ["All departments met their targets."]
    md += ["", "## 4. Insights", ""] + [f"- {i}" for i in insights]
    md += ["", "## 5. Recommendations", ""] + [f"{n}. {r}" for n, r in enumerate(recs, 1)]
    md += ["", "## 6. Data quality and processing log (this run)", "",
           f"{dq_total:,} records were removed, rejected, corrected or flagged by validation rules. "
           "Rejected records are held in `data/rejected/` for review.", "",
           "| Rule | Description | Action | Records |", "|---|---|---|---:|"]
    md += [f"| {r.rule_id} | {r.rule_name} | {r.action} | {r.records:,} |" for r in dq_summary.itertuples()]
    md_text = "\n".join(md) + "\n"

    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"weekly_report_{wk:%Y-%m-%d}"
    md_path = OUT / f"{stem}.md"
    md_path.write_text(md_text, encoding="utf-8")
    (OUT / f"{stem}.html").write_text(_to_html(md_text, period), encoding="utf-8")
    log.info("  weekly report written: %s (.md/.html)", stem)
    return md_path


def _to_html(md_text: str, period: str) -> str:
    """Minimal Markdown -> HTML (tables, headings, lists, bold) with no external dependencies."""
    import re
    out, in_table, in_list = [], False, None
    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    for line in md_text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-:"):
                continue
            if not in_table:
                out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr></thead><tbody>")
                in_table = True
            else:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</tbody></table>"); in_table = False
        m_ul, m_ol = line.startswith("- "), re.match(r"^\d+\. ", line)
        kind = "ul" if m_ul else ("ol" if m_ol else None)
        if in_list and kind != in_list:
            out.append(f"</{in_list}>"); in_list = None
        if kind:
            if not in_list:
                out.append(f"<{kind}>"); in_list = kind
            item = re.sub(r"^(- |\d+\. )", "", line)
            out.append(f"<li>{inline(item)}</li>")
        elif line.startswith("# "):
            out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("> "):
            out.append(f"<p class='note'>{inline(line[2:])}</p>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    if in_table: out.append("</tbody></table>")
    if in_list: out.append(f"</{in_list}>")
    css = """body{font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;max-width:960px;margin:32px auto;padding:0 20px;color:#1f2933}
h1{color:#0b3a5b;margin-bottom:4px}h2{color:#0b3a5b;border-bottom:2px solid #e3e8ee;padding-bottom:4px;margin-top:32px}
table{border-collapse:collapse;width:100%;margin:8px 0}th,td{padding:6px 10px;border-bottom:1px solid #e3e8ee;text-align:left}
th{background:#f3f6f9}td:not(:first-child){text-align:right}.note{background:#fff8e6;padding:8px 12px;border-left:4px solid #f0b429;font-size:13px}
code{background:#f3f6f9;padding:1px 4px;border-radius:3px}"""
    return f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Weekly Operations Report – {html.escape(period)}</title><style>{css}</style></head><body>{''.join(out)}</body></html>"
