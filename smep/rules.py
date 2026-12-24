"""Business rules that MERT ran for SMEP, rebuilt on the flat CSV tables.

Every function takes the dict of tables from flatten.build_tables and returns a
DataFrame, so each rule can be tested on its own.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

WEEKMASK = "1111011"  # Friday is the weekend day in Bangladesh


def workdays_between(a, b) -> int:
    return int(np.busday_count(pd.Timestamp(a).date(), pd.Timestamp(b).date(), weekmask=WEEKMASK))


def prices(t) -> pd.Series:
    return t["items"].drop_duplicates("item_id").set_index("item_id")["unit_price_bdt"]


# ---------------- projects ----------------
def activity_progress(t) -> pd.DataFrame:
    act = t["activities"].copy()
    done = t["diary_progress"].groupby("activity_id")["qty_done"].sum()
    act["done_qty"] = act["activity_id"].map(done).fillna(0).round(1)
    pct = act["done_qty"] / act["planned_qty"] * 100
    act["activity_pct"] = pct.round(1)
    act["contribution_pct"] = (pct.clip(upper=100) * act["weight_pct"] / 100).round(2)
    act["overrun"] = act["done_qty"] > act["planned_qty"] * 1.01  # more than 1% over plan
    return act


def project_costs(t) -> pd.DataFrame:
    price = prices(t)
    boq = t["boq_lines"].assign(cost=lambda d: d["qty"] * d["item_id"].map(price))
    use = t["diary_consumption"].assign(cost=lambda d: d["qty"] * d["item_id"].map(price))
    out = pd.DataFrame({
        "planned_cost_bdt": boq.groupby("project_no")["cost"].sum(),
        "actual_cost_bdt": use.groupby("project_no")["cost"].sum(),
    }).fillna(0)
    return out.round(0)


def project_progress(t, as_of: date) -> pd.DataFrame:
    ap = activity_progress(t)
    pr = t["projects"][["project_no", "name", "budget_code", "camp", "project_engineer",
                        "planned_start", "planned_end", "status", "completed_on"]].copy()
    pr = pr.set_index("project_no")
    pr["pct_complete"] = ap.groupby("project_no")["contribution_pct"].sum().round(1)
    pr["weights_total"] = ap.groupby("project_no")["weight_pct"].sum()
    start = pd.to_datetime(pr["planned_start"])
    end = pd.to_datetime(pr["planned_end"])
    now = pd.Timestamp(as_of)
    pr["time_elapsed_pct"] = ((now - start) / (end - start) * 100).clip(0, 100).round(1)

    def schedule(row):
        if row["status"] == "completed":
            slip = (pd.Timestamp(row["completed_on"]) - pd.Timestamp(row["planned_end"])).days
            return "finished late" if slip > 0 else "finished on time"
        gap = row["pct_complete"] - row["time_elapsed_pct"]
        if gap < -10:
            return "behind"
        if gap > 10:
            return "ahead"
        return "on track"

    pr["schedule"] = pr.apply(schedule, axis=1)
    pr["slip_days"] = np.where(pr["status"] == "completed",
                               (pd.to_datetime(pr["completed_on"]) - end).dt.days, np.nan)
    pr = pr.join(project_costs(t))
    pr["earned_value_bdt"] = (pr["planned_cost_bdt"] * pr["pct_complete"] / 100).round(0)
    pr["cost_performance"] = (pr["earned_value_bdt"] / pr["actual_cost_bdt"]).round(2)
    return pr.reset_index()


def boq_vs_actual(t, progress: pd.DataFrame) -> pd.DataFrame:
    boq = t["boq_lines"][["project_no", "item_id", "qty"]].rename(columns={"qty": "boq_qty"})
    used = (t["diary_consumption"].groupby(["project_no", "item_id"])["qty"].sum()
            .rename("used_qty").reset_index())
    df = boq.merge(used, on=["project_no", "item_id"], how="outer").fillna({"boq_qty": 0, "used_qty": 0})
    items = t["items"].drop_duplicates("item_id").set_index("item_id")
    df["item"] = df["item_id"].map(items["name"])
    df["category"] = df["item_id"].map(items["category"])
    df["used_pct"] = (df["used_qty"] / df["boq_qty"].replace(0, np.nan) * 100).round(1)
    df = df.merge(progress[["project_no", "pct_complete"]], on="project_no")
    df["flag"] = np.where(df["used_pct"] > df["pct_complete"] + 15, "using faster than progress", "")
    return df.round({"used_qty": 1})


# ---------------- warehouse ----------------
def stock_ledger(t) -> pd.DataFrame:
    req = t["requests"].set_index("request_id")
    rows = []
    for s in t["warehouse_stock"].itertuples():
        rows.append((s.opening_date, s.item_id, s.opening_balance, 0.0, "opening", "opening balance"))
    dl = t["request_dispatch_lines"].join(req[["type", "status", "received_on"]], on="request_id")
    for r in dl[(dl["type"] == "restock") & (dl["status"] == "received")].itertuples():
        rows.append((r.received_on, r.item_id, r.qty, 0.0, "restock received", r.request_id))
    for r in dl[dl["type"] == "site"].itertuples():
        rows.append((r.dispatch_date, r.item_id, 0.0, r.qty, "dispatched to site", r.request_id))
    delivered = t["request_history"].query("status == 'delivered'").set_index("request_id")["date"]
    rl = t["request_lines"].join(req[["type"]], on="request_id")
    for r in rl[(rl["type"] == "return") & rl["request_id"].isin(delivered.index)].itertuples():
        rows.append((delivered[r.request_id], r.item_id, r.qty_requested, 0.0, "returned from site", r.request_id))
    for r in t["stock_take_lines"].itertuples():
        diff = r.counted_qty - r.system_qty
        if abs(diff) > 1e-9:
            rows.append((r.date, r.item_id, max(diff, 0), max(-diff, 0), "stock-take adjustment", r.stock_take_id))
    led = pd.DataFrame(rows, columns=["date", "item_id", "qty_in", "qty_out", "movement", "reference"])
    led = led.sort_values(["item_id", "date", "movement"]).reset_index(drop=True)
    led["balance"] = led.groupby("item_id").apply(
        lambda g: (g["qty_in"] - g["qty_out"]).cumsum(), include_groups=False).reset_index(level=0, drop=True).round(2)
    return led


def stock_reconciliation(t, ledger: pd.DataFrame) -> pd.DataFrame:
    rebuilt = ledger.groupby("item_id").apply(lambda g: (g["qty_in"] - g["qty_out"]).sum(), include_groups=False).round(2)
    ws = t["warehouse_stock"].set_index("item_id")
    df = pd.DataFrame({"system_balance": ws["system_balance"], "rebuilt_balance": rebuilt})
    df["difference"] = (df["system_balance"] - df["rebuilt_balance"]).round(2)
    df["min_level"] = ws["min_level"]
    df["below_min"] = df["rebuilt_balance"] < df["min_level"]
    return df.reset_index()


def stocktake_variance(t) -> pd.DataFrame:
    st = t["stock_take_lines"].copy()
    st["difference"] = (st["counted_qty"] - st["system_qty"]).round(2)
    st = st[st["difference"] != 0].copy()
    st["value_bdt"] = (st["difference"] * st["item_id"].map(prices(t))).round(0)
    return st[["stock_take_id", "date", "item_id", "unit", "system_qty", "counted_qty", "difference", "value_bdt", "counted_by"]]


# ---------------- requests ----------------
def approvals(t) -> pd.DataFrame:
    req = t["requests"]
    req = req[req["type"].isin(["site", "restock"]) & req["follows_request"].isna()].copy()
    h = t["request_history"]
    dec = (h[h["status"].isin(["approved", "rejected"]) & (h["by"] != "system")]
           .groupby("request_id").first()[["status", "date"]]
           .rename(columns={"status": "decision", "date": "decided_on"}))
    req = req.join(dec, on="request_id")
    req["approval_workdays"] = [workdays_between(a, b) if isinstance(b, str) else np.nan
                                for a, b in zip(req["created_on"], req["decided_on"])]
    return req[["request_id", "type", "project_no", "requested_by", "approver", "created_on",
                "decision", "decided_on", "approval_workdays", "status"]]


def approval_digest_log(appr: pd.DataFrame, start: date, as_of: date) -> pd.DataFrame:
    """Each working morning, every approver with requests still waiting from earlier days got one email."""
    rows = []
    d = start
    created = pd.to_datetime(appr["created_on"]).dt.date
    decided = pd.to_datetime(appr["decided_on"]).dt.date
    while d <= as_of:
        if d.weekday() != 4:
            waiting = appr[(created < d) & (decided.isna() | (decided >= d))]
            for approver, n in waiting.groupby("approver").size().items():
                rows.append({"date": d.isoformat(), "approver": approver, "requests_waiting": int(n)})
        d += timedelta(days=1)
    return pd.DataFrame(rows, columns=["date", "approver", "requests_waiting"])


def digest_email(log: pd.DataFrame, appr: pd.DataFrame, users: pd.DataFrame, day: str) -> str:
    names = users.set_index("email")["name"]
    today = log[log["date"] == day]
    if today.empty:
        return f"Daily approval digest, {day}\n\nNo requests are waiting for approval."
    parts = [f"Daily approval digest, {day}"]
    for r in today.itertuples():
        waiting = appr[(appr["approver"] == r.approver) & appr["decided_on"].isna() & (appr["created_on"] < day)]
        lines = [f"  - {w.request_id} ({w.type}{', ' + w.project_no if isinstance(w.project_no, str) else ''}), submitted {w.created_on}"
                 for w in waiting.itertuples()]
        parts.append(f"\nTo: {names.get(r.approver, r.approver)} <{r.approver}>\n"
                     f"You have {r.requests_waiting} request(s) awaiting your response:\n" + "\n".join(lines))
    return "\n".join(parts)


def partial_deliveries(t) -> pd.DataFrame:
    req = t["requests"]
    fu = req[req["follows_request"].notna()][["request_id", "follows_request", "type", "project_no", "created_on", "status", "received_on"]]
    return fu.rename(columns={"request_id": "follow_up_request"})


def restock_lead_times(t) -> pd.DataFrame:
    req = t["requests"]
    r = req[(req["type"] == "restock") & (req["status"] == "received")].copy()
    r["lead_days"] = (pd.to_datetime(r["received_on"]) - pd.to_datetime(r["created_on"])).dt.days
    return r[["request_id", "created_on", "received_on", "lead_days", "follows_request"]]


# ---------------- purchase orders ----------------
def po_status(t, as_of: date) -> pd.DataFrame:
    lines = t["po_lines"].rename(columns={"qty": "ordered_qty"})
    sent = t["po_dispatch_lines"].groupby(["po_no", "item_id"])["qty"].sum().rename("dispatched_qty").reset_index()
    df = lines.merge(sent, on=["po_no", "item_id"], how="left").fillna({"dispatched_qty": 0})
    po = t["purchase_orders"].set_index("po_no")
    df = df.join(po[["supplier_id", "date", "expiry_date", "budget_code"]], on="po_no")
    df["balance_qty"] = (df["ordered_qty"] - df["dispatched_qty"]).round(2)
    df["days_to_expiry"] = (pd.to_datetime(df["expiry_date"]) - pd.Timestamp(as_of)).dt.days

    def flag(r):
        if r["balance_qty"] < -0.01:
            return "over-dispatched"
        if r["days_to_expiry"] < 0 and r["balance_qty"] > 0:
            return "expired, balance unused"
        if 0 <= r["days_to_expiry"] <= 30 and r["balance_qty"] > 0:
            return "expires within 30 days"
        return ""

    df["flag"] = df.apply(flag, axis=1)
    return df
