import os
import tempfile
import unittest
from fastapi.testclient import TestClient
import app
from engine import DATA, validate

class ApiTests(unittest.TestCase):
    def test_api(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["SQLITE_PATH"] = d + "/check.db"
            with TestClient(app.app) as c:
                self.assertEqual(c.get("/").status_code,200)
                self.assertEqual(c.post("/seed").json()["inserted"],720)
                self.assertEqual(c.post("/seed").json()["duplicates"],720)
                self.assertEqual(len(c.get("/events?after=713").json()),7)
                p = dict(probe=1, ts=1735776100, rtt=52, loss=0)
                self.assertEqual(c.post("/readings",json=p).json()["inserted"],1)
                self.assertEqual(c.post("/readings",json=dict(p,rtt=51)).status_code,409)
                self.assertEqual(c.post("/readings",json=dict(p,loss=1)).status_code,422)
                self.assertEqual(c.post("/readings",json=dict(p,rtt=-1)).status_code,422)
                self.assertEqual(c.get("/events?after=720").json()[0]["ts"],p["ts"])

    def test_holdout(self):
        results=validate(DATA)
        self.assertEqual(results["held"],360)
        self.assertGreater(results["detected"],0)
