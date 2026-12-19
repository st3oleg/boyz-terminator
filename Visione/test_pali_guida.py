"""Verifica offline con geometrie sintetiche, senza hardware."""
import unittest
import numpy as np
from pali_guida import candidates, clusters, endpoint


class PoleTests(unittest.TestCase):
    def test_equal_vines_are_ambiguous(self):
        peaks = [dict(y=i*1.2, score=20) for i in range(40)]
        self.assertEqual(candidates(peaks), [])

    def test_variable_spacing_and_no_invented_pole(self):
        peaks = [dict(y=y,score=50) for y in (0,4.7,9.6,19.1,24.1)]
        peaks += [dict(y=y,score=12) for y in (1.2,2.4,6,13.2,18)]
        found = candidates(sorted(peaks,key=lambda p:p["y"]))
        self.assertEqual([p["y"] for p in found],[0,4.7,9.6,19.1,24.1])

    def test_single_scan_is_not_persistent(self):
        data = np.zeros(200)
        self.assertFalse(clusters(data,data,data))
        self.assertIsNone(endpoint(data,data,data,0))

    def test_ignore_isolated_return(self):
        y = np.repeat([0.,1.2,2.4,3.6,7.],150)
        t = np.tile(np.arange(150)*.2,5)
        t[-150:] = 0
        for side,expected in enumerate([0,3.6]):
            self.assertEqual(endpoint(y*0,y,t,side)["y"],expected)


if __name__ == "__main__":
    unittest.main()
