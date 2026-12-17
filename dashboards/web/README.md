# Web dashboards (source)

Source of the published FinServe dashboards. The page runs inside Claude's dashboard runtime, which supplies `d3` and a small `dash` API
(`dash.data`, `dash.calc`, `dash.draw`) and loads the seven `data/tableau/kpi_*.csv` extracts as datasets, so these files are not a standalone site.

- `index.html` – layout, three tabs, KPI cards, chart containers
- `helpers.js` – formatting and reusable D3 charts (lines, bars, tooltips)
- `calcs.js` – every derived number (card values and changes, 3/6/12-month rollups), declared so each figure shows its inputs
- `draw.js` – one drawing per chart, card and table
- `tabs.js` – tab switching and print layout

To refresh after a pipeline run, re-upload the `kpi_*.csv` files to the dashboard's sources.
