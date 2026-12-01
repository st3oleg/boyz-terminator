"""Hardware-free checks for route validation and replay stop conditions."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules.follow_route import RoverFollower, RouteStop, supervise
from modules.pure_pursuit import EARTH_RADIUS_M
from modules.route_replay import MotorCalibration, OrderedRoute, RouteReplay, list_mission_history, load_mission


ORIGIN_LAT = 45.0
ORIGIN_LON = 12.0


def mission():
    return {"points": [
        {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "timestamp": 1},
        {"lat": ORIGIN_LAT, "lon": ORIGIN_LON + 0.00004, "rtk_status": "FIX", "timestamp": 2},
    ]}


def fence():
    return {"type": "Polygon", "coordinates": [[
        [ORIGIN_LON - 0.00005, ORIGIN_LAT - 0.00005],
        [ORIGIN_LON + 0.00010, ORIGIN_LAT - 0.00005],
        [ORIGIN_LON + 0.00010, ORIGIN_LAT + 0.00005],
        [ORIGIN_LON - 0.00005, ORIGIN_LAT + 0.00005],
        [ORIGIN_LON - 0.00005, ORIGIN_LAT - 0.00005],
    ]]}


class RouteReplayTests(unittest.TestCase):
    def setUp(self):
        self.route = RouteReplay(mission(), fence())
        self.live = dict(lat=ORIGIN_LAT, lon=ORIGIN_LON,
                         rtk_status="FIX", fix_timestamp=9.8, now=10,
                         imu_yaw_deg=0, imu_age_seconds=0.1,
                         imu_yaw_sign=1, imu_yaw_offset_deg=0,
                         rtcm_age_seconds=0.2, rtcm_connected=True)

    def test_valid_route_produces_target_but_no_motor_command(self):
        result = self.route.preview(**self.live)
        self.assertEqual(result["reason"], "Monitor ostacoli non disponibile")
        self.assertIsNotNone(result["target"])
        self.assertEqual(result["curvature_1pm"], 0.0)
        self.assertNotIn("motor_left_pct", result)

    def test_edited_waypoint_does_not_require_or_claim_a_recorded_fix(self):
        edited = mission()
        edited["points"].insert(1, {"lat": ORIGIN_LAT, "lon": ORIGIN_LON + 0.00002, "kind": "waypoint"})
        with self.assertRaisesRegex(ValueError, "non ha RTK FIX"):
            RouteReplay(edited, fence())
        edited["path_kind"] = "edited"
        self.assertEqual(len(RouteReplay(edited, fence()).path), 3)
        edited["points"][1]["rtk_status"] = "FIX"
        with self.assertRaisesRegex(ValueError, "dati di acquisizione"):
            RouteReplay(edited, fence())

    def test_adaptive_lookahead_varies_linearly_with_heading(self):
        track = OrderedRoute([(0, 0), (3, 0)])
        nominal = 2.2
        for angle, expected in [(0, 2.2), (20, 2.2), (45, 1.25), (70, 0.30)]:
            with self.subTest(angle=angle):
                _, distance, _ = track.adaptive_target((0, 0), math.radians(angle), nominal)
                self.assertAlmostEqual(distance, expected)

    def test_adaptive_lookahead_uses_forward_point_before_behind_nominal_target(self):
        track = OrderedRoute([(0, 0), (0.4, 0), (-1, 0)])
        target, distance, error = track.adaptive_target((0, 0), 0, 2.2)
        self.assertAlmostEqual(distance, 0.30)
        self.assertGreater(target[0], 0)
        self.assertLess(abs(error), 90)

    def test_web_cross_track_limit_does_not_change_default(self):
        lat = ORIGIN_LAT + math.degrees(1.2 / EARTH_RADIUS_M)
        live = {**self.live, "lat": lat}
        self.assertEqual(self.route.guidance(**live)["reason"], "Errore laterale oltre 0,8 m")
        self.assertTrue(self.route.guidance(**live, cross_limit_m=2.0)["ready"])
        live["lat"] = ORIGIN_LAT + math.degrees(2.1 / EARTH_RADIUS_M)
        self.assertEqual(self.route.guidance(**live, cross_limit_m=2.0)["reason"], "Errore laterale oltre 2 m")

    def test_calibrated_pivot_commands_opposite_directions_and_respects_ramp(self):
        curve = [[0, 0], [0.1, 30], [0.35, 50]]
        motors = MotorCalibration(track_width_m=0.68, left_curve=curve, right_curve=curve,
                                  left_reverse_curve=curve, right_reverse_curve=curve)
        self.assertEqual(motors.pivot(True, 0.2, (0, 0)), (-4, 4))
        self.assertEqual(motors.pivot(False, 0.2, (0, 0)), (4, -4))

    def test_bad_fix_and_stale_fix_block(self):
        self.assertIn("FIX", self.route.preview(**(self.live | {"rtk_status": "FLOAT"}))["reason"])
        self.assertIn("obsolete", self.route.preview(**(self.live | {"fix_timestamp": 7}))["reason"])
        self.assertIn("RTCM", self.route.preview(**(self.live | {"rtcm_connected": False}))["reason"])

    def test_heading_and_boundary_are_required(self):
        no_heading = self.live | {"imu_yaw_offset_deg": None}
        self.assertIn("Orientamento", self.route.preview(**no_heading)["reason"])
        outside = self.live | {"lon": ORIGIN_LON + 0.00020}
        self.assertIn("geofence", self.route.preview(**outside)["reason"])

    def test_fresh_course_can_supply_heading_but_stale_course_cannot(self):
        moving = self.live | {"imu_yaw_offset_deg": None, "speed_kmh": 2.0,
                              "course_over_ground_deg": 90, "course_age_seconds": 0.2}
        self.assertEqual(self.route.preview(**moving)["heading_source"], "GNSS course over ground")
        self.assertIn("Orientamento", self.route.preview(**(moving | {"course_age_seconds": 2.0}))["reason"])

    def test_goal_stops_before_motor_plan(self):
        at_goal = self.live | {"lon": ORIGIN_LON + 0.00004}
        self.assertEqual(self.route.preview(**at_goal)["reason"], "Meta raggiunta")

    def test_trace_with_nonfix_or_jump_is_rejected(self):
        bad = mission()
        bad["points"][1]["rtk_status"] = "FLOAT"
        with self.assertRaisesRegex(ValueError, "FIX"):
            RouteReplay(bad, fence())
        bad = mission()
        bad["points"][1]["lon"] += 0.001
        with self.assertRaisesRegex(ValueError, "Salto"):
            RouteReplay(bad, fence())

    def test_route_outside_geofence_is_rejected(self):
        narrow = fence()
        for coordinate in narrow["coordinates"][0]:
            if coordinate[0] > ORIGIN_LON:
                coordinate[0] = ORIGIN_LON + 0.00001
        with self.assertRaisesRegex(ValueError, "geofence"):
            RouteReplay(mission(), narrow)

    def test_measured_motor_curves_and_ramp(self):
        calibration = MotorCalibration(
            track_width_m=0.68,
            left_curve=[[0, 0], [0.5, 20], [1.0, 40]],
            right_curve=[[0, 0], [0.5, 22], [1.0, 44]],
            max_pct=40, ramp_pct_per_s=20,
        )
        self.assertEqual(calibration.commands(speed_mps=0.5, curvature_1pm=0,
                                               elapsed_s=0.5), (10, 10))
        self.assertEqual(calibration.commands(speed_mps=0.5, curvature_1pm=0,
                                               elapsed_s=0.5,
                                               previous_left_pct=10,
                                               previous_right_pct=10), (20, 20))
        with self.assertRaisesRegex(ValueError, "oltre la curva"):
            calibration.commands(speed_mps=1.2, curvature_1pm=0, elapsed_s=0.2)

    def test_mission_loader_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "valid.json").write_text('{"points": []}', encoding="utf-8")
            self.assertEqual(load_mission(directory, "valid.json"), {"points": []})
            with self.assertRaisesRegex(ValueError, "Nome file"):
                load_mission(directory, "../valid.json")

    def test_history_reads_old_and_new_recordings(self):
        with tempfile.TemporaryDirectory() as directory:
            older = mission()
            newer = mission()
            newer["points"][0]["motor_left_pct"] = 20
            Path(directory, "old.json").write_text(json.dumps(older), encoding="utf-8")
            Path(directory, "new.json").write_text(json.dumps(newer), encoding="utf-8")
            Path(directory, "bad.json").write_text("{", encoding="utf-8")
            history = {item["filename"]: item for item in list_mission_history(directory)}
            self.assertEqual(history["old.json"]["fix_count"], 2)
            self.assertEqual(history["old.json"]["motor_samples"], 0)
            self.assertEqual(history["new.json"]["motor_samples"], 1)
            self.assertIn("error", history["bad.json"])


class ActuationTests(unittest.TestCase):
    def setUp(self):
        recorded = mission()
        recorded["points"].append({"lat": ORIGIN_LAT + 0.000009,
                                   "lon": ORIGIN_LON + 0.000078,
                                   "rtk_status": "FIX", "timestamp": 3})
        self.route = RouteReplay(recorded, fence())
        self.profile = {
            "wheels_verified": True, "physical_estop_verified": True,
            "imu_yaw_sign": 1, "cruise_mps": 0.35, "max_speed_mps": 0.65,
            "clearance_m": 1.0,
            "motor_calibration": {"track_width_m": 0.65, "max_pct": 50,
                                  "left_curve": [[0, 0], [1, 50]],
                                  "right_curve": [[0, 0], [1, 50]]},
        }

    def drive(self, expected_stop, *, fault=None):
        tick = start = 10.0
        x = y = yaw = 0.0
        commands = []
        output = (0, 0)
        events = []

        def set_motors(left, right):
            nonlocal output
            output = (left, right)
            commands.append(output)

        def pose():
            lat = ORIGIN_LAT + math.degrees(y / EARTH_RADIUS_M)
            mean_lat = (lat + ORIGIN_LAT) / 2
            lon = ORIGIN_LON + math.degrees(x / (EARTH_RADIUS_M * math.cos(math.radians(mean_lat))))
            gps = {"lat": lat, "lon": lon, "last_update": tick,
                   "rtk_status": "FLOAT" if fault == "fix" and tick > start + 1 else "FIX"}
            imu = {"yaw": math.degrees(yaw), "last_update": tick}
            return gps, imu, {"connected": True, "age_seconds": 0.1}, tick

        def keys():
            return b"" if fault == "presence" and tick > start + 1 else b" "

        async def advance(dt):
            nonlocal tick, x, y, yaw
            left, right = (pct / 50 for pct in output)
            distance = (left + right) * dt / 2
            turn = (right - left) * dt / 0.65
            x += distance * math.cos(yaw + turn / 2)
            y += distance * math.sin(yaw + turn / 2)
            yaw += turn
            tick += dt

        driver = SimpleNamespace(set_motors=set_motors, stop=lambda: set_motors(0, 0))
        with patch("modules.follow_route.asyncio", SimpleNamespace(sleep=advance)):
            with self.assertRaisesRegex(RouteStop, expected_stop):
                run = supervise(RoverFollower(self.route, self.profile), driver, pose, keys,
                                log=events.append, clock=lambda: tick)
                run.send(None)
        self.assertEqual(output, (0, 0))
        self.assertTrue(any(l > 0 and r > 0 for l, r in commands))
        self.assertTrue(all(0 <= l <= 50 and 0 <= r <= 50 for l, r in commands))
        self.assertEqual(len(commands), len(events) + 1)
        return commands

    def test_low_pwm_recovery_uses_the_ramp_and_stops_if_still_stuck(self):
        points = mission()
        curve = [[0, 0], [0.0835, 30], [0.339, 50]]
        profile = {**self.profile, "cruise_mps": 0.1, "max_speed_mps": 0.5,
                   "motor_calibration": {**self.profile["motor_calibration"],
                                         "left_curve": curve, "right_curve": curve}}
        follower = RoverFollower(RouteReplay(points, fence()), profile, adaptive=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX"}
        rtcm = {"connected": True, "age_seconds": 0.1}
        def snapshot(tick):
            now = 100 + tick
            return {**gps, "last_update": now}, {"yaw": 0, "last_update": now}, rtcm, now

        follower.align(*snapshot(0))
        commands = []
        for i in range(31):
            tick = i / 5
            command, _ = follower.step(*snapshot(tick), tick, 0.2)
            commands.append(command)
        self.assertLess(commands[7][0], 40)
        self.assertIn((40, 40), commands)
        self.assertEqual(commands[-1], (50, 50))
        self.assertTrue(all(abs(a[0] - b[0]) <= 4 for a, b in zip(commands, commands[1:])))
        with self.assertRaisesRegex(RouteStop, "SX 50%, DX 50%"):
            follower.step(*snapshot(6.2), 6.2, 0.2)

    def test_replay_uses_recorded_pwm_as_a_bounded_straight_line_reference(self):
        points = mission()
        points["points"][0].update(motor_left_output_pct=80, motor_right_output_pct=60)
        curve = [[0, 0], [0.0835, 30], [0.339, 50]]
        profile = {**self.profile, "cruise_mps": 0.1, "max_speed_mps": 0.5,
                   "motor_calibration": {**self.profile["motor_calibration"],
                                         "left_curve": curve, "right_curve": curve}}
        route = RouteReplay(points, fence())
        follower = RoverFollower(route, profile, adaptive=True)
        self.assertEqual(route.recorded_pwm_near(OrderedRoute(route.path)), 80)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(gps, imu, rtcm, 100)
        follower.previous = (48, 48)
        command, _ = follower.step(gps, imu, rtcm, 100, 0, 0.2)
        self.assertEqual(command, (50, 50))

    def test_route_steers_and_stops_at_goal(self):
        commands = self.drive("Meta raggiunta")
        self.assertTrue(any(l != r for l, r in commands))

    def test_loop_progress_keeps_the_finish_inactive_until_return(self):
        radius = 3
        samples = 480

        def point(index):
            angle = 2 * math.pi * index / samples
            x, y = radius * math.sin(angle), radius * (1 - math.cos(angle))
            lat = ORIGIN_LAT + math.degrees(y / EARTH_RADIUS_M)
            lon = ORIGIN_LON + math.degrees(x / (EARTH_RADIUS_M * math.cos(math.radians(lat))))
            return lat, lon, math.degrees(angle)

        points = []
        for index in range(0, samples + 1, 8):
            lat, lon, _ = point(index)
            points.append({"lat": lat, "lon": lon, "rtk_status": "FIX", "timestamp": index})
        loop_fence = fence()
        for coordinate in loop_fence["coordinates"][0]:
            if coordinate[1] > ORIGIN_LAT:
                coordinate[1] += 0.00005
            if coordinate[0] < ORIGIN_LON:
                coordinate[0] -= 0.00005
        route = RouteReplay({"points": points}, loop_fence)
        anchor = {**points[0], "imu_yaw_deg": 0}
        follower = RoverFollower(route, self.profile, approach_reference=([(0, 0)], anchor),
                                 straight=True, entry_radius=5, allow_loop=True)

        def snapshot(index):
            lat, lon, yaw = point(index)
            now = 100 + index * 0.2
            return ({"lat": lat, "lon": lon, "rtk_status": "FIX", "last_update": now},
                    {"last_update": now, "yaw": yaw},
                    {"connected": True, "age_seconds": 0.1}, now)

        gps, imu, rtcm, now = snapshot(0)
        gps["lon"] -= math.degrees(4.0 / (EARTH_RADIUS_M * math.cos(math.radians(gps["lat"]))))
        follower.approach_reference = ([(0, 0)], {**gps, "imu_yaw_deg": 0})
        self.assertTrue(follower.align(gps, imu, rtcm, now)["ready"])
        self.assertFalse(follower.approaching)

        follower.approach_reference = ([(0, 0)], anchor)
        initial = follower.align(*snapshot(0))
        self.assertEqual(follower.entry_radius, 5)
        self.assertGreater(initial["remaining_route_m"], 18)
        self.assertEqual(initial["goal_distance_m"], 0)
        for index in range(samples + 1):
            try:
                command, _ = follower.step(*snapshot(index), index * 0.2, 0.2)
            except RouteStop as exc:
                self.assertEqual(str(exc), "Meta raggiunta")
                self.assertGreater(index, samples * 0.95)
                break
            self.assertTrue(all(value >= 0 for value in command))
        else:
            self.fail("Il giro deve terminare al ritorno verso la meta")

    def test_loss_of_fix_or_operator_hold_stops_motion(self):
        self.drive("RTK FIX assente", fault="fix")
        self.drive("Comando di presenza operatore scaduto", fault="presence")

    def test_broken_wheels_cannot_arm(self):
        with self.assertRaisesRegex(ValueError, "ruote"):
            RoverFollower(self.route, self.profile | {"wheels_verified": False})


if __name__ == "__main__":
    unittest.main()
