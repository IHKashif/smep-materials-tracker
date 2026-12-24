"""Forecast when each warehouse item will run out.

Method, kept simple so it can be explained in one breath:
1. Take what the warehouse sent to sites each day over the last 6 weeks.
2. Fit a straight line to the daily use (numpy.polyfit) to get today's rate and its trend.
3. Days left = current balance / daily rate.
4. Compare days left with the restock lead time measured from past restock requests.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

WINDOW_DAYS = 42


def runout_forecast(ledger: pd.DataFrame, recon: pd.DataFrame, lead_times: pd.DataFrame,
                    open_restock: pd.DataFrame, as_of: date) -> pd.DataFrame:
    lead = float(np.median(lead_times["lead_days"])) if len(lead_times) else 7.0
    start = as_of - timedelta(days=WINDOW_DAYS - 1)
    days = pd.date_range(start, as_of, freq="D")
    out = ledger[ledger["movement"] == "dispatched to site"].copy()
    out["date"] = pd.to_datetime(out["date"])
    rows = []
    for r in recon.itertuples():
        daily = (out[out["item_id"] == r.item_id].groupby("date")["qty_out"].sum()
                 .reindex(days, fill_value=0.0))
        x = np.arange(len(daily))
        slope, intercept = np.polyfit(x, daily.values, 1) if daily.sum() > 0 else (0.0, 0.0)
        mean_rate = daily.mean()
        trend_rate = max(slope * (len(daily) - 1) + intercept, 0.0)
        rate = max(mean_rate, trend_rate)  # plan for the busier of the two
        balance = r.rebuilt_balance
        days_left = balance / rate if rate > 0 else np.inf
        on_order = float(open_restock.loc[open_restock["item_id"] == r.item_id, "qty"].sum())
        if balance < r.min_level and on_order == 0:
            status = "Below minimum, no restock open"
        elif days_left <= lead * 1.5 and on_order == 0:
            status = "Restock now"
        elif days_left <= lead * 1.5:
            status = "Tight, restock on the way"
        elif days_left <= lead * 3:
            status = "Watch"
        else:
            status = "OK"
        rows.append({
            "item_id": r.item_id,
            "balance": round(balance, 1),
            "min_level": r.min_level,
            "avg_daily_use": round(mean_rate, 2),
            "trend": "rising" if slope > 0.01 * max(mean_rate, 1e-9) else ("falling" if slope < -0.01 * max(mean_rate, 1e-9) else "flat"),
            "planning_rate": round(rate, 2),
            "days_left": None if np.isinf(days_left) else round(days_left, 1),
            "runout_date": None if np.isinf(days_left) else (as_of + timedelta(days=int(days_left))).isoformat(),
            "on_order": round(on_order, 1),
            "lead_time_days": lead,
            "status": status,
        })
    return pd.DataFrame(rows)


def open_restock_lines(t) -> pd.DataFrame:
    """Quantities already requested from supply chain but not yet received."""
    req = t["requests"]
    open_ids = req[(req["type"] == "restock") & req["status"].isin(["submitted", "approved", "dispatched"])]["request_id"]
    lines = t["request_lines"][t["request_lines"]["request_id"].isin(open_ids)]
    return lines.rename(columns={"qty_requested": "qty"})[["request_id", "item_id", "qty"]]
