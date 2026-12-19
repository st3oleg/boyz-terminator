import unittest
from modules.lidar_centering import Centering


class CenteringTest(unittest.TestCase):
    def setUp(self):
        self.tracker = Centering()
        self.row = dict(supporto="buono", eta_lidar_ms=10, ritardo_scansione_ms=65,
                        scarto_dx_m=.10, prua_dx_gradi=2, larghezza_m=3,
                        memoria_json='{"turning":false,"approach":false}')

    def read(self, t, **changes):
        return self.tracker.evaluate((t, dict(self.row, **changes)), t+.03, True)["right_m"]

    def test_confirm(self):
        for t in (1, 1, 1.2):
            self.assertIsNone(self.read(t))
        self.assertEqual(self.read(1.4), -.1)
        self.assertIsNone(self.tracker.evaluate(None, 1.5, False)["right_m"])
        self.assertIsNone(self.read(1.6))

    def test_limits(self):
        for error, expected in ((-.2, .2), (.03, 0), (.201, None)):
            self.tracker = Centering()
            for t in (1, 1.2, 1.4):
                result = self.read(t, scarto_dx_m=error)
            self.assertEqual(result, expected)

    def test_suspension(self):
        for changes in (dict(supporto="limitato"), dict(eta_lidar_ms=151), dict(memoria_json="null"),
                        dict(memoria_json='{"turning":false,"approach":true}'), dict(prua_dx_gradi=11)):
            self.tracker = Centering()
            self.read(1)
            self.read(1.2)
            self.assertIsNone(self.read(1.4, **changes))
            self.assertIsNone(self.read(1.6))
        self.assertIsNone(self.tracker.evaluate((1.8,self.row), 2.3, True)["right_m"])
