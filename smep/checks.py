"""Data-quality checks on the flat tables.

Errors are problems that make a number wrong. Warnings are things a person
should look at. Every finding names the table and record so it can be fixed
at the source.
"""
from __future__ import annotations

import re

import pandas as pd


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def run_checks(t: dict[str, pd.DataFrame], recon: pd.DataFrame, act: pd.DataFrame,
               appr: pd.DataFrame, as_of) -> pd.DataFrame:
    f = []

    def add(check, severity, table, record, detail):
        f.append({"check": check, "severity": severity, "table": table, "record": record, "detail": detail})

    items = t["items"]
    item_ids = set(items["item_id"])
    unit_of = items.drop_duplicates("item_id").set_index("item_id")["unit"]
    projects = set(t["projects"]["project_no"])

    # 1. Links between tables
    links = [
        ("activities", "project_no", projects),
        ("boq_lines", "item_id", item_ids),
        ("diary_progress", "activity_id", set(t["activities"]["activity_id"])),
        ("diary_consumption", "item_id", item_ids),
        ("request_lines", "item_id", item_ids),
        ("po_lines", "item_id", item_ids),
        ("purchase_orders", "supplier_id", set(t["suppliers"]["supplier_id"])),
        ("projects", "budget_code", set(t["budget_codes"]["budget_code"])),
        ("user_projects", "project_no", projects),
    ]
    for table, col, valid in links:
        bad = t[table][~t[table][col].isin(valid)]
        for r in bad.itertuples():
            rec = getattr(r, "request_id", None) or getattr(r, "project_no", None) or getattr(r, "po_no", "")
            add("Broken link", "error", table, rec, f"{col} '{getattr(r, col)}' does not exist")

    # 2. Activity weights must add up to 100%
    w = t["activities"].groupby("project_no")["weight_pct"].sum()
    for pno, total in w[w != 100].items():
        add("Weights not 100%", "error", "activities", pno,
            f"Activity weights add up to {total}%, so the project can never show 100% complete")

    # 3. Units must match the item list
    for table in ["boq_lines", "diary_consumption", "request_lines", "po_lines"]:
        df = t[table]
        df = df[df["item_id"].isin(unit_of.index)]
        bad = df[df["unit"] != df["item_id"].map(unit_of)]
        for r in bad.itertuples():
            rec = getattr(r, "project_no", None) or getattr(r, "request_id", None) or getattr(r, "po_no", "")
            add("Unit mismatch", "error", table, rec,
                f"{r.item_id} recorded in '{r.unit}' but the item list uses '{unit_of[r.item_id]}'")

    # 4. Diary entries only by engineers attached to the project
    team = set(zip(t["project_site_engineers"]["project_no"], t["project_site_engineers"]["email"]))
    for r in t["diary"].itertuples():
        if (r.project_no, r.by) not in team:
            add("Diary by unassigned engineer", "error", "diary", r.diary_id,
                f"{r.by} is not attached to {r.project_no}")

    # 5. Near-duplicate items
    seen = {}
    for r in items.itertuples():
        key = _norm(r.name)
        if key in seen:
            add("Duplicate item", "warning", "items", r.item_id, f"Looks like a duplicate of {seen[key]} ('{r.name}')")
        else:
            seen[key] = r.item_id

    # 6. Warehouse balance must match the rebuilt ledger
    for r in recon[recon["difference"].abs() > 0.01].itertuples():
        add("Stock does not reconcile", "error", "warehouse_stock", r.item_id,
            f"System shows {r.system_balance:g}, movements add up to {r.rebuilt_balance:g} (difference {r.difference:+g})")

    # 7. Purchase orders: no dispatch after expiry, no dispatch beyond the ordered quantity
    po = t["purchase_orders"].set_index("po_no")
    pdl = t["po_dispatch_lines"].join(po["expiry_date"], on="po_no")
    for r in pdl[pdl["dispatch_date"] > pdl["expiry_date"]].itertuples():
        add("Dispatch from expired PO", "error", "po_dispatch_lines", r.po_no,
            f"{r.item_id} dispatched on {r.dispatch_date}, PO expired {r.expiry_date} (request {r.request_id})")
    sent = t["po_dispatch_lines"].groupby(["po_no", "item_id"])["qty"].sum()
    ordered = t["po_lines"].set_index(["po_no", "item_id"])["qty"]
    over = (sent - ordered).dropna()
    for (po_no, item), extra in over[over > 0.01].items():
        add("PO over-dispatched", "error", "po_dispatch_lines", po_no, f"{item} dispatched {extra:g} above the ordered quantity")

    # 8. Warnings for people to follow up
    for r in act[act["overrun"]].itertuples():
        add("Activity overrun", "warning", "activities", r.activity_id,
            f"{r.done_qty:g} {r.unit} done against {r.planned_qty:g} planned ({r.activity_pct:g}%)")
    pending = appr[appr["decided_on"].isna()]
    for r in pending.itertuples():
        add("Waiting for approval", "warning", "requests", r.request_id,
            f"Submitted {r.created_on}, still waiting for {r.approver}")

    out = pd.DataFrame(f, columns=["check", "severity", "table", "record", "detail"])
    return out.sort_values(["severity", "check"]).reset_index(drop=True)
