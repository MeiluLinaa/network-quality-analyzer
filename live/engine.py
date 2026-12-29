"""Per-probe forward holdout. Never fit the detector on evaluation data."""
import json
from pathlib import Path
from statistics import median
from sklearn.ensemble import IsolationForest

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "atlas.json").read_text())


def features(point):
    return [point["rtt"] if point["rtt"] is not None else -1, point["loss"]]


def train():
    models = {}
    for probe in sorted({p["probe"] for p in DATA}):
        rows = [p for p in DATA if p["probe"] == probe][:180]
        forest = IsolationForest(n_estimators=120, contamination=.03,
                                 random_state=42, n_jobs=1)
        forest.fit([features(r) for r in rows])
        models[probe] = forest, rows[-1]["ts"], median(r["rtt"] for r in rows if r["rtt"] is not None)
    return models


MODELS = train()


def score(rows):
    results = []
    for probe in sorted({p["probe"] for p in rows}):
        model, cutoff, baseline = MODELS[probe]
        batch = [p for p in rows if p["probe"] == probe]
        margins = model.decision_function([features(p) for p in batch])
        for p, margin in zip(batch, margins):
            results.append({**p, "flag": bool(margin < 0), "score": round(-float(margin), 6),
                            "baseline": round(baseline, 2), "train": p["ts"] <= cutoff})
    return sorted(results, key=lambda x:x["ts"])


def validate(rows):
    held = [p for p in score(rows) if not p["train"]]
    selected = [dict(p, rtt=p["rtt"]+100) for p in held if not p["flag"] and p["rtt"] is not None][::10]
    return dict(held=len(held), flags=sum(p["flag"] for p in held),
                injected=len(selected), detected=sum(p["flag"] for p in score(selected)))


if __name__ == "__main__":
    print(validate(DATA))
    template = (ROOT / "panel.template").read_text()
    (ROOT / "index.html").write_text(template.replace("/*DATA*/null", json.dumps(score(DATA))))
