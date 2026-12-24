"""Build the static dashboard (docs/index.html) from the pipeline outputs."""
from __future__ import annotations

from datetime import date
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

REPO = "https://github.com/IHKashif/smep-materials-tracker"


def e(x) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return ""
    return escape(str(x))


def bdt(x) -> str:
    return f"BDT {x / 1e6:,.2f}M" if abs(x) >= 1e6 else f"BDT {x:,.0f}"


def qty(v, unit: str) -> str:
    """'9 x 1000 pcs' reads better than '9 1000 pcs'."""
    if unit[:1].isdigit():
        return f"{v:g} x {unit}"
    return f"{v:g} {unit}s" if unit == "bag" and v != 1 else f"{v:g} {unit}"


def chip(text: str, kind: str) -> str:
    return f'<span class="chip {kind}">{e(text)}</span>'


def sparkline(series: pd.Series, min_level: float, w: int = 260, h: int = 64) -> str:
    vals = series.values.astype(float)
    top = max(vals.max(), min_level) * 1.1 or 1
    n = len(vals)
    pts = " ".join(f"{i / (n - 1) * w:.1f},{h - v / top * h:.1f}" for i, v in enumerate(vals))
    y_min = h - min_level / top * h
    return (f'<svg viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" '
            f'aria-label="Stock balance over time against minimum level">'
            f'<line x1="0" x2="{w}" y1="{y_min:.1f}" y2="{y_min:.1f}" class="minl"/>'
            f'<polyline points="{pts}" class="bal"/></svg>')


