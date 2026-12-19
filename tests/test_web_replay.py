import asyncio
import json
import math
import tempfile
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from modules.follow_route import GEOFENCE, HOLD_TIMEOUT_S, RouteStop, RoverFollower, replay_parameters
from modules.pure_pursuit import EARTH_RADIUS_M
from modules.route_replay import OrderedRoute
from modules.web_replay import (
    RESUME_CACHE_SECONDS, WEB_REPLAY_HOLD_TIMEOUT_S, WEB_REPLAY_RECOVERY_S, WEB_REPLAY_REPLY_TIMEOUT_S,
    ReplaySession, WebReplay, build_follower, guidance_view_frame, parameter_capability,
)


ROOT = Path(__file__).resolve().parents[1]


class GuidanceViewTest(unittest.TestCase):
    def test_view_uses_current_ordered_progress_and_applied_curvature(self):
        route = OrderedRoute([(0, 0), (15, 0), (30, 0)])
        frame = guidance_view_frame(route, 10, (9.5, 0.4), 35, [(9, 0.4), (10, 0)], {
            "target": {"x_east_m": 11.1, "y_north_m": 0.4},
            "curvature_1pm": 4.0, "command_curvature_1pm": 2.9,
            "phase": "raccordo", "lookahead_m": 0.8,
            "heading_source": "Bussola WT9011DCL", "cross_track_error_m": 0.0,
            "boundary_clearance_m": 8.25, "goal_distance_m": 0.75,
        })
        self.assertEqual(frame["track"][0], [4, 0])
        self.assertEqual(frame["track"][-1], [22, 0])
        self.assertEqual(frame["target"], [11.1, 0.4])
        self.assertEqual(frame["pose"], [9.5, 0.4])
        self.assertEqual(frame["curvature"], 2.9)
        self.assertEqual(frame["remaining_m"], 20)
        self.assertEqual(frame["heading_source"], "Bussola WT9011DCL")
        self.assertEqual(frame["cross_track_error_m"], 0.0)
        self.assertEqual(frame["boundary_clearance_m"], 8.25)
        self.assertEqual(frame["goal_distance_m"], 0.75)
        self.assertIsNone(frame["remaining_route_m"])
        self.assertEqual(frame["connector"], [[9, 0.4], [10, 0]])
        self.assertLessEqual(len(frame["track"]), 91)


class FakeSocket:
    closed = False

    def __init__(self):
        self.messages = asyncio.Queue()
        self.presence_gate = None

    async def send_json(self, message):
        if message["state"] == "presence" and self.presence_gate is not None:
            await self.presence_gate.wait()
        self.messages.put_nowait(message)

    async def until(self, state):
        while True:
            message = await asyncio.wait_for(self.messages.get(), timeout=2)
            if message["state"] == state:
                return message


class FakeFollower:
    sensor_limits = {}
    ordered = None
    route = mission_route = None
    approaching = False
    repeat_loop = False
    pending_rejoin = None
    run_seconds = 30

    def __init__(self):
        self.approach_reference = (None, {"fix_timestamp": time.time()})

    def align(self, *_):
        pass

    def reference_pose_delta(self, *_):
        return 0, 0

    def heading_deg(self, _imu):
        return 0

    def pause_motion(self, _tick):
        pass

    def step(self, gps, *_):
        if gps["rtk_status"] != "FIX":
            raise RouteStop("RTK FIX assente", checks={"rtk": {"ok": False, "detail": "RTK FIX assente"}})
        return (10, 10), {}


