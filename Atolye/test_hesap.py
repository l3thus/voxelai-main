import unittest
from hesap import toplam


class HesapTesti(unittest.TestCase):
    def test_toplam(self):
        self.assertEqual(toplam(8, 3), 11)
        self.assertEqual(toplam(-4, 1), -3)
        self.assertEqual(toplam(0, 0), 0)


if __name__ == "__main__":
    unittest.main()