def build(docs: Path, as_of: date, t: dict, o: dict, digest: str, manifest: pd.DataFrame):
    docs.mkdir(parents=True, exist_ok=True)
    data_dir = docs / "data"
    data_dir.mkdir(exist_ok=True)
    for name, df in o.items():
        df.to_csv(data_dir / f"{name}.csv", index=False)

    items = t["items"].drop_duplicates("item_id").set_index("item_id")
    pr, fc, recon = o["project_progress"], o["runout_forecast"], o["stock_reconciliation"]
    appr, findings, pos = o["approvals"], o["data_quality"], o["po_status"]
    variance, partials, ledger = o["stocktake_variance"], o["partial_deliveries"], o["stock_ledger"]

    done = pr[pr["status"] == "completed"]
    active = pr[pr["status"] != "completed"]
    cpi_all = pr["earned_value_bdt"].sum() / pr["actual_cost_bdt"].sum()
    decided = appr.dropna(subset=["approval_workdays"])
    fast = (decided["approval_workdays"] <= 1).mean() * 100
    low = recon[recon["below_min"]]
    n_err = int((findings["severity"] == "error").sum())
    n_warn = len(findings) - n_err
    late = int((done["slip_days"] > 0).sum())

    headline = (f"{len(done)} of {len(pr)} projects finished, {late} of them late; "
                f"{len(low)} warehouse item{'s' if len(low) != 1 else ''} below minimum; {n_err} data errors to fix")

    kpis = [
        (f"{len(done)} / {len(pr)}", "projects finished"),
        (f"{active['pct_complete'].mean():.0f}%", "average progress of running projects"),
        (f"{cpi_all:.2f}", "cost performance (earned value / actual cost)"),
        (f"{fast:.0f}%", "requests approved within 1 working day"),
        (f"{len(low)}", "items below minimum stock"),
        (f"{n_err}", "data errors found"),
    ]

    # ---- projects table
    sched_kind = {"behind": "bad", "finished late": "warn", "ahead": "good", "on track": "good", "finished on time": "good"}
    prow = []
    for r in pr.itertuples():
        mark = f'<i class="mark" style="left:{r.time_elapsed_pct}%" title="Time elapsed {r.time_elapsed_pct}%"></i>' if r.status != "completed" else ""
        slip = f" by {int(r.slip_days)} day{'s' if r.slip_days != 1 else ''}" if r.status == "completed" and r.slip_days > 0 else ""
        prow.append(
            f"<tr><td class='name'><b>{e(r.project_no)}</b><br><span class='sub'>{e(r.name)}</span></td>"
            f"<td><div class='prog'><span style='width:{min(r.pct_complete, 100)}%'></span>{mark}</div>"
            f"<span class='num'>{r.pct_complete:.1f}%</span></td>"
            f"<td>{chip(r.schedule + slip, sched_kind.get(r.schedule, ''))}</td>"
            f"<td class='num'>{bdt(r.planned_cost_bdt)}</td><td class='num'>{bdt(r.actual_cost_bdt)}</td>"
            f"<td class='num'>{r.cost_performance:.2f}</td></tr>")

    # ---- forecast table and sparklines
    status_kind = {"OK": "good", "Watch": "", "Tight, restock on the way": "warn", "Restock now": "bad",
                   "Below minimum, no restock open": "bad"}
    days = pd.date_range(ledger["date"].min(), as_of, freq="D")
    cards = []
    for r in fc.itertuples():
        g = ledger[ledger["item_id"] == r.item_id].copy()
        g["date"] = pd.to_datetime(g["date"])
        bal = g.groupby("date")["balance"].last().reindex(days).ffill().fillna(0)
        cards.append(
            f"<div class='spark'><div class='sh'><b>{e(items.loc[r.item_id, 'name'])}</b>"
            f"{chip(r.status, status_kind.get(r.status, ''))}</div>{sparkline(bal, r.min_level)}"
            f"<div class='sub'>{e(qty(r.balance, items.loc[r.item_id, 'unit']))} left, min {r.min_level:g} · "
            f"uses {r.planning_rate:g}/day ({e(r.trend)}) · "
            f"{('runs out ' + e(r.runout_date)) if r.runout_date else 'no recent use'}"
            f"{' · ' + format(r.on_order, 'g') + ' on order' if r.on_order else ''}</div></div>")

    if len(variance):
        big = variance.loc[variance["value_bdt"].abs().idxmax()]
        st_line = (f"Stock takes every two weeks found {len(variance)} differences worth {bdt(abs(variance['value_bdt']).sum())} in total. "
                   f"The largest: {e(qty(abs(big['difference']), big['unit']))} of {e(items.loc[big['item_id'], 'name'])} "
                   f"{'short' if big['difference'] < 0 else 'extra'} on {e(big['date'])}.")
    else:
        st_line = "Stock takes every two weeks found no differences."

    # ---- approvals
    buckets = [("Next working day", (decided["approval_workdays"] <= 1).sum()),
               ("2-3 working days", decided["approval_workdays"].between(2, 3).sum()),
               ("4+ working days", (decided["approval_workdays"] >= 4).sum())]
    total = max(sum(b for _, b in buckets), 1)
    bars = "".join(f"<div class='hb'><span class='lbl'>{l}</span><div class='track'><span style='width:{n / total * 100:.1f}%'></span></div>"
                   f"<span class='num'>{n}</span></div>" for l, n in buckets)
    rejected = int((appr["decision"] == "rejected").sum())

    # ---- purchase orders
    flagged = pos[pos["flag"] != ""]
    po_rows = "".join(f"<tr><td>{e(r.po_no)}</td><td>{e(items.loc[r.item_id, 'name'])}</td><td class='num'>{e(qty(r.balance_qty, r.unit))}</td>"
                      f"<td>{e(r.expiry_date)}</td><td>{chip(r.flag, 'bad' if r.flag == 'over-dispatched' else 'warn')}</td></tr>"
                      for r in flagged.itertuples())

    # ---- data quality
    dq_rows = "".join(f"<tr><td>{chip(r.severity, 'bad' if r.severity == 'error' else 'warn')}</td><td>{e(r.check)}</td>"
                      f"<td>{e(r.table)}</td><td>{e(r.record)}</td><td>{e(r.detail)}</td></tr>" for r in findings.itertuples())

    steps = ["Nested JSON exports", "Flatten to 23 CSV tables", "Business rules", "Data checks", "Run-out forecast", "This dashboard"]
    pipe = "".join(f"<li>{s}</li>" for s in steps)
    downloads = " · ".join(f"<a href='data/{n}.csv'>{n}.csv</a>" for n in o)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SMEP Materials Tracker</title>
