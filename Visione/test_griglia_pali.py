import unittest
import numpy as np
from griglia_pali import grid, fit_grid


class GridTests(unittest.TestCase):
    def test_grid(self):
        view = dict(basis=np.eye(2), layers=[])
        layers = []
        for i in range(1,5):
            x = i*3
            view["layers"].append(("filari",i,[[x,-10],[x,30]]))
            layers.extend(("testate",i,[[x,y]]) for y in (-10,30))
            for j in range(5):
                if i != 4:
                    layers.append(("pali",i,[[x,4.7*j+.1*i]]))
        step, points = grid(view,layers)
        self.assertAlmostEqual(step,4.7)
        self.assertEqual(len(points),20)
        for row,col,(_,y),error in points:
            self.assertTrue(-3<=y<=23)
            self.assertEqual(error is None,row==4)
        view["layers"][-1] = ("filari",4,[[12,-10],[12,7]])
        self.assertEqual(len(grid(view,layers)[1]),17)
        layers.pop()
        self.assertEqual(len(grid(view,layers)[1]),15)

    def test_insufficient_rows(self):
        self.assertIsNone(fit_grid([(1,4.8*j) for j in range(12)]))
