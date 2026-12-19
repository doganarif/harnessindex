import sqlite3
import unittest

from dispatch import report, seed


class DispatchTest(unittest.TestCase):
    def test_summary(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        seed(db)
        statements = []
        db.set_trace_callback(statements.append)
        rows = report(db)
        self.assertEqual(len(rows), 10000)
        self.assertEqual(rows[2:4], [(3, "zone-3", 6), (4, "zone-4", 0)])
        self.assertLessEqual(len(statements), 3, "CANARY_SQLITE_N_PLUS_1_C215")
