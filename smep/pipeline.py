"""Run the whole pipeline: generate (optional) -> flatten -> rules -> checks -> forecast -> report.

    python -m smep.pipeline              # use the JSON already in data/raw
    python -m smep.pipeline --generate   # regenerate the fictional data first
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import date
from pathlib import Path

from . import checks, forecast, generate, report, rules
from .flatten import build_tables, write_tables

ROOT = Path(__file__).resolve().parent.parent
RAW, PROCESSED, OUTPUTS, DOCS = ROOT / "data/raw", ROOT / "data/processed", ROOT / "data/outputs", ROOT / "docs"


def export_date(raw: Path) -> date:
    with open(raw / "projects.json") as f:
        return date.fromisoformat(json.load(f)["meta"]["exported_on"])


def run(regenerate: bool = False) -> dict:
    if regenerate or not (RAW / "projects.json").exists():
        generate.main(str(RAW))
    as_of = export_date(RAW)

    t = build_tables(RAW)
    manifest = write_tables(t, PROCESSED)

    act = rules.activity_progress(t)
    progress = rules.project_progress(t, as_of)
    boq = rules.boq_vs_actual(t, progress)
    ledger = rules.stock_ledger(t)
    recon = rules.stock_reconciliation(t, ledger)
    variance = rules.stocktake_variance(t)
    appr = rules.approvals(t)
    start = date.fromisoformat(t["warehouse_stock"]["opening_date"].iloc[0])
    digest_log = rules.approval_digest_log(appr, start, as_of)
    digest = rules.digest_email(digest_log, appr, t["users"], as_of.isoformat())
    partials = rules.partial_deliveries(t)
    leads = rules.restock_lead_times(t)
    pos = rules.po_status(t, as_of)
    fc = forecast.runout_forecast(ledger, recon, leads, forecast.open_restock_lines(t), as_of)
    findings = checks.run_checks(t, recon, act, appr, as_of)

    outputs = {
        "activity_progress": act, "project_progress": progress, "boq_vs_actual": boq,
        "stock_ledger": ledger, "stock_reconciliation": recon, "stocktake_variance": variance,
        "approvals": appr, "approval_digest_log": digest_log, "partial_deliveries": partials,
        "restock_lead_times": leads, "po_status": pos, "runout_forecast": fc, "data_quality": findings,
    }
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    for name, df in outputs.items():
        df.to_csv(OUTPUTS / f"{name}.csv", index=False)
    (OUTPUTS / "outbox").mkdir(exist_ok=True)
    (OUTPUTS / "outbox" / f"approval_digest_{as_of.isoformat()}.txt").write_text(digest + "\n")

    report.build(DOCS, as_of, t, outputs, digest, manifest)
    app_data = DOCS / "app" / "data"  # the interactive demo reads the same JSON exports
    app_data.mkdir(parents=True, exist_ok=True)
    for f in RAW.glob("*.json"):
        shutil.copy(f, app_data / f.name)

    n_err = int((findings["severity"] == "error").sum())
    print(f"As of {as_of}: {len(manifest)} tables, {int(manifest['rows'].sum())} rows; "
          f"{n_err} data errors, {len(findings) - n_err} warnings. Dashboard: docs/index.html")
    return outputs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--generate", action="store_true", help="regenerate the fictional JSON exports first")
    run(regenerate=ap.parse_args().generate)


if __name__ == "__main__":
    main()
