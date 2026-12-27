import unittest
from quality_gates.result import Result, aggregate


class ResultTests(unittest.TestCase):
    def test_codes(self):
        for status, code in [("PASS", 0), ("FAIL", 1), ("ENV_ERROR", 2), ("NOT_RUN", 3)]:
            self.assertEqual(Result("scan", status, evidence={"count": 1}).code, code)

    def test_insufficient_evidence(self):
        self.assertEqual(Result("scan", "PASS").status, "NOT_RUN")
        passed = Result("scan", "PASS", evidence={"count": 1})
        for results, required in [([], []), ([passed], ["scan", "android"]), ([passed, passed], ["scan"])]:
            self.assertNotEqual(aggregate(results, required).code, 0)
        self.assertEqual(aggregate([passed], ["scan"]).code, 0)
        passed.evidence.clear()
        self.assertNotEqual(aggregate([passed], ["scan"]).code, 0)

    def test_failure_propagates(self):
        for status in ("FAIL", "ENV_ERROR", "NOT_RUN"):
            self.assertEqual(aggregate([Result("scan", status)], ["scan"]).status, status)

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            Result("scan", "UNKNOWN")
