"""Analyze latency samples in milliseconds. Run with python3 analyzer.py."""
import argparse
import csv
import math
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_devices(path):
    devices = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        if "latency" not in (rows.fieldnames or []):
            raise ValueError("CSV needs a latency column (milliseconds)")
        for row in rows:
            name = (row.get("device") or "").strip() or "Single device"
            raw = (row["latency"] or "").strip()
            try:
                value = float(raw)
                if value < 0 or not math.isfinite(value):
                    value = None
            except ValueError:
                value = None
            devices.setdefault(name, []).append(value)
    return devices


def status(rate):
    if rate is None:
        return "No Data"
    if rate >= 0.8:
        return "Critical"
    if rate >= 0.5:
        return "Warning"
    return "Normal"


def summarize(samples):
    valid = [x for x in samples if x is not None]
    high = [x for x in valid if x > 100]
    rate = len(high) / len(valid) if valid else None
    return {
        "valid": len(valid), "excluded": len(samples) - len(valid),
        "high": len(high), "rate": rate, "status": status(rate),
        "mean": sum(valid) / len(valid) if valid else None,
    }


def report(path):
    devices = read_devices(path)
    cards = []
    colors = {"Normal": "#087969", "Warning": "#a65a06",
              "Critical": "#b72e49", "No Data": "#586978"}
    for name, samples in devices.items():
        s = summarize(samples)
        rate = "—" if s["rate"] is None else format(s["rate"], ".2%")
        mean = "—" if s["mean"] is None else f'{s["mean"]:.1f} ms'
        label = s["status"]
        print(f'{name}: {rate} {label} | valid {s["valid"]}, excluded {s["excluded"]}')
        bars = []
        for i, value in enumerate(samples, 1):
            color = "#c0cad2" if value is None else "#ca4d40" if value > 100 else "#13857a"
            height = 5 if value is None else min(100, max(2, value / 3))
            text = "excluded" if value is None else f"{value:g} ms"
            bars.append(f'<i title="Sample {i}: {text}" style="height:{height}%;background:{color}"></i>')
        cards.append(f"""<section><header>{escape(name)}<b style="color:{colors[label]}">{label}</b></header>
        <strong>{rate}</strong> above 100 ms
        <div class="chart">{''.join(bars)}</div>
        {s['high']} high / {s['valid']} valid · {s['excluded']} excluded · Mean {mean}</section>""")
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Network quality | Latency report</title><style>
body{background:#eff4f6;color:#41566a;font:16px/1.6 system-ui;margin:5% auto;padding:0 5%;max-width:980px}
h1,header,strong{color:#102f47}h1{margin:0;font-size:clamp(30px,5vw,50px);letter-spacing:-.04em}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:18px}
section{background:white;border-radius:16px;padding:24px;border:1px solid #dce5eb;min-width:0}
header{display:flex;justify-content:space-between;font-weight:650;overflow-wrap:anywhere;gap:12px}
strong{font-size:32px;display:inline-block;margin-top:12px}
.chart{height:108px;display:flex;align-items:end;gap:2px;overflow-x:auto;margin:15px 0;background:linear-gradient(to top,transparent 33%,#bccbd7 33% 34%,transparent 34%)}
i{flex:1;min-width:3px;border-radius:3px 3px 0 0}
</style><h1>Network quality</h1>""" + f"""<p>{escape(path.name)} · {len(devices)} device groups</p>
<main>{''.join(cards) or 'No sample rows.'}</main>
<p>Samples in file order · Green ≤ 100 ms · Red &gt; 100 ms · Gray excluded<br>
Line at 100 ms. Bars capped at 300 ms. Hover for values.</p>
<p>Warning ≥ 50% · Critical ≥ 80% of valid samples above 100 ms. Missing, invalid and negative readings are excluded.</p></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=HERE / "sample.csv")
    args = parser.parse_args()
    output = args.csv.with_suffix(".report.html")
    if output.resolve() == args.csv.resolve():
        parser.error("Choose a CSV input")
    html = report(args.csv)
    output.write_text(html, encoding="utf-8")
    print(output)
