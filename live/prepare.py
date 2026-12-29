"""Rebuild the minimized research fixture from RIPE Atlas measurement 1001."""
import json
import sys
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

URL = "https://atlas.ripe.net/api/v2/measurements/1001/results/?probe_ids=1,14&start=1735689600&stop=1735776000"
raw = json.loads(Path(sys.argv[1]).read_bytes() if len(sys.argv)>1 else urllib.request.urlopen(URL, timeout=60).read())
records = []
for r in raw:
    if r['prb_id'] not in (1,14) or not 1735689600 <= r['timestamp'] < 1735776000: continue
    rtts = [p["rtt"] for p in r["result"] if "rtt" in p]
    records.append(dict(probe=r["prb_id"], ts=r["timestamp"],
                        rtt=round(sum(rtts)/len(rtts),4) if rtts else None,
                        loss=1-len(rtts)/r["sent"]))
records.sort(key=lambda r:r["ts"])
assert len(records)==720
Path('atlas.json').write_text(json.dumps(records,indent=1))
