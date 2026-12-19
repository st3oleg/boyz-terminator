"""Prove sintetiche del modello laterale offline."""
import unittest
from scenari_centraggio import run, stats, EVENT, DURATION
from test_simula_centraggio import sample


class StressTests(unittest.TestCase):
    def setUp(self):
        self.rows = [sample(i,progressiva_m=150+i*.08) for i in range(150)]

    def test_symmetric_limits(self):
        for cm, expected in [(20,3),(40,15),(60,60)]:
            right = stats(run(self.rows,cm))
            left = stats(run(self.rows,-cm))
            self.assertAlmostEqual(right["last_cm"],-left["last_cm"],places=4)
            self.assertAlmostEqual(right["last_cm"],expected,delta=.5)
            if cm==60:
                self.assertEqual(right["accepted"],0)
                self.assertEqual(right["samples"],150)

    def test_outages_release_and_reacquire(self):
        for case in ("lidar","fix","solo_sx","solo_dx","falsa_testata"):
            log = run(self.rows,20,case)
            event = [r for r in log if EVENT<=r["t"]<EVENT+DURATION]
            self.assertEqual(len(event),15)
            self.assertTrue(all(not r["accepted"] and r["goal_cm"]==0 for r in event))
            self.assertGreater(event[-1]["residual_cm"],10)
            after = [r for r in log if r["t"]>=EVENT+DURATION]
            self.assertEqual([r["state"] for r in after[:3]],["conferma","conferma","centraggio"])

    def test_crossing(self):
        event = [r for r in run(self.rows,20,"attraversamento") if EVENT<=r["t"]<EVENT+DURATION]
        self.assertTrue(all(r["accepted"] and abs(r["measured_cm"]-20)<1 for r in event))

    def test_replay_preserves_rejections(self):
        log = run(self.rows,40,replay=True)
        self.assertEqual(stats(log)["accepted"],0)
        self.assertAlmostEqual(stats(log)["median_cm"],55)
        self.assertEqual(self.rows[0]["scarto_dx_m"],.15)
