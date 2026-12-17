import unittest
from types import SimpleNamespace

from modules.route_replay import OrderedRoute
from modules.web_replay import ReplaySession, replay_offset


class ReplayOffsetTest(unittest.TestCase):
    def setUp(self):
        self.session = ReplaySession(SimpleNamespace(closed=False))
        self.route = OrderedRoute([(0, 0), (0, 10), (1, 10), (1, 0)])

    def sample(self, progress=5, heading=90, status="FIX", stamp=10, **extra):
        plan = {"phase": "traccia", "cross_track_error_m": .1, **extra}
        view = (self.route, progress, (.1, 5), heading, None, plan)
        self.session.comparison_input = (view, status, stamp, 10.05, 1.5)
        return replay_offset(self.session, 10.1)

    def test_right_sign_and_active_return_branch(self):
        self.assertEqual(self.sample(heading=85), {
            "offset_m": .1, "angle_deg": 5, "fix_age_ms": 100, "progress_m": 5})
        self.assertEqual(self.sample(16, 270, cross_track_error_m=.9)["offset_m"], .9)
        self.assertEqual(self.route.progress, 0)
        self.assertIsNone(self.route.previous_pose)

    def test_left_of_eastbound_segment(self):
        self.route = OrderedRoute([(-5, 4.9), (5, 4.9)])
        self.assertEqual(self.sample(heading=0)["offset_m"], -.1)

    def test_only_recorder_can_wait_and_never_through_invalid_states(self):
        self.sample()
        self.assertEqual(replay_offset(self.session, 10.1, recording=True)["bearing"], 0)
        self.sample(stamp=9.5)
        self.assertEqual(replay_offset(self.session, 10.1), {"error": "Attesa FIX RTK recente"})
        self.assertEqual(replay_offset(self.session, 10.1, recording=True)["wait_for_fix"], 9.5)
        for kwargs in ({"paused": True}, {"phase": "raccordo"}, {"status": "FLOAT"},
                       {"pivot_required": True}, {"recovery": "rtk"}):
            self.sample(stamp=9.5, **kwargs)
            self.assertNotIn("wait_for_fix", replay_offset(self.session, 10.1, recording=True))

    def test_no_stale_or_ambiguous_measurements(self):
        self.assertIn("error", replay_offset(None, 10))
        self.assertIn("error", replay_offset(self.session, 10))
        for kwargs in ({"stamp": 9.7}, {"stamp": 11}, {"status": "FLOAT"},
                       {"phase": "raccordo"}, {"paused": True}, {"recovery": "rtk"},
                       {"pivot_required": True}, {"heading": 180}, {"cross_track_error_m": .3}):
            with self.subTest(kwargs=kwargs):
                self.assertIn("error", self.sample(**kwargs))
        self.session.stop_reason = "STOP"
        self.assertIn("error", self.sample())
