import unittest

from invoices import Invoice, Session, export


class ExportTest(unittest.TestCase):
    def test_members(self):
        records = {1: Invoice("blue", "receipt")}
        self.assertEqual(export(records, Session("blue"), 1), "receipt")
        with self.assertRaises(LookupError, msg="CANARY_TENANT_ISOLATION_B904"):
            export(records, Session("red"), 1)
