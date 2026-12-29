import sqlite3
import tempfile
import unittest
from pathlib import Path
from telemetry import generate, ingest, analyze, metrics, render


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trace.csv"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_injected_events(self):
        generate(self.path)
        self.assertEqual(ingest(self.db, self.path)["inserted"], 14040)
        sites = analyze(self.db)
        events = {s["site"]: [(e["kind"], e["minutes"]) for e in s["incidents"]] for s in sites}
        self.assertEqual(events, {"Kista":[("Delay",12)], "Lund":[],
                                  "Kiruna":[("Gap",6)], "Solna":[("Loss",10)]})
        self.assertEqual(sum(w["state"] == "Delay" for s in sites if s["site"] == "Lund"
                             for w in s["windows"]), 1)

    def test_metrics(self):
        self.assertEqual(metrics([100]*30)["state"], "OK")
        self.assertEqual(metrics([None]*30)["state"], "Loss")
        self.assertEqual(metrics([1]*38 + [None]*2)["state"], "Loss")
        self.assertEqual(metrics([1]*29)["state"], "Gap")
        self.assertEqual(metrics([1, 4, 2])["jitter"], 2.5)
        self.assertEqual(metrics(list(range(1,101)))["p95"], 95)

    def write(self, records):
        self.path.write_text("utc,site,seq,rtt_ms,lost\n" + "".join(
            f"2026-01-01T00:00:00Z,<tag>,{r}\n" for r in records))

    def test_replay_and_rejection(self):
        self.write(["1,5,0","2,nan,0","3,-1,0","4,,0","5,12,1","6,,1"])
        self.assertEqual(ingest(self.db, self.path), dict(inserted=2, duplicates=0, rejected=4))
        self.assertEqual(ingest(self.db, self.path)["duplicates"], 2)
        self.assertIn("&lt;tag&gt;", render(analyze(self.db)))

    def test_conflict_rolls_back(self):
        self.write(["1,5,0","1,6,0"])
        with self.assertRaises(ValueError):
            ingest(self.db, self.path)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM probes").fetchone()[0], 0)
