# Case study (for LinkedIn and the portfolio page)

*About 280 words. Replace the bracketed parts, and attach two dashboard screenshots.*

---

**I automated a bank's weekly operations reporting (in simulation) with £0 of software. Here's what the data showed.**

**The problem.** FinServe, a fictional financial services firm, built its weekly performance pack by hand from six exports. Departments reported different numbers, duplicates crept into totals, and problems surfaced weeks late.

**What I built.**
🔹 A Python ETL pipeline (with a KNIME visual equivalent) that pulls CSV, Excel and SQL sources, applies 25 documented validation rules and loads a DuckDB star schema
🔹 One SQL KPI layer that every report reads, so a KPI has a single definition
🔹 Three interactive dashboards: executive, operational efficiency and customer service
🔹 An automated weekly report that flags departments missing targets and writes recommendations
🔹 The full document set: BRD, stakeholder matrix, technical spec, data dictionary, SOP, data quality report and a managed change request

**What the analysis found** (synthetic data):
📉 One region failed 4.3% of transactions, 2.4× the rest of the company. Processing time there rose 48% in a year, and 60% of its exceptions were system timeouts, which points to a platform issue rather than staffing.
📉 One service team missed its SLA every month. The company average hid it until a stakeholder change request broke SLA down by team.
📉 A missed SLA cut satisfied customers from 91% to 39%.

**Results.** The full weekly run takes about 3 seconds, against [X] minutes when I did the same steps by hand ([Y]% less). Every run removes 816 re-sent duplicate payments and quarantines 348 invalid records with a reason.

**Tools:** Python · pandas · SQL (DuckDB/PostgreSQL syntax) · KNIME · Tableau Public · Task Scheduler · GitHub

🔗 Code and docs: [GitHub link]
🔗 Dashboards: [Tableau Public link]

#BusinessIntelligence #DataAnalytics #SQL #Tableau #ProcessAutomation #FinancialServices

---

**Notes before posting**
- Keep the word "synthetic" or "simulated" in the post.
- Fill in X and Y only from your own timing (`docs/10_automation_benchmark.md`).
- Mention Alteryx only as the tool your KNIME work maps to, not as one you've used.
