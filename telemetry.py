"""Minute-level service monitoring. All input timestamps are UTC."""
import argparse
import csv
import json
import math
import random
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
FIELDS = ["utc", "site", "seq", "rtt_ms", "lost"]
WINDOW = 60
MIN_SAMPLES = 30


def generate(path):
    rng = random.Random(2027)
    start = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(FIELDS)
        for t in range(3600):
            minute = t // WINDOW
            for i, site in enumerate(["Kista", "Solna", "Lund", "Kiruna"]):
                if site == "Kiruna" and 28 <= minute < 34:
                    continue
                delay = site == "Kista" and 12 <= minute < 24
                loss = site == "Solna" and 20 <= minute < 30
                spike = site == "Lund" and minute == 41
                lost = int(rng.random() < (0.25 if loss else 0.002))
                ms = rng.gauss(35 + i * 5, 5) + (100 if delay or spike else 0)
                writer.writerow([(start + timedelta(seconds=t)).isoformat(), site,
                                 t, "" if lost else round(ms, 2), lost])


def parse(row):
    moment = datetime.fromisoformat(row["utc"].replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("timezone required")
    site = row["site"].strip()
    seq = int(row["seq"])
    lost = int(row["lost"])
    raw = row["rtt_ms"].strip()
    if not site or seq < 0 or lost not in (0, 1) or bool(raw) == bool(lost):
        raise ValueError("inconsistent observation")
    ms = None if lost else float(raw)
    if ms is not None and (not math.isfinite(ms) or ms < 0):
        raise ValueError("invalid RTT")
    return site, seq, math.floor(moment.timestamp()), ms, lost


def ingest(db, path):
    db.execute("""CREATE TABLE IF NOT EXISTS probes(
        site TEXT, seq INTEGER, ts INTEGER, ms REAL, lost INTEGER,
        PRIMARY KEY(site,seq))""")
    stats = dict(inserted=0, duplicates=0, rejected=0)
    with db, path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if rows.fieldnames != FIELDS:
            raise ValueError("Expected columns: " + ",".join(FIELDS))
        for row in rows:
            try:
                if None in row:
                    raise ValueError("extra fields")
                item = parse(row)
                cursor = db.execute("INSERT OR IGNORE INTO probes VALUES (?,?,?,?,?)", item)
            except (ValueError, TypeError, AttributeError, OverflowError):
                stats["rejected"] += 1
                continue
            if cursor.rowcount:
                stats["inserted"] += 1
            else:
                old = db.execute("SELECT * FROM probes WHERE site=? AND seq=?", item[:2]).fetchone()
                if old != item:
                    raise ValueError(f"Conflicting probe at line {rows.line_num}")
                stats["duplicates"] += 1
    return stats


def metrics(values):
    ok = [x for x in values if x is not None]
    loss = 1 - len(ok) / len(values) if values else None
    p95 = sorted(ok)[math.ceil(.95 * len(ok)) - 1] if ok else None
    jitter = (sum(abs(a-b) for a, b in zip(ok, ok[1:])) / (len(ok)-1)
              if len(ok) > 1 else None)
    if len(values) < MIN_SAMPLES:
        state = "Gap"
    elif loss >= .05 - 1e-12:
        state = "Loss"
    elif p95 > 100:
        state = "Delay"
    else:
        state = "OK"
    return dict(count=len(values), loss=loss, p95=p95, jitter=jitter, state=state)


def incidents(windows):
    # Runs include their first bad minute; a single spike never pages.
    runs = []
    start = 0
    while start < len(windows):
        state = windows[start]["state"]
        end = start + 1
        while end < len(windows) and windows[end]["state"] == state:
            end += 1
        if state != "OK" and end - start >= 2:
            runs.append(dict(kind=state, start=windows[start]["utc"],
                             minutes=end-start, ongoing=end == len(windows)))
        start = end
    return runs


def analyze(db):
    groups = defaultdict(lambda: defaultdict(list))
    for site, ts, ms in db.execute("SELECT site,ts,ms FROM probes ORDER BY site,ts,seq"):
        groups[site][ts // WINDOW].append(ms)
    if not groups:
        raise ValueError("No valid probes")
    first = min(min(g) for g in groups.values())
    last = max(max(g) for g in groups.values())
    if last - first >= 1440:
        raise ValueError("Use one capture of at most 1440 UTC minute buckets")
    result = []
    for site, group in groups.items():
        windows = []
        for minute in range(first, last+1):
            stamp = datetime.fromtimestamp(minute * WINDOW, timezone.utc)
            windows.append(dict(utc=stamp.isoformat(), **metrics(group[minute])))
        result.append(dict(site=site, windows=windows, incidents=incidents(windows)))
    return result


def display(value, fmt=".1f"):
    return "—" if value is None else format(value, fmt)


def render(result):
    parts = []
    for site in result:
        windows = site["windows"]
        cells, rows = [], []
        for w in windows:
            label = w["utc"][11:16]
            state = w["state"]
            p95, loss = display(w["p95"]), display(w["loss"], ".1%")
            cells.append(f'<i class="{state}" title="{label} · {state} · p95 {p95} ms · loss {loss}"></i>')
            rows.append(f'<tr><td>{label}</td><td>{state}</td><td>{w["count"]}</td><td>{p95}</td><td>{loss}</td><td>{display(w["jitter"])}</td></tr>')
        notes = [f'{e["kind"]} · {e["start"][11:16]} UTC · {e["minutes"]} min' +
                 (" · open" if e["ongoing"] else "") for e in site["incidents"]]
        parts.append(f"""<section><h2>{escape(site['site'])}</h2><b>{' / '.join(notes) or 'No sustained incident'}</b>
        <div class="strip">{''.join(cells)}</div>
        <details><summary>Inspect {len(windows)} minute windows</summary>
        <table><tr><th>UTC</th><th>State</th><th>Probes</th><th>p95 ms</th><th>Loss</th><th>Jitter ms</th></tr>{''.join(rows)}</table></details></section>""")
    total = sum(len(s["incidents"]) for s in result)
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Signal Watch | Incident review</title><style>
body{margin:0 auto;padding:4vw;max-width:1000px;background:#0a1a29;color:#e3edf6;font:16px/1.5 system-ui}
h1{font-size:clamp(32px,5vw,56px);margin:8px 0;letter-spacing:-.05em}h2{display:inline;margin-right:24px}
section{padding:20px;margin:12px 0;background:#112a3e;border:1px solid #264259;border-radius:12px}
b,p,summary{color:#afc9db;font-weight:400}.strip{display:flex;gap:2px;margin:14px 0;overflow:auto}
i{display:inline-block;width:12px;height:12px;border-radius:2px}.strip i{height:30px;flex:1;min-width:4px}
.OK{background:#39c3ad}.Delay{background:#ffbf59}.Loss{background:#ff7676}.Gap{background:#8591b4}
summary{cursor:pointer}details{overflow:auto}table{width:100%;text-align:right;font-variant-numeric:tabular-nums}td{border-bottom:1px solid #294457}
</style><small>SIGNAL WATCH &nbsp; / &nbsp; OFFLINE REPLAY</small>""" + f"""
<h1>{total} sustained incidents</h1><p>{result[0]['windows'][0]['utc'][:16]} UTC · {len(result)} sites · 1 minute per block</p>
<i class="OK"></i> Normal &nbsp; <i class="Delay"></i> Delay &nbsp; <i class="Loss"></i> Loss &nbsp; <i class="Gap"></i> Data gap
{''.join(parts)}<p>Two consecutive minutes in the same abnormal state trigger an incident. Hover for metrics. Gaps do not imply packet loss.</p></html>"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", nargs="?", type=Path)
    args = cli.parse_args()
    out = HERE / "output"
    out.mkdir(exist_ok=True)
    source = args.input or out / "synthetic.csv"
    if args.input is None:
        generate(source)
    with sqlite3.connect(":memory:") as db:
        stats = ingest(db, source)
        sites = analyze(db)
    (out / "incidents.json").write_text(json.dumps(dict(source=source.name, stats=stats, sites=sites), indent=2))
    (out / "index.html").write_text(render(sites), encoding="utf-8")
    print(stats, [(s["site"], len(s["incidents"])) for s in sites])
