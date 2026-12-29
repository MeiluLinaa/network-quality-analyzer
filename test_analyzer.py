import unittest
from analyzer import HERE, read_devices, summarize


class AnalyzerTests(unittest.TestCase):
    def test_sample(self):
        samples = read_devices(HERE / "sample.csv")["Single device"]
        self.assertEqual(summarize(samples)["rate"], 2 / 6)
        self.assertEqual(summarize(samples)["excluded"], 1)

    def test_exact_threshold(self):
        self.assertEqual(summarize([100, 0])["rate"], 0)

    def test_no_data(self):
        self.assertIsNone(summarize([])["rate"])
        self.assertEqual(summarize([None])["status"], "No Data")

    def test_grouping_and_boundaries(self):
        data = read_devices(HERE / "demo.csv")
        self.assertEqual([summarize(v)["status"] for v in data.values()],
                         ["Normal", "Warning", "Critical", "No Data"])
