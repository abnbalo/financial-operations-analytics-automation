"""
run_pipeline.py - single entry point for the scheduled job
===========================================================
    python run_pipeline.py            # full run: ETL -> warehouse -> extracts -> weekly report
    python run_pipeline.py --no-report

Writes:
  logs/pipeline_<run_id>.log     human-readable execution log
  logs/pipeline_runs.jsonl       one JSON line per run (timings, row counts, status) for monitoring
  logs/benchmarks.csv            stage timings appended per run (automation benchmark evidence)
Exit code 0 = success, 1 = failure (so Task Scheduler / cron can alert on failure).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline import etl, report  # noqa: E402

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args()

    LOGS.mkdir(exist_ok=True)
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.FileHandler(LOGS / f"pipeline_{run_id}.log", encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])
    log = logging.getLogger("finserve")
    log.info("FinServe pipeline run %s started", run_id)
    ctx = etl.RunContext(run_id=run_id)
    started = datetime.now()
    t0 = time.perf_counter()
    status = "SUCCESS"
    try:
        con = etl.run(ctx)
        issues = pd.concat(ctx.issues, ignore_index=True) if ctx.issues else pd.DataFrame(
            columns=["rule_id", "rule_name", "action", "record_id"])
        dq = (issues.groupby(["rule_id", "rule_name", "action"], as_index=False)
              .agg(records=("record_id", "size")).sort_values("rule_id"))
        dq.to_csv(ROOT / "data" / "clean" / "dq_summary_latest.csv", index=False)
        if not args.no_report:
            log.info("STAGE 7 weekly report")
            t1 = time.perf_counter()
            report.build(con, run_id, dq)
            ctx.stage_seconds["5_report"] = round(time.perf_counter() - t1, 3)
    except Exception:  # noqa: BLE001
        status = "FAILED"
        log.error("Pipeline failed:\n%s", traceback.format_exc())
        con = None

    total = round(time.perf_counter() - t0, 3)
    rejected = sum(len(p) for parts in ctx.rejected.values() for p in parts)
    flagged = sum(len(i) for i in ctx.issues)
    record = {"run_id": run_id, "started_at": started.isoformat(timespec="seconds"),
              "finished_at": datetime.now().isoformat(timespec="seconds"), "status": status,
              "seconds_total": total, "stage_seconds": ctx.stage_seconds, "rows_in": ctx.rows_in,
              "rows_loaded": ctx.rows_out, "rows_rejected": rejected, "dq_issue_records": flagged,
              "files_ingested": ctx.files}
    with open(LOGS / "pipeline_runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    bench = pd.DataFrame([{"run_id": run_id, "status": status, "seconds_total": total, **ctx.stage_seconds}])
    bpath = LOGS / "benchmarks.csv"
    bench.to_csv(bpath, mode="a", header=not bpath.exists(), index=False)
    if con is not None:
        con.execute("INSERT INTO etl_run_log VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [run_id, started, datetime.now(), status, total, sum(ctx.rows_in.values()),
                     sum(ctx.rows_out.values()), rejected, flagged, ", ".join(f["file"] for f in ctx.files)])
        con.close()
    log.info("Run %s finished: %s in %.2fs (rows loaded %s, rejected %s, DQ issue records %s)",
             run_id, status, total, f"{sum(ctx.rows_out.values()):,}", f"{rejected:,}", f"{flagged:,}")
    return 0 if status == "SUCCESS" else 1


if __name__ == "__main__":
    sys.exit(main())
