"""Turn the nested JSON exports into flat, linked CSV tables.

`unnest` is the reusable part: it walks down one nested list after another and
carries the parent keys along, so every child row can be joined back to its
parent. The TABLES spec below says which nested lists become which tables.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def load(raw_dir: Path, name: str):
    with open(Path(raw_dir) / f"{name}.json") as f:
        return json.load(f)["records"]


def scalars(rec: dict) -> dict:
    """Keep only the plain fields of a record (drop nested lists and objects)."""
    return {k: v for k, v in rec.items() if not isinstance(v, (list, dict))}


def unnest(records: list[dict], levels: list[dict]) -> list[dict]:
    """Flatten nested lists level by level.

    Each level is {"key": <list field>, "carry": {<new name>: <parent field>}, "value": <name>}.
    "carry" copies fields from the parent row into each child row.
    "value" is only needed when the list holds plain values (for example a list of emails).
    """
    rows = records
    for lvl in levels:
        out = []
        for parent in rows:
            for child in parent.get(lvl["key"]) or []:
                row = {new: parent.get(old) for new, old in lvl.get("carry", {}).items()}
                if isinstance(child, dict):
                    row.update(child)
                else:
                    row[lvl["value"]] = child
                out.append(row)
        rows = out
    return [scalars(r) for r in rows]


def build_tables(raw_dir: Path) -> dict[str, pd.DataFrame]:
    users = load(raw_dir, "users")
    items = load(raw_dir, "items")
    suppliers = load(raw_dir, "suppliers")
    budget_codes = load(raw_dir, "budget_codes")
    projects = load(raw_dir, "projects")
    pos = load(raw_dir, "purchase_orders")
    requests = load(raw_dir, "requests")
    warehouse = load(raw_dir, "warehouse")

    p = {"project_no": "project_no"}
    t: dict[str, list[dict]] = {
        "users": [scalars(u) for u in users],
        "user_projects": unnest(users, [{"key": "projects", "carry": {"email": "email"}}]),
        "items": items,
        "suppliers": suppliers,
        "budget_codes": budget_codes,
        "projects": [scalars(x) for x in projects],
        "project_files": unnest(projects, [{"key": "files", "carry": p}]),
        "project_site_engineers": unnest(projects, [{"key": "site_engineers", "carry": p, "value": "email"}]),
        "activities": unnest(projects, [{"key": "activities", "carry": p}]),
        "boq_lines": unnest(projects, [{"key": "boq", "carry": p}]),
        "diary": [dict(scalars(d), project_no=x["project_no"], photo_count=len(d["photos"]))
                  for x in projects for d in x["site_diary"]],
        "diary_progress": unnest(projects, [
            {"key": "site_diary", "carry": p},
            {"key": "progress", "carry": {"project_no": "project_no", "diary_id": "diary_id", "date": "date", "by": "by"}}]),
        "diary_consumption": unnest(projects, [
            {"key": "site_diary", "carry": p},
            {"key": "consumed", "carry": {"project_no": "project_no", "diary_id": "diary_id", "date": "date"}}]),
        "diary_photos": unnest(projects, [
            {"key": "site_diary", "carry": p},
            {"key": "photos", "carry": {"project_no": "project_no", "diary_id": "diary_id"}, "value": "photo_file"}]),
        "purchase_orders": [scalars(x) for x in pos],
        "po_lines": unnest(pos, [{"key": "items", "carry": {"po_no": "po_no"}}]),
        "po_dispatch_lines": unnest(pos, [
            {"key": "dispatches", "carry": {"po_no": "po_no"}},
            {"key": "lines", "carry": {"po_no": "po_no", "dispatch_date": "dispatch_date", "request_id": "request_id"}}]),
        "requests": [scalars(x) for x in requests],
        "request_lines": unnest(requests, [{"key": "lines", "carry": {"request_id": "request_id"}}]),
        "request_history": unnest(requests, [{"key": "history", "carry": {"request_id": "request_id"}}]),
        "request_dispatch_lines": unnest(requests, [
            {"key": "dispatches", "carry": {"request_id": "request_id"}},
            {"key": "lines", "carry": {"request_id": "request_id", "dispatch_date": "date", "dispatched_by": "by", "source": "source"}}]),
        "warehouse_stock": [dict(s, warehouse=warehouse["name"], opening_date=warehouse["opening_date"]) for s in warehouse["stock"]],
        "stock_take_lines": unnest(warehouse["stock_takes"], [
            {"key": "lines", "carry": {"stock_take_id": "stock_take_id", "date": "date", "counted_by": "counted_by"}}]),
    }
    return {name: pd.DataFrame(rows) for name, rows in t.items()}


def write_tables(tables: dict[str, pd.DataFrame], out_dir: Path) -> pd.DataFrame:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
        manifest.append({"table": name, "rows": len(df), "columns": len(df.columns)})
    m = pd.DataFrame(manifest)
    m.to_csv(out_dir / "_manifest.csv", index=False)
    return m
