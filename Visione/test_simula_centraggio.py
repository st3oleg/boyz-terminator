"""Modello offline del ricentraggio, senza sensori o attuatori."""
import unittest
from datetime import datetime, timedelta, timezone

from simula_centraggio import Simulation, Adaptive, headland_weight


def sample(i, offset=.15, **fields):
    now = datetime(2026,12,17,tzinfo=timezone.utc)+timedelta(seconds=i*.2)
    row = dict(utc=now.isoformat(),campione_utc=(now-timedelta(seconds=.2)).isoformat(),
               stato="rettilineo",pre_curva_o_fine="false",rallentamento="false",
               avviso="",rtk="FIX",fix_valido="true",prua_gradi=10,supporto="buono",
               eta_lidar_ms=10,larghezza_m=3,prua_dx_gradi=0,scarto_dx_m=offset,
               velocita_gps_m_s=.4)
    return dict(row,**fields)


class CenterTests(unittest.TestCase):
    def test_grid_parameters_survive_reset(self):
        sim = Adaptive(1,.2,3)
        sim.update(sample(0))
        sim.update(sample(10))
        self.assertEqual((sim.dead,sim.damping,sim.transition),(.01,.2,3))
        sim.speed = .4
        self.assertEqual(sim.correction(.02,sample(1,progressiva_m=60),.2)[1],"centraggio")
        self.assertEqual(headland_weight(109,3),1)
        self.assertLess(headland_weight(109,7),1)

    def test_damping_reduces_initial_response(self):
        goals = [Adaptive(3,tau,3).correction(.1,sample(1,progressiva_m=60),.2)[0]
                 for tau in (.2,.35,.5)]
        self.assertTrue(goals[0]<goals[1]<goals[2]<0)

    def test_adaptive_dead_band_and_release(self):
        sim = Adaptive()
        for i in range(10):
            self.assertEqual(sim.update(sample(i,.03,progressiva_m=60))["target"],0)
        sim.x = .023
        self.assertEqual(sim.correction(.023,sample(1,progressiva_m=60),.2)[0],0)
        sim.x = -.12
        self.assertEqual(sim.correction(.01,sample(1,progressiva_m=60),.2)[0],-.12)

    def test_adaptive_speed_damping_and_sign(self):
        def target(v,e):
            sim = Adaptive()
            sim.speed = v
            return sim.correction(e,sample(1,progressiva_m=60),.2)[0]
        self.assertLess(target(.2,.1),target(.5,.1))
        self.assertTrue(-.1 < target(.5,.1) < 0)
        self.assertAlmostEqual(target(.5,.1),-target(.5,-.1))
        self.assertAlmostEqual(2*target(.5,.1),target(.5,.2))

    def test_adaptive_headlands_and_invalidity(self):
        self.assertEqual(headland_weight(None),0)
        self.assertEqual(headland_weight(120),0)
        self.assertTrue(1 > headland_weight(108) > headland_weight(111) > 0)
        self.assertAlmostEqual(headland_weight(216.63),headland_weight(0))
        sim = Adaptive()
        for i in range(8):
            sim.update(sample(i,progressiva_m=60))
        self.assertEqual(sim.update(sample(8,progressiva_m=60,stato="curva"))["target"],0)

    def test_symmetric_and_causal(self):
        for sign in (-1,1):
            sim = Simulation()
            seq = [sim.update(sample(i,.15*sign)) for i in range(100)]
            self.assertEqual([r["target"] for r in seq[:2]], [0,0])
            self.assertEqual(seq[2]["shift"],0)
            self.assertLess(seq[2]["target"]*sign,0)
            self.assertLess(abs(seq[-1]["simulated"]),.01)
            self.assertTrue(all(abs(r["yaw"])<=8 for r in seq))

    def test_invalid_breaks_streak(self):
        for change in (dict(stato="curva"),dict(pre_curva_o_fine="true"),dict(rtk="FLOAT"),
                       dict(supporto="limitato"),dict(eta_lidar_ms=300),dict(avviso="stop"),
                       dict(prua_gradi="nan"),dict(velocita_gps_m_s=0)):
            sim = Simulation()
            for i in range(5):
                sim.update(sample(i))
            r = sim.update(sample(5,**change))
            self.assertIsNone(r["simulated"])
            self.assertEqual(r["target"],0)
            self.assertEqual(sim.update(sample(6))["state"],"conferma")

    def test_gap_and_limit(self):
        sim = Simulation()
        for i in range(10):
            r = sim.update(sample(i,.45))
        self.assertEqual(r["target"],-.25)
        self.assertEqual(sim.update(sample(25))["shift"],0)
        self.assertIsNone(sim.update(sample(26,campione_utc=sample(25)["campione_utc"]))["simulated"])