<meta name="claude:search" content="A dashboard for a construction materials and project tracker built on fictional data. It shows project progress against time and cost, warehouse stock with run-out forecasts, approval times and a daily approval digest, purchase orders to act on, and data-quality findings. Teal header, white sections with progress bars, small stock charts and tables, like a PMO or supply-chain dashboard.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0b1722);--ink:light-dark(#1a1f24,#e8f1f8);--mut:light-dark(#56636a,#9fb0b6);
--line:light-dark(#d9e6f0,#22384b);--acc:#007dbc;--acc2:light-dark(#006aa0,#5cb8ea);--band:light-dark(#eef6fb,#102131);
--good:light-dark(#0b7a53,#4fd1a1);--warn:light-dark(#9a6200,#f2b84b);--bad:light-dark(#b3261e,#ff7a70)}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}}
.band{{padding:clamp(24px,4vw,52px) max(5vw,16px)}}.wrap{{max-width:1180px;margin:0 auto}}
h1,h2{{line-height:1.08;margin:0 0 10px}}h2{{font-size:clamp(22px,2.6vw,28px)}}
.sub,.meta{{color:var(--mut);font-size:14px}}
header{{background:var(--acc);color:#fff}}header .meta{{color:#e6f3fb}}
header h1{{font-size:clamp(32px,5vw,50px);font-weight:800}}
.head{{font-size:clamp(18px,2.2vw,22px);max-width:60ch;margin:6px 0 22px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));border-top:1px solid #ffffff55}}
.kpis div{{padding:14px 12px 0 0}}.kpis b{{display:block;font-size:clamp(28px,3.6vw,40px);font-weight:800;line-height:1}}
.kpis span{{font-size:13px;color:#e6f3fb}}
ol.pipe{{list-style:none;display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:14px 0 0}}
ol.pipe li{{background:var(--band);border:1px solid var(--line);padding:8px 12px;font-size:14px;font-weight:600}}
ol.pipe li:not(:last-child)::after{{content:" →";color:var(--mut)}}
.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}}th{{color:var(--mut);font-weight:600}}
.num{{font-variant-numeric:tabular-nums;white-space:nowrap}}td.name{{min-width:220px}}
.prog{{position:relative;height:10px;background:var(--line);width:160px;display:inline-block;margin-right:8px;vertical-align:middle}}
.prog span{{position:absolute;inset:0 auto 0 0;background:var(--acc2)}}
.prog .mark{{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink)}}
.chip{{display:inline-block;padding:2px 8px;font-size:12px;font-weight:600;border:1px solid currentColor;white-space:nowrap}}
.chip.good{{color:var(--good)}}.chip.warn{{color:var(--warn)}}.chip.bad{{color:var(--bad)}}
.sparks{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;margin-top:14px}}
.spark{{border-top:2px solid var(--ink);padding-top:8px}}.sh{{display:flex;justify-content:space-between;gap:8px;align-items:baseline;font-size:14px}}
.spark svg{{width:100%;height:64px;display:block;margin:6px 0}}.bal{{fill:none;stroke:var(--acc2);stroke-width:2;vector-effect:non-scaling-stroke}}
.minl{{stroke:var(--bad);stroke-dasharray:4 4;stroke-width:1;vector-effect:non-scaling-stroke}}
.cols{{display:grid;gap:28px;grid-template-columns:minmax(0,1fr)}}@media(min-width:900px){{.cols{{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}}}
.hb{{display:grid;grid-template-columns:9.5em 1fr 3em;gap:10px;align-items:center;margin:8px 0;font-size:14px}}
.track{{height:14px;background:var(--line)}}.track span{{display:block;height:100%;background:var(--acc2)}}
pre{{background:var(--band);border:1px solid var(--line);padding:14px;overflow-x:auto;font-size:13px;white-space:pre-wrap}}
.alt{{background:var(--band)}}a{{color:var(--acc2)}}
footer{{font-size:14px;color:var(--mut)}}
.cta{{display:inline-block;background:var(--acc);color:#fff;padding:10px 16px;font-weight:600;text-decoration:none;margin-right:10px}}
</style>
</head>
<body>
<header class="band"><div class="wrap">
<p class="meta">SMEP Materials Tracker · data as of {as_of:%d %B %Y} · fictional data</p>
<h1>Projects, stock and approvals at a glance</h1>
<p class="head">{e(headline)}.</p>
<div class="kpis">{''.join(f'<div><b>{v}</b><span>{l}</span></div>' for v, l in kpis)}</div>
</div></header>

<section class="band"><div class="wrap">
<h2>How this page is made</h2>
<p class="sub">A mini version of the materials and project tracker used on the Site Maintenance and Engineering Project (SMEP), Cox's Bazar. All data is generated by code and is fictional.</p>
<ol class="pipe">{pipe}</ol>
<p><a class="cta" href="app/">Try the interactive demo</a> <span class="sub">Sign in as a site engineer, project engineer, warehouse, supply chain or admin user and use the system.</span></p>
</div></section>

<section class="band alt"><div class="wrap">
<h2>Projects: progress against time and cost</h2>
<p class="sub">Progress comes from site diary quantities against each activity's plan, weighted by the activity's share of the project. The black tick shows how much of the planned time has passed.</p>
<div class="scroll"><table><thead><tr><th>Project</th><th>Progress</th><th>Schedule</th><th>Planned cost</th><th>Actual cost</th><th>Cost perf.</th></tr></thead>
<tbody>{''.join(prow)}</tbody></table></div>
</div></section>

<section class="band"><div class="wrap">
<h2>Warehouse: when each item runs out</h2>
<p class="sub">{e(fc['lead_time_days'].iloc[0])}-day median restock lead time, measured from past restock requests. Dashed red line: minimum stock level. Stock balances are rebuilt from every movement and checked against the system figure.</p>
<div class="sparks">{''.join(cards)}</div>
<p class="sub">{st_line}</p>
</div></section>

<section class="band alt"><div class="wrap cols">
<div>
<h2>Requests and approvals</h2>
<p class="sub">{len(decided)} decisions by project engineers and supply chain; {rejected} rejected. {len(partials)} partial deliveries created an automatic follow-up request for the balance.</p>
{bars}
</div>
<div>
<h2>Today's approval digest</h2>
<p class="sub">Approvers get a phone notification for each request, and a daily email while anything is still waiting.</p>
<pre>{e(digest)}</pre>
</div>
</div></section>

<section class="band"><div class="wrap">
<h2>Purchase orders to act on</h2>
<div class="scroll"><table><thead><tr><th>PO</th><th>Item</th><th>Balance</th><th>Expiry</th><th>Flag</th></tr></thead><tbody>{po_rows}</tbody></table></div>
</div></section>

<section class="band alt"><div class="wrap">
<h2>Data quality: {n_err} errors, {n_warn} warnings</h2>
<p class="sub">Some of these problems were planted on purpose in the generated data, so the checks have something real to find.</p>
<div class="scroll"><table><thead><tr><th>Severity</th><th>Check</th><th>Table</th><th>Record</th><th>Detail</th></tr></thead><tbody>{dq_rows}</tbody></table></div>
</div></section>

<section class="band"><div class="wrap">
<footer>
<p>Download the outputs: {downloads}</p>
<p>{len(manifest)} flat tables with {int(manifest['rows'].sum()):,} rows are built from the JSON exports. Code and data: <a href="{REPO}">{REPO}</a>.
Portfolio project by Ilhamul Huq; not affiliated with IOM, UNHCR or WFP.</p>
</footer>
</div></section>
</body>
</html>
"""
    (docs / "index.html").write_text(html)
