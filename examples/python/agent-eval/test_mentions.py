from unittest import TestCase

from dataset import mentions


class FactTests(TestCase):
    def test_comparison(self):
        for price in (495.20, 378.90):
            self.assertTrue(mentions("495.20,378.90", price))

    def test_price_formatting(self):
        self.assertTrue(mentions("$1,136.70", 1136.7))
        self.assertFalse(mentions("$1,136.70", 136.7))
        self.assertFalse(mentions("4,95.20", 495.2))
        self.assertFalse(mentions("-$495.20", 495.2))