class PresenceDiagnosticsTest(unittest.TestCase):
    def test_late_and_unmatched_replies_do_not_renew_presence(self):
        session = ReplaySession(None)
        session.challenge = ("first", 10)
        session.accept_hold("first", 10.1)
        session.challenge = ("second", 10.2)
        session.accept_hold("first", 10.3)
        session.accept_hold("second", 10.7)
        self.assertEqual(session.last_hold, 10)
        self.assertEqual(session.presence_diagnostics(10.9), {
            "sent": 0, "accepted": 1, "late": 1, "unmatched": 1,
            "last_rtt_ms": 100, "last_valid_age_ms": 900,
            "reply_timeout_ms": 1500, "hold_timeout_ms": 4000, "recent_requests": [],
        })
        session.reset_presence()
        self.assertIsNone(session.presence_diagnostics(11)["last_valid_age_ms"])

    def test_automatic_reply_window_is_distinct_from_manual(self):
        manual = ReplaySession(None)
        automatic = ReplaySession(None)
        manual.challenge = automatic.challenge = ("pulse", 10)
        manual.accept_hold("pulse", 11.5)
        automatic.accept_hold("pulse", 11.5, reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        self.assertIsNone(manual.last_hold)
        self.assertEqual(automatic.last_hold, 10)
        automatic.challenge = ("next", 12)
        automatic.accept_hold("next", 13.51, reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        self.assertEqual(automatic.last_hold, 10)

    def test_records_recent_requests_without_exposing_challenge_tokens(self):
        session = ReplaySession(None)
        first = session.request_presence(10.0)
        self.assertIsNone(session.request_presence(11.5))
        second = session.request_presence(11.6)
        session.accept_hold(first, 11.7, reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        session.accept_hold(second, 12.0, reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S,
                            browser={"visibility": "hidden", "dispatch_ms": 1, "buffered_bytes": -1})
        session.request_presence(12.1)
        session.request_presence(13.7)
        recent = session.presence_diagnostics(14.0)["recent_requests"]
        self.assertEqual([entry["outcome"] for entry in recent],
                         ["reply_after_retry", "accepted", "no_reply_before_retry", "pending"])
        self.assertEqual(recent[0]["rtt_ms"], 1700)
        self.assertEqual(recent[1]["browser"], {"visibility": "hidden", "dispatch_ms": 1})
        self.assertTrue(all("challenge" not in entry for entry in recent))


class ResumeCheckpointTest(unittest.TestCase):
    def setUp(self):
        def unexpected(*_):
            self.fail("Trasferire il punto di ripresa non deve comandare i motori")

        self.replay = WebReplay(None, None, unexpected, unexpected, profile_path="unused", fence_path="unused")
        self.source = ReplaySession(None)
        self.destination = ReplaySession(None)
        self.replay.sessions.update((self.source, self.destination))
        self.source.replay_input = {"mission": {"points": []}}
        self.source.resume_progress = 6.4
        self.source.resume_reference = (10, {"fix_timestamp": 100})
        self.source.interruptions = 7

    def test_reconnect_transfers_progress_once_without_claiming_motors(self):
        key = self.source.resume_key
        self.replay.park_checkpoint(self.source, 100)
        self.replay.owner = self.source
        self.assertFalse(self.replay.restore_checkpoint(self.destination, key, 102))
        self.replay.owner = None
        self.assertTrue(self.replay.restore_checkpoint(self.destination, key, 102))
        self.assertEqual(self.destination.resume_progress, 6.4)
        self.assertEqual(self.destination.interruptions, 7)
        self.assertIsNone(self.source.resume_progress)
        self.assertIsNone(self.replay.owner)
        self.assertFalse(self.replay.restore_checkpoint(ReplaySession(None), key, 102))

    def test_reconnect_cannot_restore_an_expired_checkpoint(self):
        self.replay.park_checkpoint(self.source, 100)
        self.assertFalse(self.replay.restore_checkpoint(self.destination, self.source.resume_key,
                                                        100 + RESUME_CACHE_SECONDS))
        self.assertIsNone(self.destination.resume_progress)

    def test_auto_reconnect_is_bounded_and_cancelled_by_operator_stop(self):
        key = self.source.resume_key
        self.replay.park_checkpoint(self.source, 100, reconnect_until=105)
        self.assertFalse(self.replay.restore_checkpoint(self.destination, key, 105, reconnect=True))
        self.replay.stop("Arresto operatore")
        self.assertFalse(self.replay.restore_checkpoint(self.destination, key, 102, reconnect=True))
        self.assertTrue(self.replay.restore_checkpoint(self.destination, key, 102))

    def test_auto_reconnect_preserves_the_checkpoint_key_and_mission_deadline(self):
        key = self.source.resume_key
        self.replay.park_checkpoint(self.source, 100, reconnect_until=105, mission_deadline=113)
        self.assertTrue(self.replay.restore_checkpoint(self.destination, key, 102, reconnect=True))
        self.assertEqual(self.destination.resume_key, key)
        self.assertEqual(self.destination.reconnect_until, 105)
        self.assertEqual(self.destination.reconnect_mission_deadline, 113)
        self.assertIsNone(self.replay.owner)


class ResumePoseTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 500.0
        self.lateral = 0.0
        self.latitude = 45.9047838
        self.longitude = 12.4358194
        fence_path = ROOT / "Geofencing" / GEOFENCE
        self.session = ReplaySession(FakeSocket())
        self.session.replay_input = {
            "mission": {"points": [
                {"lat": self.latitude, "lon": self.longitude_at(distance), "rtk_status": "FIX"}
                for distance in range(13)
            ]},
            "geofence": json.loads(fence_path.read_text(encoding="utf-8-sig")),
        }
        self.session.resume_progress = 2.0
        self.session.resume_reference = (0, {
            "lat": self.latitude, "lon": self.longitude_at(2.0), "fix_timestamp": self.now - 10,
        })
        self.replay = WebReplay(self.snapshot, lambda: (0, 0, True), None, lambda: None,
                                profile_path=ROOT / "profilo_guida.json", fence_path=fence_path)

    def longitude_at(self, distance):
        return self.longitude + math.degrees(distance / (EARTH_RADIUS_M * math.cos(math.radians(self.latitude))))

    def snapshot(self):
        return ({"lat": self.latitude + math.degrees(self.lateral / EARTH_RADIUS_M),
                 "lon": self.longitude_at(2.72), "rtk_status": "FIX", "last_update": self.now - 0.1}, {},
                {"connected": True, "age_seconds": 0.1}, self.now)

    async def prepare_resume(self):
        with patch.object(self.replay, "confirm_resume_stationary", return_value=self.snapshot()[0]):
            await self.replay.prepare(self.session, {}, resume=True)

    async def test_resume_replans_from_stationary_fix_after_braking(self):
        await self.prepare_resume()
        try:
            ready = await self.session.socket.until("ready")
            validation = ready["validation"]
            self.assertTrue(validation["resumed"])
            self.assertAlmostEqual(validation["remaining_seconds"], 110.0)
            self.assertAlmostEqual(validation["approach"][0][1], self.longitude_at(2.72))
            self.assertTrue(ready["checks"]["position"]["ok"])
            self.assertTrue(ready["checks"]["orientation"]["ok"])
            self.assertIn("Direzione GNSS", ready["checks"]["orientation"]["detail"])
            self.assertNotIn("imu", ready["checks"])
        finally:
            self.replay.stop("Fine test")
            await self.session.task

    async def test_resume_rejects_lateral_movement_after_stopping(self):
        self.lateral = 0.4
        with self.assertRaisesRegex(RouteStop, "0.40 m di lato"):
            await self.prepare_resume()
        self.assertTrue(self.session.checks["position"]["ok"])
        self.assertFalse(self.session.checks["orientation"]["ok"])
        lateral = self.session.checks["resume_lateral_m"]
        self.assertAlmostEqual(lateral["actual"], 0.4)
        self.assertEqual(lateral["max"], 0.30)
        self.assertNotIn("resume_forward_m", self.session.checks)
        self.assertIsNone(self.replay.owner)

    async def test_join_nearby_validates_the_middle_without_a_saved_checkpoint(self):
        gps, _, rtcm, now = self.snapshot()
        gps = {**gps, "lon": self.longitude_at(7.0)}
        self.replay.use_compass = True
        self.replay.snapshot = lambda: (
            gps, {"source": "WT9011DCL", "heading_deg": 90, "last_update": now}, rtcm, now,
        )
        self.session.reference = (0, {**gps, "fix_timestamp": now - 0.1})
        self.session.resume_reference = self.session.resume_progress = None
        await self.replay.prepare(self.session, self.session.replay_input, join_nearby=True)
        try:
            ready = await self.session.socket.until("ready")
            validation = ready["validation"]
            self.assertAlmostEqual(validation["join_progress_m"], 7.0, places=2)
            self.assertIsNone(validation["approach"])
            self.assertFalse(validation["resumed"])
            self.assertIsNone(self.session.resume_progress)
        finally:
            self.replay.stop("Fine test")
            await self.session.task

    async def test_stationary_compass_plans_a_short_connector_without_driving(self):
        points = self.session.replay_input["mission"]["points"]
        points.extend(
            {"lat": self.latitude, "lon": self.longitude_at(distance), "rtk_status": "FIX"}
            for distance in range(13, 31)
        )
        self.lateral = 8.0
        gps, _, rtcm, now = self.snapshot()
        gps["lon"] = self.longitude_at(7.0)
        self.replay.use_compass = True
        self.replay.snapshot = lambda: (
            gps, {"source": "WT9011DCL", "heading_deg": 180, "last_update": now}, rtcm, now,
        )
        self.replay.drive = lambda *_: self.fail("La validazione non deve comandare i motori")
        self.session.reference = None

        with patch.object(self.replay, "confirm_resume_stationary", return_value=gps) as confirm:
            await self.replay.prepare(self.session, self.session.replay_input, join_nearby=True,
                                      stationary_compass=True)
        confirm.assert_awaited_once_with(self.session)
        try:
            ready = await self.session.socket.until("ready")
            validation = ready["validation"]
            self.assertTrue(ready["checks"]["alignment"]["ok"])
            self.assertEqual(ready["checks"]["orientation"]["detail"], "Bussola WT9011DCL verificata")
            progress = validation["join_progress_m"]
            self.assertGreaterEqual(progress, 6.99)
            self.assertLessEqual(progress, 15.0)
            self.assertGreater(len(validation["approach"]), 2)
            start, end = validation["approach"][0], validation["approach"][-1]
            self.assertEqual(start, [gps["lat"], gps["lon"]])
            self.assertEqual(validation["entry_radius_m"], 0.5)
            self.assertAlmostEqual(end[0], self.latitude)
            self.assertAlmostEqual(end[1], self.longitude_at(progress))
        finally:
            self.replay.stop("Fine test")
            await self.session.task

    async def test_hub_parameters_require_stationary_validation_and_reach_the_controller(self):
        gps, _, rtcm, now = self.snapshot()
        gps["lon"] = self.longitude_at(7.0)
        self.replay.use_compass = True
        self.replay.snapshot = lambda: (
            gps, {"source": "WT9011DCL", "heading_deg": 90, "last_update": now}, rtcm, now,
        )
        self.replay.drive = lambda *_: self.fail("La validazione non deve comandare i motori")
        selection = self.replay.store_hub_selection(self.session.replay_input["mission"],
                                                    self.session.replay_input["geofence"])
        parameters = {"lookahead_m": 1.5, "lookahead_45_m": 1.0, "max_speed_mps": 0.35, "steering_gain": 1.6,
                      "track_error_m": 0.6, "pivot_seconds": 10, "pwm_min_pct": 42,
                      "pwm_max_pct": 52, "straight_pwm_pct": 47, "accel_pct_per_s": 10, "clearance_m": 1.1,
                      "fix_max_age_s": 0.5, "rtcm_max_age_s": 1.0, "compass_max_age_s": 0.25}
        data = {"hub_selection": selection, "parameters": parameters}
        with self.assertRaisesRegex(RouteStop, "posa confermata a motori fermi"):
            await self.replay.prepare(self.session, data, join_nearby=True)
        self.assertIsNone(self.replay.owner)
        with patch.object(self.replay, "confirm_resume_stationary", return_value=gps) as confirm:
            with self.assertRaisesRegex(ValueError, "max_speed_mps fuori dai limiti"):
                await self.replay.prepare(self.session, {**data, "parameters": {"max_speed_mps": 0.91}},
                                          join_nearby=True, stationary_compass=True)
            await self.replay.prepare(self.session, data, join_nearby=True, stationary_compass=True)
        try:
            ready = await self.session.socket.until("ready")
            accepted = ready["validation"]["parameters"]
            self.assertEqual({key: accepted[key] for key in parameters}, {**parameters, "lookahead_45_m": 1.5})
            self.assertEqual(accepted["lookahead_70_m"], 1.5)
            self.assertEqual(ready["validation"]["guidance"]["lookahead_m"], 1.0)
            self.assertEqual(ready["checks"]["rtk"]["max"], 0.5)
            self.assertEqual(ready["checks"]["rtcm"]["max"], 1.0)
            self.assertIn("1.1 m", ready["checks"]["profile"]["detail"])
            self.assertEqual(self.session.replay_input["parameters"], accepted)
            self.assertEqual(confirm.await_count, 2)
        finally:
            self.replay.stop("Fine test")
            await self.session.task

    def test_replay_parameter_overrides_cannot_weaken_board_limits(self):
        profile = json.loads(self.replay.profile_path.read_text(encoding="utf-8"))
        limits = {"pwm_min_pct": 39, "pwm_max_pct": 71, "accel_pct_per_s": 21, "clearance_m": 0.99,
                  "fix_max_age_s": 1.51, "rtcm_max_age_s": 4.01, "compass_max_age_s": 0.51}
        for key, outside in limits.items():
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                replay_parameters(profile, {key: outside})
        capability = parameter_capability(self.replay.profile_path)
        self.assertEqual(set(capability["additional_fields"]), set(limits) | {"straight_pwm_pct", "lidar_centering"})
        self.assertEqual(replay_parameters(profile, {}, supervised=True)["lidar_centering"], 0)
        self.assertEqual(replay_parameters(profile, {"lidar_centering": 1}, supervised=True)["lidar_centering"], 1)
        for invalid in (True, -1, .5, 2, "1"):
            with self.assertRaises(ValueError):
                replay_parameters(profile, {"lidar_centering": invalid}, supervised=True)
        with self.assertRaises(ValueError):
            replay_parameters(profile, {"lidar_centering": 1})
        self.assertEqual(capability["additional_fields"]["straight_pwm_pct"],
                         {"min": 40, "default": 40, "max": 70})
        self.assertEqual(capability["fields"]["max_speed_mps"]["default"], .9)
        self.assertEqual(replay_parameters(profile, {})["max_speed_mps"], .5)
        for invalid in (39, 45.5, 71, True):
            with self.assertRaises(ValueError):
                replay_parameters(profile, {"straight_pwm_pct": invalid}, supervised=True)
        with self.assertRaises(ValueError):
            replay_parameters(profile, {"straight_pwm_pct": 47, "pwm_max_pct": 45}, supervised=True)
        with self.assertRaises(ValueError):
            replay_parameters(profile, {"straight_pwm_pct": 47})
        self.assertTrue(set(capability["fields"]).isdisjoint(limits))
        self.assertEqual(capability["fields"]["lookahead_m"], {"default": 1.0, "min": 0.5, "max": 3.0})
        for value in (0.49, 3.01):
            with self.subTest(lookahead_m=value), self.assertRaisesRegex(ValueError, "lookahead_m"):
                replay_parameters(profile, {"lookahead_m": value}, supervised=True)

    async def test_trial_compass_age_limit_blocks_an_otherwise_valid_pose(self):
        gps, _, rtcm, now = self.snapshot()
        self.replay.use_compass = True
        self.replay.snapshot = lambda: (
            gps, {"source": "WT9011DCL", "heading_deg": 90, "last_update": now - 0.3}, rtcm, now,
        )
        selection = self.replay.store_hub_selection(self.session.replay_input["mission"],
                                                    self.session.replay_input["geofence"])
        data = {"hub_selection": selection, "parameters": {"compass_max_age_s": 0.25}}
        with patch.object(self.replay, "confirm_resume_stationary", return_value=gps):
            with self.assertRaisesRegex(RouteStop, "Bussola WT9011DCL assente"):
                await self.replay.prepare(self.session, data, join_nearby=True, stationary_compass=True)
        self.assertEqual(self.session.checks["orientation"]["max"], 0.25)
        self.assertIsNone(self.replay.owner)

    async def test_stationary_compass_requires_a_fresh_calibrated_heading(self):
        gps, _, _, _ = self.snapshot()
        self.replay.use_compass = True
        with patch.object(self.replay, "confirm_resume_stationary", return_value=gps):
            with self.assertRaisesRegex(RouteStop, "Bussola WT9011DCL assente"):
                await self.replay.prepare(self.session, self.session.replay_input, join_nearby=True,
                                          stationary_compass=True)
        self.assertFalse(self.session.checks["orientation"]["ok"])
        self.assertIsNone(self.replay.owner)

    def test_tangent_connector_rejects_excessive_lateral_error(self):
        self.lateral = 8.0
        gps, _, rtcm, now = self.snapshot()
        gps["lon"] = self.longitude_at(7.0)
        imu = {"source": "WT9011DCL", "heading_deg": 180, "last_update": now}
        reference = (-90, {**gps, "fix_timestamp": gps["last_update"]})
        follower = build_follower(self.session.replay_input, reference, self.replay.profile_path,
                                  self.replay.fence_path, use_compass=True, join_nearby=True)
        follower.align(gps, imu, rtcm, now)

        displaced = {**gps, "lat": gps["lat"] - math.degrees(2 / EARTH_RADIUS_M),
                     "lon": self.longitude_at(4.0), "last_update": now + 0.1}
        with self.assertRaisesRegex(RouteStop, "Errore laterale oltre 1 m") as stopped:
            follower.step(displaced, {**imu, "last_update": now + 0.2}, rtcm, now + 0.2, 1, 0.2)
        failure = stopped.exception.checks["approach_error_m"]
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["max"], 1.0)
        self.assertGreater(failure["actual"], failure["max"])
        self.assertEqual(failure["unit"], "m")
        self.assertNotIn("track_error_m", stopped.exception.checks)

    def test_connector_stops_and_pivots_in_place_before_following_from_either_side(self):
        self.replay.use_compass = True
        for side, departure in [(1, 180), (-1, 0)]:
            with self.subTest(departure=departure):
                self.lateral = side * 2.0
                gps, _, rtcm, now = self.snapshot()
                gps["lon"] = self.longitude_at(7.0)
                reference = (90 - departure, {**gps, "fix_timestamp": gps["last_update"]})
                data = {**self.session.replay_input, "parameters": {"lookahead_m": 1.5}}
                follower = build_follower(data, reference, self.replay.profile_path,
                                          self.replay.fence_path, use_compass=True, join_nearby=True)
                def sample(heading, time):
                    return {"source": "WT9011DCL", "heading_deg": heading, "last_update": time}
                follower.align(gps, sample(departure, now), rtcm, now)
                self.assertTrue(follower.approaching)
                self.assertEqual(follower.route.controller.lookahead_m, 1.0)
                self.assertGreaterEqual(follower.join_progress_m, 6.99)
                near = {**gps, "lat": self.latitude, "lon": self.longitude_at(follower.join_progress_m),
                        "last_update": now + 0.2}
                entry_progress = follower.ordered.progress

                def step(at, heading, *, fix_at=None):
                    fix = {**near, "last_update": now + (at if fix_at is None else fix_at)}
                    return follower.step(fix, sample(heading, now + at), rtcm, now + at, at, 0.2)

                command, plan = step(0.2, departure)
                self.assertEqual((command, plan["phase"]), ((0, 0), "allineamento"))
                self.assertEqual(step(0.4, departure, fix_at=0.2)[0], (0, 0))
                self.assertIsNone(follower.pivot_start)
                self.assertEqual(step(0.6, departure)[0], (0, 0))
                command, plan = step(0.8, departure - side * 10)
                self.assertEqual(plan["phase"], "rotazione")
                self.assertLess(command[0] * command[1], 0)
                self.assertEqual(follower.ordered.progress, entry_progress)
                self.assertEqual(step(1.0, 90)[0], (0, 0))
                self.assertEqual(step(1.2, 90, fix_at=1.0)[0], (0, 0))
                self.assertEqual(step(1.4, 90)[0], (0, 0))
                command, plan = step(1.6, 90)
                self.assertEqual(plan["phase"], "traccia")
                self.assertEqual(plan["lookahead_m"], 1.5)
                self.assertTrue(all(pct > 0 for pct in command))

    def test_overshooting_the_connector_stops_and_replans_a_forward_entry(self):
        self.lateral = 1.3
        gps, _, rtcm, now = self.snapshot()
        gps["lon"] = self.longitude_at(7.0)
        imu = {"source": "WT9011DCL", "heading_deg": 90, "last_update": now}
        follower = build_follower(self.session.replay_input, (0, gps), self.replay.profile_path,
                                  self.replay.fence_path, use_compass=True, join_nearby=True)
        follower.align(gps, imu, rtcm, now)
        a, b = follower.route.path[-2:]
        delta = (b[0] - a[0], b[1] - a[1])
        overshot = tuple(end + d * 0.7 / math.hypot(*delta) for end, d in zip(b, delta))
        lat, lon = follower.route.latlon_at(overshot)
        progress = follower.join_progress_m

        def step(at):
            sample = {**gps, "lat": lat, "lon": lon, "last_update": now + at}
            return follower.step(sample, {**imu, "last_update": now + at}, rtcm, now + at, at, 0.2)

        command, plan = step(0.2)
        self.assertEqual((command, plan["phase"]), ((0, 0), "allineamento"))
        self.assertIsNone(follower.pending_rejoin)
        command, plan = step(0.4)
        self.assertEqual((command, plan["recovery"]), ((0, 0), "forward_rejoin_wait"))
        self.assertEqual(follower.pending_rejoin[0], progress)
        self.assertEqual(step(1.0)[0], (0, 0))
        next_entry = progress + 1.5
        connector = (2.0, [overshot, follower.ordered.point_at(next_entry)])
        plans = [RouteStop("Il Rover guarda dalla parte opposta"), (next_entry, connector)]
        with patch("modules.follow_route.nearby_entry", side_effect=plans) as replan:
            command, plan = step(2.6)
        self.assertEqual((command, plan["recovery"]), ((0, 0), "forward_rejoin"))
        self.assertEqual(replan.call_args.kwargs["after_progress"], progress)
        self.assertTrue(replan.call_args.kwargs["pivot_before_connector"])
        self.assertEqual(follower.entry_progress, next_entry)
        self.assertTrue(follower.approaching)

    def test_heading_changes_only_after_a_distinct_fix_with_displacement(self):
        snapshot = self.snapshot()
        follower = build_follower(self.session.replay_input, (0, snapshot[0]), self.replay.profile_path,
                                  self.replay.fence_path, resume_from_m=2)
        follower.align(*snapshot)
        gps, _, _, now = snapshot
        small_move = {**gps, "last_update": now + 0.5, "lon": self.longitude_at(2.76),
                      "lat": self.latitude + math.degrees(0.02 / EARTH_RADIUS_M)}
        later = {**gps, "last_update": now + 1, "lon": self.longitude_at(2.84),
                 "lat": self.latitude + math.degrees(0.06 / EARTH_RADIUS_M)}
        follower.update_gnss_heading({**later, "last_update": gps["last_update"]}, now)
        self.assertEqual(follower.heading_deg({}), 0)
        follower.update_gnss_heading(small_move, now + 0.5)
        self.assertEqual(follower.heading_deg({}), 0)
        follower.update_gnss_heading(later, now + 1)
        self.assertAlmostEqual(follower.heading_deg({}), 26.565, places=2)

    def test_wt9011dcl_updates_guidance_without_new_gnss_fix(self):
        gps, _, rtcm, now = self.snapshot()
        follower = build_follower(self.session.replay_input, (0, gps), self.replay.profile_path,
                                  self.replay.fence_path, resume_from_m=2, use_compass=True)
        imu = {"source": "WT9011DCL", "heading_deg": 90, "last_update": now - 0.1}
        initial = follower.align(gps, imu, rtcm, now)
        _, changed = follower.step(gps, {**imu, "heading_deg": 100}, rtcm, now + 0.2, 1, 0.2)
        self.assertEqual(changed["heading_source"], "Bussola WT9011DCL")
        self.assertNotEqual(initial["curvature_1pm"], changed["curvature_1pm"])
        with self.assertRaisesRegex(RouteStop, "Bussola WT9011DCL"):
            follower.step(gps, imu, rtcm, now + 0.6, 1.4, 0.4)

    def test_wt9011dcl_requires_reverse_calibration_for_turning_at_the_start(self):
        gps, _, rtcm, now = self.snapshot()
        profile = json.loads(self.replay.profile_path.read_text(encoding="utf-8-sig"))
        for key in ("left_reverse_curve", "right_reverse_curve"):
            profile["motor_calibration"].pop(key, None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profilo.json"
            path.write_text(json.dumps(profile), encoding="utf-8")
            follower = build_follower(self.session.replay_input, (0, gps), path,
                                      self.replay.fence_path, use_compass=True)
        imu = {"source": "WT9011DCL", "heading_deg": 270, "last_update": now}
        with self.assertRaisesRegex(RouteStop, "curve motore in retromarcia"):
            follower.align(gps, imu, rtcm, now)

    def test_wt9011dcl_turns_from_180_and_resumes_forward(self):
        gps, _, rtcm, now = self.snapshot()
        profile = json.loads(self.replay.profile_path.read_text(encoding="utf-8-sig"))
        motor = profile["motor_calibration"]
        # Curves for the simulated driver only.
        motor.update(left_reverse_curve=motor["left_curve"], right_reverse_curve=motor["right_curve"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profilo.json"
            path.write_text(json.dumps(profile), encoding="utf-8")
            follower = build_follower(self.session.replay_input, (0, gps), path, self.replay.fence_path,
                                      use_compass=True)
        imu = {"source": "WT9011DCL", "heading_deg": 270, "last_update": now}
        with patch.object(follower.route, "boundary_clearance", return_value=follower.clearance + 0.1):
            with self.assertRaisesRegex(RouteStop, "Margine dal geofence"):
                follower.align(gps, imu, rtcm, now)
        plan = follower.align(gps, imu, rtcm, now)
        self.assertTrue(plan["pivot_required"])
        self.assertGreater(plan["target"]["x_east_m"], follower._position(gps)[0])
        command, first = follower.step(gps, imu, rtcm, now, 0, 0.2)
        self.assertEqual(command, (0, 0))
        left_turn = first["target_heading_error_deg"] > 0
        heading = 270 - 10 if left_turn else 270 + 10
        command, turning = follower.step(gps, {**imu, "heading_deg": heading}, rtcm, now + 0.2, 0.2, 0.2)
        self.assertEqual(turning["phase"], "rotazione")
        self.assertLess(command[0] * command[1], 0)
        self.assertEqual(command[0] < 0, left_turn)
        heading = 270 - 60 if left_turn else (270 + 60) % 360
        follower.step(gps, {**imu, "heading_deg": heading}, rtcm, now + 0.3, 0.3, 0.1)
        aligned = {**imu, "heading_deg": 90, "last_update": now + 0.4}
        command, _ = follower.step(gps, aligned, rtcm, now + 0.4, 0.4, 0.1)
        self.assertEqual(command, (0, 0))
        command, plan = follower.step(gps, aligned, rtcm, now + 0.5, 0.5, 0.1)
        self.assertEqual(plan["phase"], "traccia")
        self.assertGreater(min(command), 0)

    async def test_wt9011dcl_loss_neutralizes_motor_commands(self):
        stamp = self.now
        gps, _, rtcm, _ = self.snapshot()
        self.replay.use_compass = True
        self.replay.snapshot = lambda: (
            {**gps, "last_update": self.now},
            {"source": "WT9011DCL", "heading_deg": 90, "last_update": stamp},
            rtcm, self.now,
        )
        commands = asyncio.Queue()
        self.replay.drive = lambda left, right: commands.put_nowait((left, right))
        self.replay.neutral = lambda: commands.put_nowait((0, 0))
        await self.prepare_resume()
        try:
            pulse = await self.session.socket.until("presence")
            self.session.accept_hold(pulse["challenge"], time.monotonic(),
                                     reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
            self.assertNotEqual(await asyncio.wait_for(commands.get(), 1), (0, 0))
            self.now += 0.6
            stopped = await self.session.socket.until("stopped")
            self.assertIn("Bussola WT9011DCL", stopped["detail"])
            self.assertEqual(await asyncio.wait_for(commands.get(), 1), (0, 0))
        finally:
            self.replay.stop("Fine test")
            await asyncio.wait_for(self.session.task, 2)

    async def test_resume_does_not_renew_expired_orientation(self):
        self.session.resume_reference[1]["fix_timestamp"] = self.now - 121
        with self.assertRaisesRegex(RouteStop, "121.0 s"):
            await self.prepare_resume()
        self.assertIsNone(self.replay.owner)

    async def test_initial_start_attributes_drift_to_gnss(self):
        self.session.reference = self.session.resume_reference
        with self.assertRaisesRegex(RouteStop, "Spostamento GNSS 0.72 m"):
            await self.replay.prepare(self.session, self.session.replay_input)
        self.assertFalse(self.session.checks["position"]["ok"])
        self.assertTrue(self.session.checks["orientation"]["ok"])
        self.assertIsNone(self.replay.owner)


class ReplayPingTest(unittest.IsolatedAsyncioTestCase):
    async def test_control_ping_echoes_the_id_without_renewing_presence(self):
        disconnect = asyncio.Event()
        text_message = object()

        class ControlSocket(FakeSocket):
            async def prepare(self, _request):
                pass

            async def __aiter__(self):
                yield SimpleNamespace(type=text_message, data=json.dumps({"type": "ping", "ping_id": 7}))
                await disconnect.wait()

        socket = ControlSocket()
        web = SimpleNamespace(WebSocketResponse=lambda **_: socket, WSMsgType=SimpleNamespace(TEXT=text_message))
        replay = WebReplay(lambda: None, lambda: (0, 0, True), lambda *_: None, lambda: None,
                           profile_path=ROOT / "profilo_guida.json", fence_path=ROOT / "Geofencing" / GEOFENCE)
        with patch.dict("sys.modules", {"aiohttp": SimpleNamespace(web=web)}):
            task = asyncio.create_task(replay.handle(None))
            try:
                self.assertTrue((await socket.until("capabilities"))["ws_ping"])
                session = next(iter(replay.sessions))
                self.assertEqual((await socket.until("pong"))["ping_id"], 7)
                self.assertIsNone(session.last_hold)
                self.assertIsNone(replay.owner)
            finally:
                disconnect.set()
                await task


class WebReplayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.socket = FakeSocket()
        self.session = ReplaySession(self.socket)
        self.commands = asyncio.Queue()
        self.fix = "FIX"
        self.replay = WebReplay(self.snapshot, lambda: (0, 0, True),
                                lambda left, right: self.commands.put_nowait((left, right)),
                                lambda: self.commands.put_nowait((0, 0)),
                                profile_path=ROOT / "profilo_guida.json",
                                fence_path=ROOT / "Geofencing" / GEOFENCE)
        self.replay.owner = self.session
        self.follower = FakeFollower()
        self.task = asyncio.create_task(self.replay.run(self.session, self.follower, 30))

    async def asyncTearDown(self):
        self.replay.stop("Fine test")
        await asyncio.wait_for(self.task, timeout=2)

    def snapshot(self):
        now = time.time()
        return ({"rtk_status": self.fix, "last_update": now, "lat": 45, "lon": 11}, {"last_update": now},
                {"connected": True, "age_seconds": 0.1}, now)

    async def hold(self):
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic(), reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        await self.socket.until("running")
        self.assertEqual(await asyncio.wait_for(self.commands.get(), 1), (10, 10))

    async def test_stale_presence_never_starts_and_stop_releases_ownership(self):
        await self.socket.until("ready")
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic() + WEB_REPLAY_HOLD_TIMEOUT_S,
                                 reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        await self.socket.until("presence")
        self.assertTrue(self.commands.empty())
        self.replay.stop("Arresto operatore")
        status = await self.socket.until("stopped")
        self.assertEqual(status["detail"], "Arresto operatore")
        self.assertIsNone(self.replay.owner)

    async def test_loss_of_presence_stops_motion(self):
        await self.hold()
        status = await self.socket.until("stopped")
        self.assertIn("presenza", status["detail"])
        self.assertEqual(status["presence"]["accepted"], 1)
        self.assertGreaterEqual(status["presence"]["last_valid_age_ms"], round(1000 * WEB_REPLAY_HOLD_TIMEOUT_S))
        failure = status["checks"]["presence"]
        self.assertFalse(failure["ok"])
        self.assertEqual(failure["actual"], status["presence"]["last_valid_age_ms"])
        self.assertEqual(failure["max"], 1000 * WEB_REPLAY_HOLD_TIMEOUT_S)
        self.assertEqual(status["presence"]["recent_requests"][-1]["outcome"], "pending")
        self.assertTrue(any(entry["outcome"] == "no_reply_before_retry"
                            for entry in status["presence"]["recent_requests"]))
        commands = []
        while not self.commands.empty():
            commands.append(self.commands.get_nowait())
        self.assertEqual(commands[-1], (0, 0))

    async def test_missed_reply_pauses_until_a_new_reply_and_stationary_fixes(self):
        self.session.allow_presence_recovery = True
        await self.hold()
        pulse = await self.socket.until("presence")
        _, issued = self.session.challenge
        self.session.accept_hold(pulse["challenge"], issued + WEB_REPLAY_REPLY_TIMEOUT_S + 0.116,
                                 reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        alert = await self.socket.until("drive_alert")
        self.assertEqual(alert["timing"]["kind"], "presence")
        paused_commands = []
        while not self.commands.empty():
            paused_commands.append(self.commands.get_nowait())
        self.assertEqual(paused_commands[-1], (0, 0))
        self.assertIs(self.replay.owner, self.session)
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic(), reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S)
        self.assertEqual(await asyncio.wait_for(self.commands.get(), 1), (10, 10))

    async def test_live_link_can_recover_while_the_original_rtk_timer_is_still_running(self):
        self.session.allow_presence_recovery = True
        self.follower.confirm_faults = True
        self.follower.rtk_wait_since = None
        self.follower.observe_rtk_recovery = lambda checks, tick: RoverFollower.observe_rtk_recovery(
            self.follower, checks, tick)
        def monitor(gps, _imu, _rtcm, _now, tick, **_):
            checks = {"rtk": {"ok": gps["rtk_status"] == "FIX", "detail": "RTK FIX assente (stato FLOAT)"}}
            self.follower.observe_rtk_recovery(checks, tick)
            return checks, (None, None), None

        self.follower.monitor_safety = monitor
        step = self.follower.step

        def guarded_step(gps, *rest):
            if gps["rtk_status"] == "FLOAT":
                checks = {"rtk": {"ok": False, "detail": "RTK FIX assente (stato FLOAT)"}}
                self.follower.observe_rtk_recovery(checks, rest[-2])
                return (0, 0), {"alert": checks["rtk"]["detail"], "paused": True, "checks": checks}
            return step(gps, *rest)

        self.follower.step = guarded_step
        with patch("modules.web_replay.WEB_REPLAY_RECOVERY_S", 1.0), patch("modules.web_replay.WEB_REPLAY_REPLY_TIMEOUT_S", 0.8):
            await self.hold()
            self.fix = "FLOAT"
            for kind in ("rtk", "presence"):
                while True:
                    alert = await self.socket.until("drive_alert")
                    if (alert["timing"] or {}).get("kind") == kind:
                        break
                if kind == "rtk":
                    rtk_since = self.follower.rtk_wait_since
                    while not self.commands.empty():
                        self.commands.get_nowait()
            self.assertGreater(alert["timing"]["rtk_elapsed_s"], alert["timing"]["elapsed_s"])

            async def answer_presence():
                while True:
                    pulse = await self.socket.until("presence")
                    self.session.accept_hold(pulse["challenge"], time.monotonic(), reply_timeout=0.8)

            answers = asyncio.create_task(answer_presence())
            try:
                await asyncio.sleep(1.2)
                self.assertIs(self.replay.owner, self.session)
                self.assertEqual(self.follower.rtk_wait_since, rtk_since)
                self.assertFalse(self.commands.empty())
                while not self.commands.empty():
                    self.assertEqual(self.commands.get_nowait(), (0, 0))
            finally:
                answers.cancel()
                await asyncio.gather(answers, return_exceptions=True)

    async def test_slow_presence_send_does_not_hold_the_control_loop(self):
        pulse = await self.socket.until("presence")
        sending = asyncio.Event()
        release = asyncio.Event()
        drive_during_send = asyncio.Event()
        send_status = self.session.status
        drive = self.replay.drive

        async def hold_status(state, detail, **extra):
            if state == "presence":
                sending.set()
                await release.wait()
            await send_status(state, detail, **extra)

        def watch_drive(*command):
            if sending.is_set() and not release.is_set() and command == (10, 10):
                drive_during_send.set()
            drive(*command)

        # Test ordering rather than competing with the 250 ms send timeout.
        with patch.object(self.session, "status", hold_status), patch.object(self.replay, "drive", watch_drive):
            self.session.accept_hold(pulse["challenge"], time.monotonic())
            try:
                await asyncio.wait_for(drive_during_send.wait(), 0.75)
            finally:
                release.set()

    async def test_presence_send_timeout_stops_motors(self):
        pulse = await self.socket.until("presence")
        self.socket.presence_gate = asyncio.Event()
        self.session.accept_hold(pulse["challenge"], time.monotonic())
        await self.socket.until("running")
        await self.socket.until("stopped")
        self.assertEqual(self.session.stop_reason, "Connessione con l’operatore interrotta")
        commands = []
        while not self.commands.empty():
            commands.append(self.commands.get_nowait())
        self.assertEqual(commands[-1], (0, 0))

    async def test_operator_stop_neutralizes_immediately(self):
        await self.hold()
        self.replay.stop("Arresto operatore")
        self.assertEqual(self.commands.get_nowait(), (0, 0))
        await self.socket.until("stopped")

    async def test_loss_of_fix_neutralizes_motion(self):
        await self.hold()
        self.fix = "FLOAT"
        status = await self.socket.until("stopped")
        self.assertEqual(status["detail"], "RTK FIX assente")
        self.assertFalse(status["checks"]["rtk"]["ok"])
        self.assertEqual(self.commands.get_nowait(), (0, 0))

    async def test_connection_closed_neutralizes_motion(self):
        await self.hold()
        self.socket.closed = True
        await asyncio.wait_for(self.task, 1)
        self.assertEqual(self.commands.get_nowait(), (0, 0))
        self.assertIsNone(self.replay.owner)


class ReconnectRtkTest(unittest.IsolatedAsyncioTestCase):
    async def test_replacing_socket_does_not_renew_a_running_pose_deadline(self):
        session = ReplaySession(FakeSocket())
        session.reconnect_generation = 0
        session.reconnect_pose_deadline = 102.0
        tick = 100.0

        async def advance(_):
            nonlocal tick
            tick += 1

        def snapshot():
            return ({"rtk_status": "FIX", "lat": 45, "lon": 11, "last_update": tick},
                    {}, {"connected": True, "age_seconds": 0.1}, tick)

        replay = WebReplay(snapshot, lambda: (0, 0, False), None, None, profile_path="unused", fence_path="unused")
        clock = SimpleNamespace(monotonic=lambda: tick, time=lambda: tick)
        with patch("modules.web_replay.time", clock), patch("modules.web_replay.asyncio.sleep", advance):
            with self.assertRaisesRegex(RouteStop, "Posa non confermata"):
                await replay.confirm_resume_stationary(session, link_deadline=105.0)
        self.assertEqual(tick, 102.0)

    async def test_new_socket_can_confirm_pose_after_link_deadline(self):
        session = ReplaySession(FakeSocket())
        session.reconnect_generation = 0
        session.reconnect_rtk_since = 96.0
        session.reconnect_last_fix = 95.0
        tick = 100.0
        deadline = tick + WEB_REPLAY_RECOVERY_S

        async def advance(_):
            nonlocal tick
            self.assertEqual(session.reconnect_rtk_since, 96.0)
            tick += 1
            if tick >= 110:
                session.last_hold = tick
                session.presence_confirmed_at = tick

        def snapshot():
            return ({"rtk_status": "FIX" if tick >= 118 else "FLOAT",
                     "lat": 45, "lon": 11, "last_update": tick},
                    {}, {"connected": True, "age_seconds": 0.1}, tick)

        replay = WebReplay(snapshot, lambda: (0, 0, True), None, None, profile_path="unused", fence_path="unused")
        clock = SimpleNamespace(monotonic=lambda: tick, time=lambda: tick)
        with patch("modules.web_replay.time", clock), patch("modules.web_replay.asyncio.sleep", advance):
            stopped = await replay.confirm_resume_stationary(session, link_deadline=deadline)
        self.assertEqual(stopped["last_update"], 119.0)
        self.assertIsNone(session.reconnect_rtk_since)

    async def test_each_outage_expires_at_its_own_deadline(self):
        for rtk_since, expected_tick, expected_message in (
            (60.0, 115.0, "Comando di presenza operatore scaduto"),
            (42.0, 102.0, "Ripresa RTK scaduta"),
        ):
            with self.subTest(rtk_since=rtk_since):
                session = ReplaySession(FakeSocket())
                session.reconnect_generation = 0
                session.reconnect_rtk_since = rtk_since
                tick = 100.0
                deadline = tick + WEB_REPLAY_RECOVERY_S

                async def advance(_):
                    nonlocal tick
                    tick += 1

                def snapshot():
                    return ({"rtk_status": "FLOAT", "last_update": tick},
                            {}, {"connected": True, "age_seconds": 0.1}, tick)

                replay = WebReplay(snapshot, lambda: (0, 0, True), None, None,
                                   profile_path="unused", fence_path="unused")
                clock = SimpleNamespace(monotonic=lambda: tick, time=lambda: tick)
                with patch("modules.web_replay.time", clock), patch("modules.web_replay.asyncio.sleep", advance):
                    with self.assertRaisesRegex(RouteStop, expected_message):
                        await replay.confirm_resume_stationary(session, link_deadline=deadline)
                self.assertEqual(tick, expected_tick)


class TraceRecordingTest(unittest.IsolatedAsyncioTestCase):
    async def test_streams_drive_and_stop_samples_without_writing_a_file(self):
        class RotationFollower(FakeFollower):
            def step(self, gps, *args):
                command, plan = super().step(gps, *args)
                return command, {**plan, "phase": "rotazione", "alert": "Rotazione lenta",
                                 "target_heading_deg": 120, "target_heading_error_deg": -30}

        socket = FakeSocket()
        session = ReplaySession(socket)
        follower = RotationFollower()
        fix = "FIX"
        fix_at = time.time()
        commands = asyncio.Queue()

        def snapshot():
            now = time.time()
            return ({"lat": 45.9, "lon": 12.4, "rtk_status": fix, "last_update": fix_at}, {},
                    {"connected": True, "age_seconds": 0.1}, now)

        with tempfile.TemporaryDirectory() as path:
            replay = WebReplay(snapshot, lambda: (0, 0, True), lambda *pwm: commands.put_nowait(pwm),
                               lambda: commands.put_nowait((0, 0)), profile_path=ROOT / "profilo_guida.json",
                               fence_path=ROOT / "Geofencing" / GEOFENCE, log_dir=path)
            replay.owner = session
            task = asyncio.create_task(replay.run(session, follower, 30, record_trace=True))
            try:
                await socket.until("ready")
                self.assertTrue(commands.empty())
                pulse = await socket.until("presence")
                session.accept_hold(pulse["challenge"], time.monotonic())
                self.assertTrue((await socket.until("running"))["trace_recording"])
                samples = (await socket.until("trace_samples"))["samples"]
                samples += (await socket.until("trace_samples"))["samples"]
                self.assertGreaterEqual(len(samples), 2)
                fix = "FLOAT"
                fix_at = time.time()
                while True:
                    message = await asyncio.wait_for(socket.messages.get(), timeout=2)
                    if message["state"] == "trace_samples":
                        samples.extend(message["samples"])
                    elif message["state"] == "stopped":
                        break
                self.assertEqual([sample["sequence"] for sample in samples], list(range(message["trace_sample_count"])))
                first, last = samples[0], samples[-1]
                self.assertEqual((first["lat"], first["lon"], first["heading_deg"], first["pwm"]), (45.9, 12.4, 90, (10, 10)))
                self.assertTrue(first["fix_valid"])
                self.assertFalse(last["fix_valid"])
                self.assertEqual(last["fix_timestamp"], fix_at)
                self.assertEqual(first["phase"], "rotazione")
                self.assertEqual((first["target_heading_deg"], first["target_heading_error_deg"]), (120, -30))
                self.assertNotIn("target_heading_error_deg", last)
                diagnostics = message["diagnostics"]
                self.assertEqual(diagnostics["events"][0]["target_heading_error_deg"], -30)
                self.assertEqual(diagnostics["last_rotation"]["target_heading_deg"], 120)
                self.assertEqual(diagnostics["last_rotation"]["timestamp"], samples[-2]["timestamp"])
                self.assertEqual(list(Path(path).iterdir()), [])
            finally:
                replay.stop("Fine test")
                await asyncio.wait_for(task, timeout=2)


class ContinuousReplayTest(unittest.IsolatedAsyncioTestCase):
    async def test_closed_replay_runs_past_single_run_deadline_and_obeys_stop(self):
        socket = FakeSocket()
        session = ReplaySession(socket)
        follower = FakeFollower()
        follower.repeat_loop = True
        commands = asyncio.Queue()

        def snapshot():
            now = time.time()
            return ({"rtk_status": "FIX", "last_update": now}, {"last_update": now},
                    {"connected": True, "age_seconds": 0.1}, now)

        replay = WebReplay(snapshot, lambda: (0, 0, True),
                           lambda *output: commands.put_nowait(output),
                           lambda: commands.put_nowait((0, 0)),
                           profile_path=ROOT / "profilo_guida.json",
                           fence_path=ROOT / "Geofencing" / GEOFENCE)
        replay.owner = session
        task = asyncio.create_task(replay.run(session, follower, 0.01))
        try:
            await socket.until("ready")
            pulse = await socket.until("presence")
            session.accept_hold(pulse["challenge"], time.monotonic())
            await socket.until("running")
            self.assertEqual(await asyncio.wait_for(commands.get(), 1), (10, 10))
            self.assertEqual(await asyncio.wait_for(commands.get(), 1), (10, 10))
        finally:
            replay.stop("Arresto operatore")
            await asyncio.wait_for(task, 2)
        self.assertEqual(commands.get_nowait(), (0, 0))
        self.assertIsNone(replay.owner)


class ManualReplayTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.socket = FakeSocket()
        self.session = ReplaySession(self.socket)
        self.commands = asyncio.Queue()
        self.replay = WebReplay(lambda: None, lambda: (0, 0, True), None,
                                lambda: self.commands.put_nowait((0, 0)),
                                manual_drive=lambda *command: self.commands.put_nowait(command),
                                profile_path="unused", fence_path="unused")

    async def asyncTearDown(self):
        task = self.replay.manual_task
        self.replay.stop_manual("Fine test")
        if task is not None:
            await asyncio.wait_for(task, 2)

    async def test_manual_requires_intent_and_stops_immediately_on_release(self):
        self.replay.arm_manual(self.session, "forward")
        pulse = await self.socket.until("manual_presence")
        self.assertTrue(self.commands.empty())
        self.session.accept_hold(pulse["challenge"], time.monotonic())
        self.assertEqual(await asyncio.wait_for(self.commands.get(), 1), (4, 4))
        with self.assertRaisesRegex(RouteStop, "in uso"):
            self.replay.arm_manual(ReplaySession(FakeSocket()), "reverse")
        self.replay.stop_manual("Comando manuale rilasciato")
        self.assertEqual(self.commands.get_nowait(), (0, 0))
        await self.socket.until("manual_stopped")
        self.assertFalse(self.replay.owns_motors)

    async def test_manual_watchdog_stops_without_a_new_presence_reply(self):
        self.replay.arm_manual(self.session, "forward")
        pulse = await self.socket.until("manual_presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic())
        await asyncio.wait_for(self.commands.get(), 1)
        report = await self.socket.until("manual_stopped")
        self.assertEqual(report["detail"], "Presenza manuale scaduta")
        commands = []
        while not self.commands.empty():
            commands.append(self.commands.get_nowait())
        self.assertEqual(commands[-1], (0, 0))

    async def test_manual_is_exclusive_with_automatic_drive_and_limited_during_measurement(self):
        self.replay.owner = ReplaySession(FakeSocket())
        with self.assertRaisesRegex(RouteStop, "in uso"):
            self.replay.arm_manual(self.session, "forward")
        self.replay.owner = None
        self.session.started_measurement = time.monotonic()
        with self.assertRaisesRegex(RouteStop, "solo la marcia in avanti"):
            self.replay.arm_manual(self.session, "reverse")
        self.assertTrue(self.commands.empty())


class ReplayFenceTest(unittest.TestCase):
    def test_selected_fence_can_differ_but_cannot_extend_onboard_perimeter(self):
        path = ROOT / "Geofencing" / GEOFENCE
        vertices = json.loads(path.read_text(encoding="utf-8-sig"))["geometry"]["coordinates"][0]
        west, south = (min(axis) - 0.001 for axis in zip(*vertices))
        east, north = (max(axis) + 0.001 for axis in zip(*vertices))
        other = {"type": "Polygon", "coordinates": [[
            [west, south], [east, south], [east, north], [west, north], [west, south],
        ]]}
        mission_path = ROOT / "missions" / "MappaComandoGiusta_1795443596.json"
        mission = json.loads(mission_path.read_text(encoding="utf-8-sig"))
        mission["points"] = mission["points"][:46]
        data = {"mission": mission, "geofence": other}
        profile = ROOT / "profilo_guida.json"
        follower = build_follower(data, None, profile, path)
        self.assertGreater(follower.route.length_m, 30)

        # Move the recorded segment outside the onboard fence but keep it inside the selected one.
        western_vertex = min(lon for lon, _ in vertices)
        shift = western_vertex - 0.0003 - mission["points"][0]["lon"]
        for point in mission["points"]:
            point["lon"] += shift
        with self.assertRaisesRegex(ValueError, "La traccia esce dal geofence"):
            build_follower(data, None, profile, path)
        follower = build_follower(data, None, profile, path.with_name("assente.geojson"), hub_selection=True)
        self.assertGreater(follower.route.length_m, 30)
        self.assertEqual(len(follower.route.polygons), 1)

    def test_build_uses_profile_margin_for_an_archived_forward_segment(self):
        path = ROOT / "Geofencing" / GEOFENCE
        fence = json.loads(path.read_text(encoding="utf-8-sig"))
        fence["geometry"]["coordinates"][0].reverse()
        mission_path = ROOT / "missions" / "MappaComandoGiusta_1795443596.json"
        mission = json.loads(mission_path.read_text(encoding="utf-8-sig"))
        mission["points"] = mission["points"][:46]
        follower = build_follower({"mission": mission, "entry_radius_m": 3, "geofence": fence},
                                  None, ROOT / "profilo_guida.json", path)
        self.assertEqual(follower.route.margin_m, follower.clearance)
        self.assertEqual(follower.entry_radius, 5)
        self.assertEqual(follower.route.controller.lookahead_m, 1.0)
        self.assertGreater(follower.route.length_m, 30)


class StationaryCalibrationTest(unittest.TestCase):
    def test_reference_uses_two_stopped_fixes_instead_of_last_moving_fix(self):
        tick = 0.0
        moving = {"lat": 0.0, "lon": 0.0, "imu_yaw_deg": 0.0}

        def snapshot():
            return ({"lat": 0.0, "lon": math.degrees(0.7 / EARTH_RADIUS_M),
                     "rtk_status": "FIX", "last_update": 100 + int(tick)},
                    {"last_update": 100 + tick, "yaw": 0.0},
                    {"connected": True, "age_seconds": 0.1}, 100 + tick)

        async def advance(_):
            nonlocal tick
            tick += 1

        replay = WebReplay(snapshot, lambda: (0, 0, True) if tick >= 1 else (30, 30, True),
                           None, None, profile_path="unused", fence_path="unused")
        with patch("modules.web_replay.asyncio.sleep", advance), patch(
                "modules.web_replay.time.monotonic", lambda: tick):
            with self.assertRaises(StopIteration) as done:
                replay.confirm_stopped_pose(0, moving, FakeSocket()).send(None)
        self.assertEqual(done.exception.value["fix_timestamp"], 102)
        self.assertGreater(done.exception.value["lon"], moving["lon"])


    def test_wt9011dcl_gnss_measurement_rejects_an_opposite_compass(self):
        tick = 0.0
        moving = {"lat": 0.0, "lon": 0.0}

        def snapshot():
            now = 100 + tick
            return ({"lat": 0.0, "lon": 0.0, "rtk_status": "FIX", "last_update": now},
                    {"source": "WT9011DCL", "heading_deg": 270, "last_update": now},
                    {"connected": True, "age_seconds": 0.1}, now)

        async def advance(_):
            nonlocal tick
            tick += 1

        replay = WebReplay(snapshot, lambda: (0, 0, True), None, None,
                           profile_path="unused", fence_path="unused", use_compass=True)
        with patch("modules.web_replay.asyncio.sleep", advance), patch(
                "modules.web_replay.time.monotonic", lambda: tick):
            with self.assertRaisesRegex(RouteStop, "discordano di oltre 15° durante la misura"):
                replay.confirm_stopped_pose(0, moving, FakeSocket()).send(None)
