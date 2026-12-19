"""Verifica della geometria senza hardware."""
import unittest
import numpy as np
from ricentra_guida import recenter


class RecenterTests(unittest.TestCase):
    def setUp(self):
        self.route = np.array([[.2, y] for y in range(41)])
        self.layers = [("estremita", 1, [[x,y]]) for x in (-1, 1) for y in (0,40)]
        self.layers += [("centri", 1, [[0,y] for y in span])
                        for span in (range(19),range(22,41))]

    def test_turns_gap_and_fade(self):
        original = self.route.copy()
        result, shifts, _ = recenter(self.route, self.layers, np.eye(2))
        np.testing.assert_array_equal(original,self.route)
        np.testing.assert_array_equal(result[:,1],original[:,1])
        for i in [0,1,2,18,19,20,21,22,38,39,40]:
            np.testing.assert_array_equal(result[i],original[i])
        self.assertTrue(0 < abs(shifts[3]) < abs(shifts[4]) < abs(shifts[5]))
        self.assertAlmostEqual(result[10,0],0)

    def test_unmatched_and_middle(self):
        for lane, cross in [(1,1.),(2,.2)]:
            self.route[:,0] = cross
            layers = [(k,lane,p) for k,_,p in self.layers]
            result,_,_ = recenter(self.route,layers,np.eye(2))
            np.testing.assert_array_equal(result,self.route)

    def test_missing_ends(self):
        with self.assertRaises(ValueError):
            recenter(self.route,self.layers[1:],np.eye(2))
