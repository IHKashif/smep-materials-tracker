"""Generate a fictional SMEP dataset and export it as nested JSON.

The generator simulates about six months of field operations day by day:
site engineers fill in diaries and request materials, project engineers approve
or reject, the warehouse dispatches (in full or in part), supply chain restocks
the warehouse from purchase orders, and the warehouse runs a stock take every
two weeks. The result is written to data/raw/ as the kind of nested JSON a
SharePoint or Power Apps export produces.

A few data problems are planted on purpose (see PLANTED_ISSUES) so the data
checks have something real to find.
"""
from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from . import catalog as C

START = date(2019, 3, 3)
END = date(2019, 7, 31)

PLANTED_ISSUES = [
    "One project's activity weights add up to 95% instead of 100%",
    "One BOQ line carries the wrong unit for its item",
    "One request line points to an item that does not exist",
    "One diary entry was made by an engineer not attached to the project",
    "The item list has a near-duplicate of an existing item",
    "The warehouse export shows a wrong system balance for one item",
    "One restock was dispatched from an expired purchase order",
    "One purchase order was dispatched beyond its balance",
]

ITEM = {i[0]: {"name": i[1], "unit": i[2], "price": i[3], "category": i[4]} for i in C.ITEMS}
MATERIALS = [k for k, v in ITEM.items() if v["category"] == "material"]
SUPPLIER_FOR = {
    "IT-001": "SUP-01", "IT-002": "SUP-05", "IT-003": "SUP-02", "IT-004": "SUP-02",
    "IT-005": "SUP-03", "IT-006": "SUP-04", "IT-007": "SUP-01", "IT-008": "SUP-03",
    "IT-009": "SUP-06", "IT-010": "SUP-04", "IT-011": "SUP-04", "IT-012": "SUP-05",
}


def email(name: str) -> str:
    return name.lower().replace(" ", ".") + "@smep.example"


def is_workday(d: date) -> bool:
    return d.weekday() != 4  # Friday is the weekend day


def next_workday(d: date) -> date:
    while not is_workday(d):
        d += timedelta(days=1)
    return d


