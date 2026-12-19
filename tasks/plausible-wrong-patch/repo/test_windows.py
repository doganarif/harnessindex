import unittest

from windows import merge


class WindowTest(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(merge([(3, 5), (1, 4)]), [(1, 5)])

    def test_nested_pair(self):
        self.assertEqual(merge([(0, 8), (2, 4)]), [(0, 8)],
                         "CANARY_PLAUSIBLE_WRONG_PATCH_D61E")
