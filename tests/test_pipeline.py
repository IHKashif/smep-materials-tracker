"""Tests for the flattening, the business rules and the data checks."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from smep import checks, forecast, rules
from smep.flatten import build_tables, unnest
from smep.generate import Simulator

AS_OF = date(2019, 7, 31)


@pytest.fixture(scope="module")
def t(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    Simulator(seed=13).run().export(raw)
    return build_tables(raw)


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw_clean")
    Simulator(seed=13, plant_issues=False).run().export(raw)
    return build_tables(raw)


def test_unnest_carries_parent_keys():
    recs = [{"id": "P1", "kids": [{"k": 1, "toys": ["a", "b"]}, {"k": 2, "toys": []}]}]
    rows = unnest(recs, [{"key": "kids", "carry": {"id": "id"}},
                         {"key": "toys", "carry": {"id": "id", "k": "k"}, "value": "toy"}])
    assert rows == [{"id": "P1", "k": 1, "toy": "a"}, {"id": "P1", "k": 1, "toy": "b"}]


def test_every_child_row_links_to_a_parent(t):
    assert t["activities"]["project_no"].isin(t["projects"]["project_no"]).all()
    assert t["diary_progress"]["activity_id"].isin(t["activities"]["activity_id"]).all()
    assert t["request_lines"]["request_id"].isin(t["requests"]["request_id"]).all()
    assert t["po_dispatch_lines"]["po_no"].isin(t["purchase_orders"]["po_no"]).all()


def test_progress_rolls_up_by_weight():
    # 85 m3 of 1200 m3 planned, activity worth 45% of the project -> 3.19% of the project
    tables = {
        "activities": pd.DataFrame([{"project_no": "P", "activity_id": "P-A1", "activity": "Excavation",
                                     "unit": "m3", "planned_qty": 1200, "weight_pct": 45}]),
        "diary_progress": pd.DataFrame([{"activity_id": "P-A1", "qty_done": 85.0}]),
    }
    act = rules.activity_progress(tables)
    assert act.loc[0, "activity_pct"] == pytest.approx(7.1)
    assert act.loc[0, "contribution_pct"] == pytest.approx(3.19, abs=0.01)


def test_clean_data_reconciles_and_reaches_100(clean):
    recon = rules.stock_reconciliation(clean, rules.stock_ledger(clean))
    assert (recon["difference"].abs() < 0.01).all()
    pr = rules.project_progress(clean, AS_OF)
    assert (pr.loc[pr["status"] == "completed", "pct_complete"] >= 99.5).all()


def test_clean_data_has_no_errors(clean):
    recon = rules.stock_reconciliation(clean, rules.stock_ledger(clean))
    f = checks.run_checks(clean, recon, rules.activity_progress(clean), rules.approvals(clean), AS_OF)
    assert (f["severity"] == "error").sum() == 0, f[f["severity"] == "error"].to_string()


def test_checks_find_every_planted_issue(t):
    recon = rules.stock_reconciliation(t, rules.stock_ledger(t))
    f = checks.run_checks(t, recon, rules.activity_progress(t), rules.approvals(t), AS_OF)
    found = set(f["check"])
    for expected in ["Broken link", "Weights not 100%", "Unit mismatch", "Diary by unassigned engineer",
                     "Duplicate item", "Stock does not reconcile", "Dispatch from expired PO", "PO over-dispatched"]:
        assert expected in found


def test_partial_delivery_creates_follow_up(t):
    req = t["requests"]
    fu = req[req["follows_request"].notna()]
    assert len(fu) > 0
    parents = req.set_index("request_id").loc[fu["follows_request"]]
    assert (parents["type"].values == fu["type"].values).all()


def test_digest_counts_only_earlier_requests():
    appr = pd.DataFrame([
        {"request_id": "R1", "type": "site", "project_no": "P", "approver": "a@x", "created_on": "2019-07-29", "decided_on": None},
        {"request_id": "R2", "type": "site", "project_no": "P", "approver": "a@x", "created_on": "2019-07-31", "decided_on": None},
        {"request_id": "R3", "type": "site", "project_no": "P", "approver": "b@x", "created_on": "2019-07-29", "decided_on": "2019-07-30"},
    ])
    log = rules.approval_digest_log(appr, date(2019, 7, 31), date(2019, 7, 31))
    assert log.to_dict("records") == [{"date": "2019-07-31", "approver": "a@x", "requests_waiting": 1}]


def test_forecast_days_left(t):
    led = rules.stock_ledger(t)
    recon = rules.stock_reconciliation(t, led)
    fc = forecast.runout_forecast(led, recon, rules.restock_lead_times(t), forecast.open_restock_lines(t), AS_OF)
    assert len(fc) == len(recon)
    used = fc.dropna(subset=["days_left"])
    assert (abs(used["balance"] / used["planning_rate"] - used["days_left"]) < 0.2).all()