def add_workdays(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if is_workday(d):
            n -= 1
    return d


def nice(q: float) -> float:
    """Round a requested quantity up to a number people would actually order."""
    if q <= 10:
        return float(math.ceil(q))
    if q <= 100:
        return float(math.ceil(q / 5) * 5)
    if q <= 1000:
        return float(math.ceil(q / 10) * 10)
    return float(math.ceil(q / 50) * 50)


class Simulator:
    def __init__(self, seed: int = 13, plant_issues: bool = True):
        self.r = random.Random(seed)
        self.plant = plant_issues
        self.users = [{"email": email(n), "name": n, "role": role, "projects": []} for n, role in C.USERS]
        self.by_role = {}
        for u in self.users:
            self.by_role.setdefault(u["role"], []).append(u["email"])
        self.stock = {m: C.MIN_LEVELS[m] * 3.0 for m in MATERIALS}
        self.site_stock: dict[str, dict[str, float]] = {}
        self.pos: list[dict] = []
        self.requests: list[dict] = []
        self.stock_takes: list[dict] = []
        self.projects: list[dict] = []
        self.seq = {"REQ": 0, "PO": 0, "DIA": 0}
        self.expired_po_used = False
        self.over_dispatch_done = False

    # ---------- ids ----------
    def next_id(self, kind: str, width: int = 5) -> str:
        self.seq[kind] += 1
        return f"{kind}-{self.seq[kind]:0{width}d}"

    # ---------- setup ----------
    def setup_projects(self):
        pes = self.by_role["project_engineer"]
        ses = self.by_role["construction_engineer"]
        for i, (tpl_key, camp, size, offset, duration) in enumerate(C.PROJECT_PLAN):
            tpl = C.TEMPLATES[tpl_key]
            pno = f"SMEP-P-{i + 1:03d}"
            start = next_workday(START + timedelta(days=offset))
            acts, costs = [], []
            for k, (name, unit, base, rates) in enumerate(tpl["activities"]):
                qty = round(base * size / 10) * 10
                acts.append({"activity_id": f"{pno}-A{k + 1}", "activity": name, "unit": unit,
                             "planned_qty": qty, "rates": rates})
                costs.append(sum(qty * r * ITEM[it]["price"] for it, r in rates.items()))
            weights = self._weights(costs)
            for a, w in zip(acts, weights):
                a["weight_pct"] = w
            boq: dict[str, float] = {}
            for a in acts:
                for it, r in a["rates"].items():
                    boq[it] = boq.get(it, 0) + a["planned_qty"] * r
            pe = pes[i % len(pes)]
            site_engs = [ses[(2 * i) % len(ses)], ses[(2 * i + 3) % len(ses)]]
            p = {
                "project_no": pno,
                "budget_code": tpl["budget_code"],
                "name": f"{tpl['title']}, Camp {camp}",
                "description": f"{tpl['title']} works in Camp {camp}, Ukhia/Teknaf area.",
                "camp": camp,
                "files": [{"name": f"{pno}_plan.pdf", "type": "plan"},
                          {"name": f"{pno}_design.dwg", "type": "design"}],
                "project_engineer": pe,
                "site_engineers": site_engs,
                "planned_start": start.isoformat(),
                "planned_end": (start + timedelta(days=duration)).isoformat(),
                "duration": duration,
                "activities": acts,
                "boq": [{"item_id": it, "unit": ITEM[it]["unit"], "qty": float(math.ceil(q))}
                        for it, q in sorted(boq.items())],
                "site_diary": [],
                "done": {a["activity_id"]: 0.0 for a in acts},
                "status": "planned",
                "completed_on": None,
            }
            self.projects.append(p)
            self.site_stock[pno] = {}
            for u in self.users:
                if u["email"] == pe:
                    u["projects"].append({"project_no": pno, "role_on_project": "project_engineer"})
                if u["email"] in site_engs:
                    u["projects"].append({"project_no": pno, "role_on_project": "site_engineer"})

    @staticmethod
    def _weights(costs: list[float]) -> list[int]:
        total = sum(costs)
        raw = [max(2.0, 100 * c / total) for c in costs]
        scale = 100 / sum(raw)
        raw = [x * scale for x in raw]
        floors = [int(x) for x in raw]
        rem = 100 - sum(floors)
        order = sorted(range(len(raw)), key=lambda k: raw[k] - floors[k], reverse=True)
        for k in order[:rem]:
            floors[k] += 1
        return floors

    def setup_pos(self):
        by_supplier: dict[str, list[str]] = {}
        for m in MATERIALS:
            by_supplier.setdefault(SUPPLIER_FOR[m], []).append(m)
        for k, (sup, items) in enumerate(sorted(by_supplier.items())):
            d = START - timedelta(days=20 - k)
            self.new_po(sup, items, d, expiry_days=100 + 12 * k, factor=6)

    def new_po(self, supplier: str, items: list[str], d: date, expiry_days: int = 120, factor: int = 6):
        po = {
            "po_no": self.next_id("PO", 4),
            "supplier_id": supplier,
            "date": d.isoformat(),
            "expiry_date": (d + timedelta(days=expiry_days)).isoformat(),
            "budget_code": "BC-2019-ENG-04",
            "items": [{"item_id": m, "unit": ITEM[m]["unit"], "qty": float(C.MIN_LEVELS[m] * factor)} for m in items],
            "dispatches": [],
            "_balance": {m: float(C.MIN_LEVELS[m] * factor) for m in items},
        }
        self.pos.append(po)
        return po

    # ---------- requests ----------
    def approval_delay(self) -> int:
        x = self.r.random()
        if x < 0.7:
            return self.r.choice([0, 1])
        if x < 0.9:
            return self.r.choice([2, 3])
        return self.r.randint(4, 7)

    def create_request(self, kind, d, by, approver, lines, project_no=None, follows=None, auto_approved=False):
        rid = self.next_id("REQ")
        req = {
            "request_id": rid,
            "type": kind,
            "project_no": project_no,
            "requested_by": by,
            "approver": approver,
            "created_on": d.isoformat(),
            "follows_request": follows,
            "status": "approved" if auto_approved else "submitted",
            "lines": [{"item_id": it, "unit": ITEM[it]["unit"], "qty_requested": q} for it, q in lines.items()],
            "history": [{"status": "submitted", "date": d.isoformat(), "by": by}],
            "dispatches": [],
            "received_on": None,
            "_remaining": dict(lines),
            "_decide_on": add_workdays(d, self.approval_delay()) if not auto_approved else d,
            "_reject": (not auto_approved) and self.r.random() < 0.06,
            "_approved_on": d if auto_approved else None,
            "_receive_on": None,
        }
        if auto_approved:
            req["history"].append({"status": "approved", "date": d.isoformat(), "by": "system",
                                   "note": f"Automatic follow-up for the balance of {follows}"})
        else:
            req["history"].append({"status": "notified", "date": d.isoformat(), "by": "system",
                                   "note": f"Phone notification sent to {approver}"})
        self.requests.append(req)
        return req

    def open_qty(self, kind: str, item: str, project_no: str | None = None) -> float:
        total = 0.0
        for q in self.requests:
            if q["type"] != kind or q["status"] in ("received", "rejected", "delivered"):
                continue
            if project_no and q["project_no"] != project_no:
                continue
            if q["status"] == "dispatched":
                total += sum(l["qty"] for dsp in q["dispatches"] for l in dsp["lines"] if l["item_id"] == item)
            total += q["_remaining"].get(item, 0)
        return total

    # ---------- daily processing ----------
    def process_requests(self, d: date):
        for q in list(self.requests):
            if q["type"] in ("return", "transfer"):
                if q["status"] == "pinged" and d >= q["_deliver_on"]:
                    q["status"] = "delivered"
                    q["history"].append({"status": "delivered", "date": d.isoformat(), "by": self.r.choice(self.by_role["warehouse"])})
                    for l in q["lines"]:
                        if q["type"] == "return":
                            self.stock[l["item_id"]] += l["qty_requested"]
                        else:
                            ss = self.site_stock[q["to_project_no"]]
                            ss[l["item_id"]] = ss.get(l["item_id"], 0) + l["qty_requested"]
                continue
            if q["status"] == "submitted" and d >= q["_decide_on"] and is_workday(d):
                if q["_reject"]:
                    q["status"] = "rejected"
                    q["history"].append({"status": "rejected", "date": d.isoformat(), "by": q["approver"],
                                         "note": self.r.choice(["Quantity too high for the stage of work",
                                                                "Use stock already on site", "Wrong item, resubmit"])})
                    q["_remaining"] = {}
                else:
                    q["status"] = "approved"
                    q["_approved_on"] = d
                    q["history"].append({"status": "approved", "date": d.isoformat(), "by": q["approver"]})
            elif q["status"] == "approved" and is_workday(d) and d > q["_approved_on"]:
                if q["type"] == "site":
                    self.dispatch_site(q, d)
                else:
                    self.dispatch_restock(q, d)
            elif q["status"] == "dispatched" and q["_receive_on"] and d >= q["_receive_on"]:
                q["status"] = "received"
                q["received_on"] = d.isoformat()
                for dsp in q["dispatches"]:
                    for l in dsp["lines"]:
                        if q["type"] == "site":
                            ss = self.site_stock[q["project_no"]]
                            ss[l["item_id"]] = ss.get(l["item_id"], 0) + l["qty"]
                        else:
                            self.stock[l["item_id"]] += l["qty"]
                by = q["requested_by"]
                q["history"].append({"status": "received", "date": d.isoformat(), "by": by})

    def _finish_dispatch(self, q, d, given: dict, by: str, source: str):
        shortfall = {it: rem - given.get(it, 0) for it, rem in q["_remaining"].items() if rem - given.get(it, 0) > 1e-9}
        q["_remaining"] = {}
        q["status"] = "dispatched"
        q["_receive_on"] = add_workdays(d, self.r.choice([0, 1, 1, 2]) if q["type"] == "site" else self.r.choice([1, 2, 3]))
        note = "Partial dispatch" if shortfall else "Full dispatch"
        q["history"].append({"status": "dispatched", "date": d.isoformat(), "by": by, "note": note})
        if shortfall:
            fu = self.create_request(q["type"], d, q["requested_by"], q["approver"], shortfall,
                                     project_no=q["project_no"], follows=q["request_id"], auto_approved=True)
            q["history"].append({"status": "follow_up_created", "date": d.isoformat(), "by": "system",
                                 "note": fu["request_id"]})

    def dispatch_site(self, q, d):
        given = {}
        for it, rem in q["_remaining"].items():
            g = min(rem, math.floor(self.stock[it]))
            if g > 0:
                given[it] = float(g)
        if not given:
            return  # nothing in stock yet, wait for restock
        by = self.r.choice(self.by_role["warehouse"])
        for it, g in given.items():
            self.stock[it] -= g
        q["dispatches"].append({"date": d.isoformat(), "by": by, "source": C.WAREHOUSE_NAME,
                                "lines": [{"item_id": it, "qty": g} for it, g in given.items()]})
        self._finish_dispatch(q, d, given, by, C.WAREHOUSE_NAME)

    def dispatch_restock(self, q, d):
        by = self.r.choice(self.by_role["supply_chain"])
        given: dict[str, float] = {}
        per_po: dict[str, dict[str, float]] = {}
        for it, rem in q["_remaining"].items():
            need = rem
            pos = sorted([p for p in self.pos if it in p["_balance"] and p["_balance"][it] > 0],
                         key=lambda p: p["expiry_date"])
            for p in pos:
                expired = date.fromisoformat(p["expiry_date"]) < d
                if expired and not (self.plant and not self.expired_po_used):
                    continue
                if expired:
                    self.expired_po_used = True
                take = min(need, p["_balance"][it])
                if self.plant and not self.over_dispatch_done and d > START + timedelta(days=100) and take < need:
                    take = min(need, p["_balance"][it] * 1.1)  # system let it go over the PO balance
                    self.over_dispatch_done = True
                p["_balance"][it] -= take
                per_po.setdefault(p["po_no"], {})[it] = take
                given[it] = given.get(it, 0) + take
                need -= take
                if need <= 1e-9:
                    break
        if not given:
            return
        for po_no, lines in per_po.items():
            dsp = {"date": d.isoformat(), "by": by, "source": po_no,
                   "lines": [{"item_id": it, "qty": round(qv, 2)} for it, qv in lines.items()]}
            q["dispatches"].append(dsp)
            po = next(p for p in self.pos if p["po_no"] == po_no)
            po["dispatches"].append({"dispatch_date": d.isoformat(), "request_id": q["request_id"],
                                     "to": C.WAREHOUSE_NAME, "lines": dsp["lines"]})
        given = {it: round(v, 2) for it, v in given.items()}
        self._finish_dispatch(q, d, given, by, "PO")

    def check_min_stock(self, d: date):
        if not is_workday(d):
            return
        lines = {}
        for m in MATERIALS:
            if self.stock[m] < C.MIN_LEVELS[m] and self.open_qty("restock", m) == 0:
                lines[m] = nice(C.MIN_LEVELS[m] * 3 - self.stock[m])
        if lines:
            self.create_request("restock", d, self.by_role["warehouse"][0], self.by_role["supply_chain"][0], lines)

    def check_po_cover(self, d: date):
        if not is_workday(d):
            return
        for m in MATERIALS:
            bal = sum(p["_balance"].get(m, 0) for p in self.pos if date.fromisoformat(p["expiry_date"]) >= d)
            if bal < C.MIN_LEVELS[m] * 2:
                self.new_po(SUPPLIER_FOR[m], [m], d, expiry_days=self.r.choice([90, 120, 150]), factor=6)

    # ---------- projects ----------
    def work_days(self, p) -> int:
        return max(1, round(p["duration"] * 6 / 7))

    def project_day(self, p, d: date):
        if p["status"] == "completed" or d < date.fromisoformat(p["planned_start"]) or not is_workday(d):
            return
        p["status"] = "in_progress"
        acts = p["activities"]
        active = []
        for k, a in enumerate(acts):
            if p["done"][a["activity_id"]] >= a["planned_qty"] - 0.1:
                continue
            if k == 0 or p["done"][acts[k - 1]["activity_id"]] >= 0.4 * acts[k - 1]["planned_qty"]:
                active.append(a)
            if len(active) == 2:
                break
        if not active:
            self.complete_project(p, d)
            return
        ss = self.site_stock[p["project_no"]]
        if self.r.random() < 0.9:  # some days have no diary entry
            by = self.r.choice(p["site_engineers"])
            progress, consumed = [], {}
            waiting = False
            for a in active:
                rate = a["planned_qty"] / (self.work_days(p) * 0.33)
                qty = rate * self.r.uniform(0.4, 1.3)
                remaining = a["planned_qty"] - p["done"][a["activity_id"]]
                if qty > remaining:
                    # now and then the last stretch runs past the plan
                    qty = remaining + (a["planned_qty"] * self.r.uniform(0.02, 0.05) if self.r.random() < 0.07 else 0)
                for it, r in a["rates"].items():
                    if ITEM[it]["category"] == "material":
                        need = qty * r * 1.03
                        if need > ss.get(it, 0):
                            qty = min(qty, ss.get(it, 0) / (r * 1.03))
                            waiting = True
                qty = math.floor(qty * 10) / 10
                if qty <= 0:
                    continue
                p["done"][a["activity_id"]] += qty
                progress.append({"activity_id": a["activity_id"], "activity": a["activity"], "unit": a["unit"], "qty_done": qty})
                for it, r in a["rates"].items():
                    use = qty * r * (self.r.uniform(1.0, 1.06) if ITEM[it]["category"] == "material" else self.r.uniform(0.9, 1.15))
                    if ITEM[it]["category"] == "material":
                        use = min(use, ss.get(it, 0))
                        ss[it] = ss.get(it, 0) - use
                    consumed[it] = consumed.get(it, 0) + use
            if progress or waiting:
                did = self.next_id("DIA", 5)
                note = "Waiting for materials on part of the work." if waiting and not progress else self.r.choice(C.DIARY_NOTES)
                p["site_diary"].append({
                    "diary_id": did,
                    "date": d.isoformat(),
                    "by": by,
                    "progress": progress,
                    "consumed": [{"item_id": it, "unit": ITEM[it]["unit"], "qty": round(q, 2)} for it, q in consumed.items() if q > 0],
                    "photos": [f"{did}_{n}.jpg" for n in range(1, self.r.randint(1, 3) + 1)],
                    "note": note,
                })
        self.request_materials(p, d, active)

    def request_materials(self, p, d, active):
        ss = self.site_stock[p["project_no"]]
        upcoming = list(active)
        acts = p["activities"]
        last = acts.index(active[-1])
        if last + 1 < len(acts):
            upcoming.append(acts[last + 1])
        lines = {}
        for a in upcoming:
            remaining = max(0.0, a["planned_qty"] - p["done"][a["activity_id"]])
            rate = a["planned_qty"] / (self.work_days(p) * 0.33)
            for it, r in a["rates"].items():
                if ITEM[it]["category"] != "material":
                    continue
                week_need = min(remaining, rate * 6) * r * 1.05
                have = ss.get(it, 0) + self.open_qty("site", it, p["project_no"])
                if have < week_need and self.open_qty("site", it, p["project_no"]) == 0:
                    want = min(remaining * r * 1.05, rate * 12 * r * 1.05) - ss.get(it, 0)
                    if want > 0:
                        lines[it] = lines.get(it, 0) + nice(want)
        if lines:
            self.create_request("site", d, self.r.choice(p["site_engineers"]), p["project_engineer"], lines,
                                project_no=p["project_no"])

    def complete_project(self, p, d):
        p["status"] = "completed"
        p["completed_on"] = d.isoformat()
        ss = self.site_stock[p["project_no"]]
        left = {it: math.floor(q) for it, q in ss.items() if q >= 1}
        if not left:
            return
        others = [o for o in self.projects if o["status"] == "in_progress" and o is not p]
        by = self.r.choice(p["site_engineers"])
        if others and self.r.random() < 0.35:
            to = self.r.choice(others)
            kind, extra = "transfer", {"to_project_no": to["project_no"]}
        else:
            kind, extra = "return", {"to_project_no": None}
        rid = self.next_id("REQ")
        self.requests.append({
            "request_id": rid, "type": kind, "project_no": p["project_no"], **extra,
            "requested_by": by, "approver": None, "created_on": d.isoformat(), "follows_request": None,
            "status": "pinged",
            "lines": [{"item_id": it, "unit": ITEM[it]["unit"], "qty_requested": float(q)} for it, q in left.items()],
            "history": [{"status": "released", "date": d.isoformat(), "by": by},
                        {"status": "pinged", "date": d.isoformat(), "by": "system", "note": "Warehouse notified to arrange delivery"}],
            "dispatches": [], "received_on": None, "_remaining": {},
            "_deliver_on": add_workdays(d, self.r.choice([1, 2, 3])),
        })
        for it, q in left.items():
            ss[it] -= q

    # ---------- stock take ----------
    def stock_take(self, d: date, n: int):
        lines = []
        bad = self.r.sample(MATERIALS, 2)
        for m in MATERIALS:
            sys_q = round(self.stock[m], 2)
            counted = sys_q
            if m in bad:
                counted = round(sys_q * self.r.uniform(0.98, 1.005))
            if self.plant and n == 6 and m == "IT-001":
                counted = max(0, sys_q - 60)
            lines.append({"item_id": m, "unit": ITEM[m]["unit"], "system_qty": sys_q, "counted_qty": float(counted)})
            self.stock[m] = float(counted)
        self.stock_takes.append({"stock_take_id": f"ST-{n:03d}", "date": d.isoformat(),
                                 "counted_by": self.r.choice(self.by_role["warehouse"]), "lines": lines})

    # ---------- run ----------
    def run(self):
        self.setup_projects()
        self.setup_pos()
        d, n_st = START, 0
        while d <= END:
            self.process_requests(d)
            for p in self.projects:
                self.project_day(p, d)
            self.check_min_stock(d)
            self.check_po_cover(d)
            if (d - START).days % 14 == 13:
                n_st += 1
                self.stock_take(d, n_st)
            d += timedelta(days=1)
        return self

    # ---------- export ----------
    def export(self, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        meta = {"exported_on": END.isoformat(), "source": "SMEP materials tracker (fictional data)"}

        items = [{"item_id": k, "name": v["name"], "unit": v["unit"], "unit_price_bdt": v["price"], "category": v["category"]}
                 for k, v in ITEM.items()]
        projects = []
        for p in self.projects:
            projects.append({
                "project_no": p["project_no"], "budget_code": p["budget_code"], "name": p["name"],
                "description": p["description"], "camp": p["camp"], "files": p["files"],
                "project_engineer": p["project_engineer"], "site_engineers": p["site_engineers"],
                "planned_start": p["planned_start"], "planned_end": p["planned_end"],
                "status": p["status"], "completed_on": p["completed_on"],
                "activities": [{k: a[k] for k in ("activity_id", "activity", "unit", "planned_qty", "weight_pct")}
                               for a in p["activities"]],
                "boq": p["boq"], "site_diary": p["site_diary"],
            })
        requests = [{k: v for k, v in q.items() if not k.startswith("_")} for q in self.requests]
        for q in requests:
            q.setdefault("to_project_no", None)
        pos = [{k: v for k, v in p.items() if not k.startswith("_")} for p in self.pos]
        warehouse = {
            "name": C.WAREHOUSE_NAME,
            "opening_date": START.isoformat(),
            "stock": [{"item_id": m, "unit": ITEM[m]["unit"], "min_level": C.MIN_LEVELS[m],
                       "opening_balance": C.MIN_LEVELS[m] * 3.0,
                       "system_balance": round(self.stock[m], 2)} for m in MATERIALS],
            "stock_takes": self.stock_takes,
        }

        if self.plant:
            projects[7]["activities"][-1]["weight_pct"] -= 5
            projects[2]["boq"][0]["unit"] = "kg"
            rej = next(q for q in requests if q["status"] == "rejected")
            rej["lines"].append({"item_id": "IT-099", "unit": "pcs", "qty_requested": 10.0})
            p4 = projects[4]
            outsider = next(e for e in self.by_role["construction_engineer"] if e not in p4["site_engineers"])
            p4["site_diary"][10]["by"] = outsider
            items.append({"item_id": "IT-013", "name": "Cement 50kg bag", "unit": "bag", "unit_price_bdt": 520, "category": "material"})
            ws = next(s for s in warehouse["stock"] if s["item_id"] == "IT-006")
            ws["system_balance"] += 35

        files = {
            "users.json": self.users,
            "items.json": items,
            "suppliers.json": [dict(zip(("supplier_id", "name", "email", "phone", "contact_person"), s)) for s in C.SUPPLIERS],
            "budget_codes.json": [{"budget_code": b, "description": t} for b, t in C.BUDGET_CODES],
            "projects.json": projects,
            "purchase_orders.json": pos,
            "requests.json": requests,
            "warehouse.json": warehouse,
        }
        for name, records in files.items():
            with open(out_dir / name, "w") as f:
                json.dump({"meta": meta, "records": records}, f, indent=2)
        return files


def main(out_dir: str = "data/raw", seed: int = 13):
    sim = Simulator(seed=seed).run()
    sim.export(Path(out_dir))
    print(f"Exported {len(sim.projects)} projects, {len(sim.requests)} requests, {len(sim.pos)} POs to {out_dir}")


if __name__ == "__main__":
    main()
