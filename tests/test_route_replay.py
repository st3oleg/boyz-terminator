"""Hardware-free checks for route validation and replay stop conditions."""

import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules.follow_route import RoverFollower, RouteStop, can_follow_after_join, nearby_entry, resume_entry, supervise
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

    def test_selected_geofence_constrains_pose_and_route(self):
        selected = fence()
        for point in selected["coordinates"][0]:
            point[1] += 0.00003
        route = RouteReplay(mission(), fence(), selected_geofence=selected)
        self.assertIn("fuori geofence", route.guidance(**{**self.live, "lat": ORIGIN_LAT - 0.00003})["reason"])
        for point in selected["coordinates"][0]:
            point[1] += 0.00003
        with self.assertRaisesRegex(ValueError, "La traccia esce dal geofence"):
            RouteReplay(mission(), fence(), selected_geofence=selected)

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
        nominal = 3.0
        for angle, expected in [(0, 3.0), (20, 3.0), (30, 2.4), (45, 1.5), (55, 1.1), (70, 0.5)]:
            with self.subTest(angle=angle):
                _, distance, _ = track.adaptive_target((0, 0), math.radians(angle), nominal)
                self.assertAlmostEqual(distance, expected)

    def test_weighted_lookahead_follows_the_configured_center(self):
        track = OrderedRoute([(0, 0), (1, 0), (1, 3)], curve_lookahead=(1.15, 1.15),
                             accept_averaged_target=lambda _: True)
        for center, expected in ((1.0, (0.933333333, 0.066666667)), (1.15, (0.983333333, 0.166666667))):
            with self.subTest(center=center):
                target, distance, _ = track.adaptive_target((0, 0), 0, center)
                self.assertEqual(distance, center)
                for actual, wanted in zip(target, expected):
                    self.assertAlmostEqual(actual, wanted)

    def test_weighted_lookahead_wraps_across_the_seam(self):
        track = OrderedRoute([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)], cyclic=True,
                             curve_lookahead=(1, 1), accept_averaged_target=lambda _: True)
        track.progress = track.length - 1
        target, _, _ = track.adaptive_target((0, 1), -math.pi / 2, 1)
        self.assertAlmostEqual(target[0], 0.6 / 9)
        self.assertAlmostEqual(target[1], 0.6 / 9)

    def test_weighted_lookahead_reaches_an_open_endpoint(self):
        track = OrderedRoute([(0, 0), (1, 0), (1, 0.2)], curve_lookahead=(1, 1),
                             accept_averaged_target=lambda _: True)
        track.progress = 0.2
        target, _, _ = track.adaptive_target((0.2, 0), 0, 1)
        self.assertEqual(target, (1, 0.2))

    def test_weighted_lookahead_falls_back_when_average_is_outside_margin(self):
        track = OrderedRoute([(0, 0), (1, 0), (1, 3)], curve_lookahead=(1, 1),
                             accept_averaged_target=lambda point: point[0] >= 0.95)
        target, _, _ = track.adaptive_target((0, 0), 0, 1)
        self.assertEqual(target, (1, 0))

    def test_adaptive_lookahead_uses_forward_point_before_behind_nominal_target(self):
        track = OrderedRoute([(0, 0), (0.6, 0), (-1, 0)])
        target, distance, error = track.adaptive_target((0, 0), 0, 3.0)
        self.assertAlmostEqual(distance, 0.5)
        self.assertGreater(target[0], 0)
        self.assertLess(abs(error), 90)

    def test_recovery_keeps_inner_wheel_moving_within_calibrated_limits(self):
        curve = [[0, 0], [0.0835, 30], [0.339, 50]]
        motors = MotorCalibration(track_width_m=0.68, left_curve=curve, right_curve=curve,
                                  max_pct=50, ramp_pct_per_s=20)
        for direction in (1, -1):
            curvature = motors.recovery_curvature(direction * 2.9, 20, 0.5)
            self.assertLess(abs(curvature), 2.9)
            outputs = motors.commands(speed_mps=0.27, curvature_1pm=curvature, elapsed_s=0.2,
                                      previous_left_pct=20 if direction > 0 else 50,
                                      previous_right_pct=50 if direction > 0 else 20,
                                      fit_curve=True, traction_pct=50, max_center_mps=0.5)
            self.assertEqual(outputs, (20, 50) if direction > 0 else (50, 20))

    def test_adaptive_lookahead_keeps_the_approaching_turn_in_the_target(self):
        track = OrderedRoute([(0, 0), (1, 0), (1, 3)])
        target, distance, error = track.adaptive_target((0, 0), 0, 2.2)
        self.assertGreater(distance, 1)
        self.assertGreater(target[1], 0.2)
        self.assertGreaterEqual(error, 12)

    def test_behind_target_explains_why_pivot_requires_reverse_calibration(self):
        live = {**self.live, "imu_yaw_deg": 180, "adaptive": True}
        self.assertIn("retromarcia", self.route.guidance(**live, ordered=OrderedRoute(self.route.path))["reason"])
        self.assertTrue(self.route.guidance(
            **live, ordered=OrderedRoute(self.route.path), allow_pivot=True,
        )["pivot_required"])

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

    def test_replay_profile_keeps_active_wheels_at_or_above_traction_threshold(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        motors = MotorCalibration(**json.loads(profile_path.read_text(encoding="utf-8"))["motor_calibration"])
        commands = dict(speed_mps=0.05, elapsed_s=0.2, max_center_mps=0.5)
        edge = math.nextafter(2.0 / motors.track_width_m, 0.0)
        self.assertEqual(motors.commands(curvature_1pm=0, **commands), (40, 40))
        self.assertEqual(motors.commands(curvature_1pm=edge, **commands), (0, 40))
        self.assertEqual(motors.commands(curvature_1pm=-edge, **commands), (40, 0))
        self.assertEqual(motors.pivot(True, 0.2, (0, 0), max_center_mps=0.5), (-40, 40))
        self.assertEqual(motors.pivot(False, 0.2, (-40, 40), max_center_mps=0.5), (0, 0))
        self.assertEqual(motors.pivot(False, 0.2, (0, 0), max_center_mps=0.5), (40, -40))
        self.assertEqual(motors.pivot(False, 0.2, (0, 0), max_center_mps=0), (0, 0))
        self.assertEqual(motors.commands(curvature_1pm=0, **{**commands, "max_center_mps": 0.1}), (0, 0))
        self.assertEqual(motors.commands(curvature_1pm=0, **{**commands, "speed_mps": 0},
                                        previous_left_pct=40, previous_right_pct=40), (0, 0))
        stronger = {**commands, "speed_mps": 0.5}
        self.assertEqual(motors.commands(curvature_1pm=0, **stronger,
                                        previous_left_pct=40, previous_right_pct=40), (44, 44))

    def test_bad_fix_and_stale_fix_block(self):
        self.assertIn("FIX", self.route.preview(**(self.live | {"rtk_status": "FLOAT"}))["reason"])
        self.assertIn("RTK FIX: 3.00 s (limite 1.5 s)", self.route.preview(**(self.live | {"fix_timestamp": 7}))["reason"])

    def test_motion_checks_report_the_specific_stale_sensor_and_its_age(self):
        for field, value, key, reason in [
            ("fix_timestamp", 8.4, "rtk", "RTK FIX: 1.60 s (limite 1.5 s)"),
            ("rtcm_age_seconds", 4.1, "rtcm", "Correzioni RTCM: 4.10 s (limite 4 s)"),
            ("imu_age_seconds", 0.6, "imu", "IMU: 0.60 s (limite 0.5 s)"),
        ]:
            with self.subTest(sensor=key):
                result = self.route.guidance(**(self.live | {field: value}))
                self.assertFalse(result["ready"])
                self.assertIn(reason, result["reason"])
                self.assertFalse(result["sensor_checks"][key]["ok"])
                self.assertTrue(all(check["ok"] for name, check in result["sensor_checks"].items() if name != key))

    def test_rtcm_age_limit_still_requires_a_live_connection(self):
        self.assertTrue(self.route.guidance(**(self.live | {"rtcm_age_seconds": 4.0}))["ready"])
        disconnected = self.route.guidance(**(self.live | {"rtcm_age_seconds": 0.1, "rtcm_connected": False}))
        self.assertFalse(disconnected["ready"])
        self.assertIn("non connesse", disconnected["reason"])

    def test_motion_checks_distinguish_missing_and_future_timestamps(self):
        missing = self.route.guidance(**(self.live | {"rtcm_age_seconds": None}))
        self.assertIn("età del dato indisponibile", missing["reason"])
        future = self.route.guidance(**(self.live | {"fix_timestamp": 11}))
        self.assertIn("orario futuro", future["reason"])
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

    def test_wt9011dcl_preview_uses_fresh_heading_and_blocks_gnss_fallback(self):
        pose = self.live | {"require_compass": True, "measured_heading_deg": 90}
        self.assertEqual(self.route.preview(**pose)["heading_source"], "Bussola WT9011DCL")
        stale = pose | {"imu_age_seconds": 0.6, "speed_kmh": 3,
                        "course_over_ground_deg": 90, "course_age_seconds": 0.1}
        preview = self.route.preview(**stale)
        self.assertIsNone(preview["heading_source"])
        self.assertIn("Bussola WT9011DCL", preview["reason"])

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


    def test_nearby_entry_selects_a_forward_connector_and_preserves_a_confirmed_target(self):
        ordered = OrderedRoute([(0, 0), (12, 0), (24, 0)])
        progress, connector = nearby_entry(ordered, (12, 1), 0, lambda _: 10, 2, 5)
        self.assertGreater(progress, 12)
        self.assertLessEqual(progress, 20)
        self.assertEqual(connector[1][-1], (progress, 0))
        same, _ = nearby_entry(ordered, (11.8, 0.9), 0, lambda _: 10, 2, 5, fixed_progress=progress)
        self.assertEqual(same, progress)
        with self.assertRaisesRegex(RouteStop, "geofence"):
            nearby_entry(ordered, (12, 1), 0, lambda p: 1 if 0.4 < p[1] < 0.6 else 10, 2, 5)

    def test_nearby_entry_reports_distance_separately_and_checks_the_full_connector(self):
        ordered = OrderedRoute([(0, 0), (12, 0), (24, 0)])
        with self.assertRaisesRegex(RouteStop, "entro 20 m"):
            nearby_entry(ordered, (0, 21), -45, lambda _: 10, 2, 20)
        with self.assertRaisesRegex(RouteStop, "geofence"):
            nearby_entry(ordered, (0, 12), -45, lambda p: 1 if 5 < p[1] < 7 else 10, 2, 20)


    def test_perpendicular_projection_finds_a_forward_connector_in_both_directions(self):
        for points, direction in (([(0, 0), (20, 0)], 1), ([(20, 0), (0, 0)], -1)):
            ordered = OrderedRoute(points)
            progress, (length, connector) = nearby_entry(ordered, (10, 4), -90, lambda _: 10, 2, 20)
            self.assertGreater(progress, 10)
            self.assertGreater(direction * (connector[-1][0] - 10), 0)
            self.assertGreater(length, math.dist((10, 4), connector[-1]))
            before, end = connector[-2:]
            heading = math.atan2(end[1] - before[1], end[0] - before[0])
            self.assertTrue(can_follow_after_join(ordered, progress, end, heading, 3))

    def test_parallel_pose_can_continue_without_a_fixed_arrival_angle(self):
        ordered = OrderedRoute([(0, 0), (20, 0)])
        for side in (-1, 1):
            with self.subTest(side=side):
                pose = (10, side * 1.3)
                progress, (_, path) = nearby_entry(ordered, pose, 0, lambda _: 10, 2, 20)
                a, b = path[-2:]
                self.assertEqual(b, (progress, 0))
                heading = math.atan2(b[1] - a[1], b[0] - a[0])
                self.assertGreater(-side * math.degrees(heading), 20)
                self.assertTrue(can_follow_after_join(ordered, progress, b, heading, 3))
                with self.assertRaisesRegex(RouteStop, "geofence"):
                    nearby_entry(ordered, pose, 0, lambda p: 1 if 0.3 < abs(p[1]) < 0.8 else 10, 2, 20)

    def test_short_join_tries_a_later_entry_and_limits_actual_connector_length(self):
        ordered = OrderedRoute([(0, 0), (20, 0)])
        with self.assertRaisesRegex(RouteStop, "geofence"):
            nearby_entry(ordered, (10, 2.4), 0, lambda _: 10, 1, 20, fixed_progress=12)
        progress, (length, _) = nearby_entry(ordered, (10, 2.4), 0, lambda _: 10, 1, 20)
        self.assertGreater(progress, 12)
        self.assertLess(length, 4)
        with self.assertRaisesRegex(RouteStop, "entro 10 m"):
            nearby_entry(ordered, (10, 11), -90, lambda _: 20, 1, 20)

    def test_closed_route_wraps_join_and_resume_across_the_seam(self):
        points = [(0, 0), (6, 0), (6, 6), (-6, 6), (-6, 0), (0, 0)]
        ordered = OrderedRoute(points, cyclic=True)
        progress, (_, connector) = nearby_entry(ordered, (-0.8, 0.6), 0, lambda _: 10, 1, 5)
        self.assertLess(progress, 2)
        self.assertGreater(progress, 0)
        self.assertAlmostEqual(connector[-1][0], progress)
        self.assertEqual(connector[-1][1], 0)

        checkpoint = 2 * ordered.length - 0.8
        progress, _, connector = resume_entry(ordered, checkpoint, (-0.8, 0), 0, lambda _: 10, 1)
        self.assertGreater(progress, 2 * ordered.length)
        self.assertGreater(connector[-1][0], 0)
        with self.assertRaisesRegex(RouteStop, "fine della traccia"):
            nearby_entry(OrderedRoute(points), (-0.3, 0.6), 0, lambda _: 10, 1, 5)

    def test_connector_can_start_after_a_pivot_when_the_forward_branch_is_behind(self):
        ordered = OrderedRoute([(0, 0), (5, 0), (10, 0)])
        pose = (0, 1)
        options = {"after_progress": 1.5, "lookahead": 1.0, "allow_entry_pivot": True}
        with self.assertRaisesRegex(RouteStop, "Nessun raccordo"):
            nearby_entry(ordered, pose, 180, lambda _: 10, 1, 10, **options)
        progress, (_, connector) = nearby_entry(ordered, pose, 180, lambda _: 10, 1, 10,
                                                pivot_before_connector=True, **options)
        self.assertAlmostEqual(progress, 2.0)
        self.assertEqual(connector[0], pose)
        self.assertEqual(connector[-1], ordered.point_at(progress))
        with self.assertRaisesRegex(RouteStop, "Nessun raccordo"):
            nearby_entry(ordered, pose, 180, lambda _: 0.9, 1, 10, pivot_before_connector=True, **options)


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

    def test_trial_pwm_floor_and_acceleration_keep_the_calibrated_start_and_braking(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        follower = RoverFollower(self.route, profile, adaptive=True, parameters={
            "pwm_min_pct": 45, "pwm_max_pct": 52, "accel_pct_per_s": 5,
        })
        motors = follower.motors
        self.assertEqual(motors.pivot(True, 0.2, (0, 0), traction_pct=50), (-40, 40))
        self.assertEqual(motors.pivot(True, 0.2, (-40, 40), traction_pct=50), (-41, 41))
        self.assertEqual(motors.pivot(True, 0.5, (-51, 51), traction_pct=70), (-52, 52))
        self.assertEqual(motors.pivot(True, 0.2, (-52, 52), traction_pct=0), (-48, 48))

    def test_pivot_tries_all_profile_pwm_steps_before_stopping(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        follower = RoverFollower(self.route, profile, adaptive=True)
        pose = (0, 0)
        target = {"target": {"x_east_m": 0, "y_north_m": 1}}
        follower._pivot_step(target, 90, pose, 0, 0, 0.2, 0.5)
        self.assertEqual(follower._pivot_step({}, 90, pose, 0, 0.2, 0.2, 0.5)[0], (-40, 40))
        for at, level in ((3.1, 50), (6.2, 60), (9.3, 70)):
            _, report = follower._pivot_step({}, 90, pose, 0, at, 0.5, 0.5)
            self.assertEqual(report["attempted_pwm"], level)
            self.assertEqual(follower.previous, (-level, level))
        self.assertEqual(follower._pivot_step({}, 90, pose, 0, 14.9, 0.2, 0.5)[0], (-70, 70))
        with self.assertRaisesRegex(RouteStop, "Rotazione senza progresso") as stopped:
            follower._pivot_step({}, 90, pose, 0, 15, 0.2, 0.5)
        self.assertEqual(stopped.exception.checks["pivot_seconds"]["actual"], 15)

    def pivot_follower(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        return RoverFollower(self.route, json.loads(profile_path.read_text(encoding="utf-8")), adaptive=True)

    def test_slow_pivot_can_continue_past_fifteen_seconds_with_progress(self):
        follower = self.pivot_follower()
        pose = (0, 0)
        follower._pivot_step({"target": {"x_east_m": 0, "y_north_m": 1}}, 90, pose, 0, 0, 0.2)
        for at, yaw in ((0.2, 0), (10, 5), (20, 10), (30, 15)):
            command, _ = follower._pivot_step({}, 90 - yaw, pose, yaw, at, 0.2)
            self.assertLess(command[0], 0)
            self.assertGreater(command[1], 0)
        with self.assertRaisesRegex(RouteStop, "Rotazione senza progresso"):
            follower._pivot_step({}, 75, pose, 15, 45, 0.2)

    def test_pivot_detects_rollback_from_peak_across_the_angle_wrap(self):
        follower = self.pivot_follower()
        pose = (0, 0)
        follower._pivot_step({"target": {"x_east_m": 0, "y_north_m": 1}}, 90, pose, 178, 0, 0.2)
        for at, yaw in ((0.2, -178), (0.4, -179), (0.6, 179)):
            self.assertLess(follower._pivot_step({}, 90, pose, yaw, at, 0.2)[0][0], 0)
        with self.assertRaisesRegex(RouteStop, "Rotazione IMU opposta"):
            follower._pivot_step({}, 90, pose, 177, 0.8, 0.2)

    def test_pivot_overshoot_outside_tolerance_never_reverses(self):
        follower = self.pivot_follower()
        pose = (0, 0)
        follower._pivot_step({"target": {"x_east_m": 0, "y_north_m": 1}}, 30, pose, 0, 0, 0.2)
        command, _ = follower._pivot_step({}, 25, pose, 5, 0.2, 0.2)
        self.assertLess(command[0], 0)
        with self.assertRaisesRegex(RouteStop, "inversione non consentita"):
            follower._pivot_step({}, -21, pose, 51, 0.4, 0.2)

    def test_opposite_rotation_still_stops_without_increasing_pwm(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        follower = RoverFollower(self.route, json.loads(profile_path.read_text(encoding="utf-8")), adaptive=True)
        follower._pivot_step({"target": {"x_east_m": 0, "y_north_m": 1}}, 90, (0, 0), 0, 0, 0.2)
        for pose in ((0, 0), (0.4, 0)):
            with self.assertRaisesRegex(RouteStop, "Rotazione IMU opposta"):
                follower._pivot_step({}, 95, pose, -5, 0.2, 0.2)
        self.assertEqual(follower.pivot_pwm, 40)

    def test_pivot_stop_reports_only_the_exceeded_limit(self):
        follower = RoverFollower(self.route, self.profile, adaptive=True)
        exceeded_drift = follower.parameters["pivot_drift_m"] + 0.18
        follower._pivot_step({"target": {"x_east_m": 0, "y_north_m": 1}}, 90, (0, 0), 0, 0, 0.2)
        with self.assertRaisesRegex(RouteStop, "Rotazione oltre il limite di spostamento") as stopped:
            follower._pivot_step({}, 90, (exceeded_drift, 0), 0, 3, 0.2)
        self.assertEqual(set(stopped.exception.checks), {"pivot_drift_m"})
        drift = stopped.exception.checks["pivot_drift_m"]
        self.assertEqual(drift["actual"], exceeded_drift)
        self.assertEqual(drift["max"], follower.parameters["pivot_drift_m"])

    def test_failed_rotation_rejoins_forward_after_two_seconds_with_fresh_fix(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        east_scale = EARTH_RADIUS_M * math.pi / 180 * math.cos(math.radians(ORIGIN_LAT))

        def snapshot(tick, quality="FIX"):
            now = 100 + tick
            return ({"lat": ORIGIN_LAT, "lon": ORIGIN_LON + 0.6 / east_scale,
                     "rtk_status": quality, "last_update": now},
                    {"source": "WT9011DCL", "heading_deg": 90, "last_update": now},
                    {"connected": True, "age_seconds": 0.1}, now)

        gps, *_ = snapshot(0)
        reference = (0, {**gps, "fix_timestamp": gps["last_update"]})
        for lose_fix in (False, True):
            with self.subTest(lose_fix=lose_fix):
                follower = RoverFollower(self.route, profile, approach_reference=reference, adaptive=True,
                                          use_compass=True, confirm_faults=True, entry_radius=1.0)
                follower.align(*snapshot(0))
                follower.ordered.progress = 0.6
                pose = follower._position(gps)
                drift_limit = follower.parameters["pivot_drift_m"]
                exceeded_drift = drift_limit + 0.05
                target = {"target": {"x_east_m": pose[0], "y_north_m": pose[1] + 1}}
                follower._pivot_step(target, 90, (pose[0], pose[1] - exceeded_drift), 0, -1, 0.2)
                follower.previous = (-40, 40)
                command, plan = follower.step(*snapshot(0), 0, 0.2)
                self.assertEqual(command, (0, 0))
                self.assertEqual(plan["recovery"], "forward_rejoin_wait")
                self.assertIn(f"{exceeded_drift:.2f}/{drift_limit:.2f} m", plan["alert"])
                command, plan = follower.step(*snapshot(1.8), 1.8, 0.2)
                self.assertEqual(command, (0, 0))
                self.assertEqual(plan["recovery"], "forward_rejoin_wait")
                if lose_fix:
                    self.assertEqual(follower.step(*snapshot(2, "FLOAT"), 2, 0.2)[0], (0, 0))
                    self.assertEqual(follower.step(*snapshot(3.2, "FLOAT"), 3.2, 0.2)[0], (0, 0))
                    with self.assertRaisesRegex(RouteStop, "RTK FIX assente.*60 s"):
                        follower.step(*snapshot(62, "FLOAT"), 62, 0.2)
                else:
                    command, plan = follower.step(*snapshot(2), 2, 0.2)
                    self.assertEqual(command, (0, 0))
                    self.assertEqual(plan["recovery"], "forward_rejoin")
                    self.assertGreater(follower.ordered.progress, 0.6)
                    self.assertIsNone(follower.pivot_start)
                    command, _ = follower.step(*snapshot(2.2), 2.2, 0.2)
                    self.assertTrue(all(pct >= 40 for pct in command))

    def test_rotation_overshoot_rejoins_forward_only_after_confirming_stationary_fix(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        east_scale = EARTH_RADIUS_M * math.pi / 180 * math.cos(math.radians(ORIGIN_LAT))

        def snapshot(tick, *, quality="FIX", heading=330):
            now = 100 + tick
            return ({"lat": ORIGIN_LAT, "lon": ORIGIN_LON + 0.6 / east_scale,
                     "rtk_status": quality, "last_update": now},
                    {"source": "WT9011DCL", "heading_deg": heading, "last_update": now},
                    {"connected": True, "age_seconds": 0.1}, now)

        gps, *_ = snapshot(0)
        reference = (0, {**gps, "fix_timestamp": gps["last_update"]})
        for lose_fix in (False, True):
            with self.subTest(lose_fix=lose_fix):
                follower = RoverFollower(self.route, profile, approach_reference=reference, adaptive=True,
                                          use_compass=True, confirm_faults=True, entry_radius=1.0)
                follower.align(*snapshot(0, heading=90))
                follower.ordered.progress = 0.6
                pose = follower._position(gps)
                target = {"target": {"x_east_m": pose[0], "y_north_m": pose[1] + 1}}
                _, plan = follower._pivot_step(target, 90, pose, 0, -0.2, 0.2)
                self.assertEqual((plan["target_heading_deg"], plan["target_heading_error_deg"]), (0, 90))
                follower.previous = (-40, 40)

                command, plan = follower.step(*snapshot(0), 0, 0.2)
                self.assertEqual(command, (0, 0))
                check = plan["checks"]["rotation_overshoot"]
                self.assertEqual((check["target_heading_deg"], check["target_heading_error_deg"]), (0, -30))
                self.assertIsNone(follower.pending_rejoin)
                command, plan = follower.step(*snapshot(1.2), 1.2, 0.2)
                self.assertEqual((command, plan["recovery"]), ((0, 0), "forward_rejoin_wait"))
                self.assertIsNone(follower.pivot_start)

                if lose_fix:
                    self.assertEqual(follower.step(*snapshot(3.2, quality="FLOAT"), 3.2, 0.2)[0], (0, 0))
                    with self.assertRaisesRegex(RouteStop, "posa ferma non confermata"):
                        follower.step(*snapshot(6.21, quality="FLOAT"), 6.21, 0.2)
                else:
                    follower.step(*snapshot(2.0, heading=90), 2.0, 0.2)
                    command, plan = follower.step(*snapshot(3.21, heading=90), 3.21, 0.2)
                    self.assertEqual((command, plan["recovery"]), ((0, 0), "forward_rejoin"))
                    self.assertGreater(follower.ordered.progress, 0.6)
                    command, _ = follower.step(*snapshot(3.4, heading=90), 3.4, 0.2)
                    self.assertTrue(all(pct > 0 for pct in command))

    def test_cross_track_recovery_requires_forward_and_geofence_safe_connector(self):
        ordered = OrderedRoute([(0, 0), (10, 0)])
        progress, length, path = resume_entry(ordered, 1, (1, 1.1), 0, lambda point: 10, 1, recovery=True)
        self.assertGreater(progress, 1)
        self.assertLess(length, 3.2)
        self.assertEqual(path[-1], ordered.point_at(progress))
        with self.assertRaisesRegex(RouteStop, "Nessun raccordo"):
            resume_entry(ordered, 1, (1, 1.1), 0,
                         lambda point: 0 if 0.2 < point[1] < 0.9 else 10, 1, recovery=True)

    def test_compass_comparison_uses_a_sufficient_fix_baseline(self):
        follower = RoverFollower(self.route, self.profile, adaptive=True, use_compass=True)
        follower.gnss_heading_deg = 0.0
        scale = EARTH_RADIUS_M * math.pi / 180 * math.cos(math.radians(ORIGIN_LAT))

        def fix(east, stamp):
            return {"lat": ORIGIN_LAT, "lon": ORIGIN_LON + east / scale,
                    "rtk_status": "FIX", "last_update": stamp}

        follower.heading_fix = fix(0, 10)
        follower.update_gnss_heading(fix(-0.15, 11), 11)
        self.assertIsNone(follower.fix_direction)
        follower.update_gnss_heading(fix(0.35, 12), 12)
        self.assertEqual(follower.fix_direction, (0.0, 12))
        with self.assertRaisesRegex(RouteStop, "GNSS opposto alla prua"):
            follower.update_gnss_heading(fix(0, 13), 13)

    def test_long_route_and_approach_can_be_validated_without_fixed_duration_caps(self):
        scale = EARTH_RADIUS_M * math.pi / 180 * math.cos(math.radians(ORIGIN_LAT))
        route = RouteReplay({"points": [
            {"lat": ORIGIN_LAT, "lon": ORIGIN_LON + east / scale, "rtk_status": "FIX"}
            for east in range(0, 81, 4)
        ]}, {"type": "Polygon", "coordinates": [[
            [ORIGIN_LON + east / scale, ORIGIN_LAT + north / scale]
            for east, north in [(-50, -10), (100, -10), (100, 10), (-50, 10), (-50, -10)]
        ]]})
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON - 30 / scale, "last_update": 100, "rtk_status": "FIX"}
        follower = RoverFollower(route, self.profile, gnss_heading_only=True, straight=True,
                                 approach_reference=(0, gps))
        self.assertGreater(follower.run_seconds, 240)
        follower.align(gps, {}, {"connected": True, "age_seconds": 0.1}, 100)
        self.assertTrue(follower.approaching)
        self.assertGreater(follower.run_seconds, 360)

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

    def test_stationary_web_recovery_can_reach_profile_max_with_valid_feedback_and_room(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        rtcm = {"connected": True, "age_seconds": 0.1}

        def snapshot(tick, *, rmc=True, speed=0):
            now = 100 + tick
            gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": now}
            if rmc:
                gps.update(speed_update=now, speed_kmh=speed * 3.6)
            imu = {"source": "WT9011DCL", "heading_deg": 90, "last_update": now}
            return gps, imu, rtcm, now

        start, *_ = snapshot(0)
        reference = (0, {**start, "fix_timestamp": start["last_update"]})
        for rmc, clearance in ((True, 4), (False, 4), (True, 2.9)):
            with self.subTest(rmc=rmc, clearance=clearance):
                route = RouteReplay(mission(), fence())
                follower = RoverFollower(route, profile, approach_reference=reference, adaptive=True,
                                          use_compass=True, confirm_faults=True)
                with patch.object(route, "boundary_clearance", return_value=clearance):
                    follower.align(*snapshot(0, rmc=rmc))
                    can_boost = rmc and clearance >= 4
                    stages = []
                    previous = (40, 40)
                    for i in range(60 if can_boost else 26):
                        tick = i / 5
                        command, plan = follower.step(*snapshot(tick, rmc=rmc), tick, 0.2)
                        if plan.get("recovery") == "traction_boost":
                            attempted_pwm = plan["attempted_pwm"]
                            if not stages or stages[-1] != attempted_pwm:
                                stages.append(attempted_pwm)
                            self.assertLessEqual(max(command), attempted_pwm)
                            self.assertTrue(all(b - a <= 4 for a, b in zip(previous, command)))
                        previous = command
                    if can_boost:
                        self.assertEqual(stages, [50, 60, 70])
                        self.assertEqual(max(command), 70)
                        self.assertEqual(plan["recovery"], "traction_boost")
                        with self.assertRaisesRegex(RouteStop, "Rover fermo"):
                            follower.step(*snapshot(12), 12, 0.2)
                        command, plan = follower.step(*snapshot(12.2, speed=0.25), 12.2, 0.2)
                        self.assertLessEqual(max(command), 53)
                        self.assertNotIn("recovery", plan)
                    else:
                        self.assertLessEqual(max(command), 53)
                        self.assertNotIn("recovery", plan)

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

    def test_straight_window_rejects_s_bend_and_turn_at_loop_seam(self):
        bend = OrderedRoute([(0, 0), (.4, .3), (.8, 0), (1.2, -.3), (1.6, 0)])
        self.assertFalse(bend.is_straight_ahead(2, 12))
        loop = OrderedRoute([(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)], cyclic=True)
        loop.progress = 15
        self.assertFalse(loop.is_straight_ahead(2, 12))
        self.assertEqual(loop.progress, 15)

    def test_straight_band_at_cruise_and_ramp(self):
        profile = json.loads((Path(__file__).resolve().parents[1] / "profilo_guida.json").read_text())
        motors = MotorCalibration(**profile["motor_calibration"])
        for target in range(40, 71):
            for curvature in (-.35, 0, .35):
                command = (0, 0)
                for tick in range(12):
                    command = motors.commands(speed_mps=.27, curvature_1pm=curvature, elapsed_s=.2,
                                              straight_target=target, max_center_mps=.9, fit_curve=True,
                                              previous_left_pct=command[0], previous_right_pct=command[1])
                    if not tick:
                        self.assertEqual(command, (40, 40))
                self.assertGreaterEqual(min(command), max(40, target-10))
                self.assertLessEqual(max(command), min(70, target+10))
                if target == 70 and not curvature:
                    self.assertEqual(max(command), 70)

    def test_supervised_straight_pwm_with_recorded_fixes_or_waypoints(self):
        profile_path = Path(__file__).resolve().parents[1] / "profilo_guida.json"
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        east_scale = EARTH_RADIUS_M * math.pi / 180 * math.cos(math.radians(ORIGIN_LAT))
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        for planned, bend, limit, target, expected in (
            (True, False, 0.50, 50, 50),
            (False, False, 0.50, 50, 50),
            (True, True, 0.50, 50, 45),
            (True, False, 0.36, 50, 45),
            (True, False, 0.50, 46, 46),
            (True, False, 0.50, 40, 40),
            (True, False, 0.90, 70, 70),
            (True, False, 0.90, 60, 60),
            (True, True, 0.90, 70, 45),
        ):
            with self.subTest(planned=planned, bend=bend, limit=limit):
                points = []
                for index in range(5):
                    point = {"lat": ORIGIN_LAT + (0.6 if bend and index >= 2 else 0)
                             * 180 / (math.pi * EARTH_RADIUS_M),
                             "lon": ORIGIN_LON + index / east_scale}
                    if planned:
                        point["kind"] = "waypoint"
                    else:
                        point.update(rtk_status="FIX", timestamp=3 * index)
                    points.append(point)
                route = RouteReplay({"path_kind": "edited", "points": points}, fence())
                follower = RoverFollower(route, profile, adaptive=True, supervised=True,
                                          parameters={"max_speed_mps": limit, "straight_pwm_pct": target})
                follower.align(gps, imu, rtcm, 100)
                self.assertEqual(follower.step(gps, imu, rtcm, 100, 0, 0.2)[0], (40, 40))
                with patch.object(follower.motors, "commands", wraps=follower.motors.commands) as commands:
                    for tick in (0.2, 0.4, 0.6, 0.8, 1., 1.2, 1.4, 1.6):
                        command, _ = follower.step(gps, imu, rtcm, 100, tick, 0.2)
                self.assertEqual(commands.call_args.kwargs["straight_target"], None if bend else target)
                self.assertEqual(commands.call_args.kwargs["max_center_mps"], min(limit,.5) if bend else limit)
                self.assertLessEqual(max(command), expected)
                self.assertGreaterEqual(max(command), expected - 1)

    def test_speed_in_a_bend_comes_from_recorded_fixes_without_lookahead_penalty(self):
        meters_per_degree = EARTH_RADIUS_M * math.pi / 180
        scale_lon = meters_per_degree * math.cos(math.radians(ORIGIN_LAT))
        route = RouteReplay({"points": [
            {"lat": ORIGIN_LAT + y / meters_per_degree, "lon": ORIGIN_LON + x / scale_lon,
             "rtk_status": "FIX", "fix_timestamp": stamp}
            for x, y, stamp in ((0, 0, 10), (0.25, 0, 10.5), (1.0, 0, 12), (1.0, 1, 14), (1.0, 2, 16))
        ]}, fence())
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {}
        rtcm = {"connected": True, "age_seconds": 0.1}
        for gain in (None, 0.0, 1.6, 100.0):
            with self.subTest(gain=gain):
                parameters = {} if gain is None else {"steering_gain": gain}
                follower = RoverFollower(route, self.profile, adaptive=True, gnss_heading_only=True,
                                         approach_reference=(0, gps), parameters=parameters)
                follower.align(gps, imu, rtcm, 100)
                with patch.object(follower.motors, "commands", wraps=follower.motors.commands) as commands:
                    _, result = follower.step(gps, imu, rtcm, 100, 0, 0.2)
                limit = math.nextafter(2.0 / follower.motors.track_width_m, 0.0)
                requested = (10.0 if gain is None else gain) * result["curvature_1pm"]
                self.assertLess(result["lookahead_m"], 2.2)
                self.assertGreater(result["curvature_1pm"], 0)
                self.assertAlmostEqual(result["command_curvature_1pm"], min(limit, requested))
                if gain == 100.0:
                    self.assertGreater(requested, limit)
                self.assertAlmostEqual(result["recorded_speed_mps"], 0.5)
                self.assertAlmostEqual(commands.call_args.kwargs["speed_mps"], 0.5)

    def test_route_steers_and_stops_at_goal(self):
        commands = self.drive("Meta raggiunta")
        self.assertTrue(any(l != r for l, r in commands))

    def test_web_cross_track_limits_are_independent_for_track_and_connector(self):
        follower = RoverFollower(RouteReplay(mission(), fence()), self.profile, adaptive=True)
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}

        def gps_at(north):
            return {"lat": ORIGIN_LAT + math.degrees(north / EARTH_RADIUS_M), "lon": ORIGIN_LON,
                    "rtk_status": "FIX", "last_update": 100}

        follower.align(gps_at(0), imu, rtcm, 100)
        self.assertTrue(follower._guidance(gps_at(0.9), imu, rtcm, 100, 0)["ready"])
        with self.assertRaisesRegex(RouteStop, "Errore laterale oltre 1 m"):
            follower._guidance(gps_at(1.1), imu, rtcm, 100, 0)
        follower.approaching = True
        self.assertTrue(follower._guidance(gps_at(0.9), imu, rtcm, 100, 0)["ready"])
        with self.assertRaisesRegex(RouteStop, "Errore laterale oltre 1 m"):
            follower._guidance(gps_at(1.1), imu, rtcm, 100, 0)

    def test_transient_fix_and_rmc_speed_hold_and_recover_without_using_the_bad_fix(self):
        profile = {**self.profile, "max_speed_mps": 0.50, "fix_slowdown_start_mps": 1.20,
                   "fix_stop_mps": 1.50, "rmc_slowdown_start_mps": 1.50, "rmc_stop_mps": 2.00}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True, confirm_faults=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}

        def step(pose, tick):
            now = 100 + tick
            return follower.step(pose, {"yaw": 0, "last_update": now}, rtcm, now, tick, 0.2)

        follower.align(gps, {"yaw": 0, "last_update": 100}, rtcm, 100)
        step(gps, 0)
        jump = math.degrees(2.0 / (EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT))))
        bad = {**gps, "lon": gps["lon"] + jump, "last_update": 100.5,
               "speed_update": 100.5, "speed_kmh": 30}
        command, plan = step(bad, 0.5)
        self.assertEqual(command, (0, 0))
        self.assertIn("Velocita", plan["alert"])
        self.assertEqual(step(bad, 1.6)[0], (0, 0))  # The same sample cannot confirm an overspeed.
        command, plan = step({**gps, "last_update": 102, "speed_update": 102, "speed_kmh": 0}, 2)
        self.assertGreater(command[0], 0)
        self.assertNotIn("alert", plan)
        self.assertAlmostEqual(plan["fix_speed_mps"], 0)

    def test_sustained_fix_overspeed_with_two_distinct_intervals_stops(self):
        profile = {**self.profile, "fix_slowdown_start_mps": 1.20, "fix_stop_mps": 1.50}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True, confirm_faults=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}

        def drive(east, tick):
            now = 100 + tick
            lon = ORIGIN_LON + math.degrees(east / (EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT))))
            return follower.step({**gps, "lon": lon, "last_update": now},
                                 {"yaw": 0, "last_update": now}, rtcm, now, tick, 0.2)

        follower.align(gps, {"yaw": 0, "last_update": 100}, rtcm, 100)
        drive(0, 0)
        self.assertEqual(drive(1.7, 1)[0], (0, 0))
        with self.assertRaisesRegex(RouteStop, r"Spostamento GNSS .*limite 1\.500 m/s"):
            drive(3.6, 2.1)

    def test_overlapping_rtcm_and_compass_faults_keep_their_own_deadlines(self):
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower = RoverFollower(RouteReplay(mission(), fence()), self.profile, adaptive=True, use_compass=True,
                                  confirm_faults=True)
        imu = {"source": "WT9011DCL", "heading_deg": 90, "last_update": 100}
        follower.align(gps, imu, rtcm, 100)

        def step(tick, *, corrections=True, compass=True):
            now = 100 + tick
            return follower.step({**gps, "last_update": now}, {**imu, "last_update": now if compass else 90},
                                 {**rtcm, "connected": corrections}, now, tick, 0.2)

        self.assertEqual(step(0, corrections=False)[0], (0, 0))
        self.assertEqual(step(0.6, corrections=False, compass=False)[0], (0, 0))
        self.assertEqual(follower.fault_started, {"rtcm": (0, None), "imu": (0.6, None)})
        self.assertEqual(step(1.1, compass=False)[0], (0, 0))
        self.assertEqual(follower.fault_started, {"imu": (0.6, None)})
        self.assertEqual(step(1.59, compass=False)[0], (0, 0))
        with self.assertRaisesRegex(RouteStop, "Bussola"):
            step(1.61, compass=False)

    def test_cross_track_confirmation_continues_during_a_new_rtcm_fault(self):
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower = RoverFollower(RouteReplay(mission(), fence()), self.profile, adaptive=True, confirm_faults=True)
        follower.align(gps, {"yaw": 0, "last_update": 100}, rtcm, 100)
        off_track = {**gps, "lat": ORIGIN_LAT + math.degrees(1.1 / EARTH_RADIUS_M)}
        self.assertEqual(follower.step(off_track, {"yaw": 0, "last_update": 100}, rtcm, 100, 0, 0.2)[0], (0, 0))
        with self.assertRaisesRegex(RouteStop, "Errore laterale"):
            follower.step({**off_track, "last_update": 101.1}, {"yaw": 0, "last_update": 101.1},
                          {**rtcm, "connected": False}, 101.1, 1.1, 0.2)
        self.assertEqual(follower.fault_started["rtcm"], (1.1, None))

    def test_motion_watchdogs_keep_the_time_used_before_a_neutral_pause(self):
        follower = RoverFollower(self.route, self.profile, adaptive=True, confirm_faults=True)
        follower.progress_at = 1
        follower.traction_boost_started = 2
        follower.pivot_yaw = (10, 3)
        follower.pivot_pwm_at = 4
        follower.pause_motion(5)
        follower.pause_motion(9)
        follower._advance_paused_motion_clock(14)
        self.assertEqual(14 - follower.progress_at, 4)
        self.assertEqual(14 - follower.traction_boost_started, 3)
        self.assertEqual(14 - follower.pivot_yaw[1], 2)
        self.assertEqual(14 - follower.pivot_pwm_at, 1)

    def test_sustained_rmc_and_position_faults_stop_strictly_after_one_second(self):
        profile = {**self.profile, "max_speed_mps": 0.50, "fix_slowdown_start_mps": 1.20,
                   "fix_stop_mps": 1.50, "rmc_slowdown_start_mps": 1.50, "rmc_stop_mps": 2.00}
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        for issue, reason in [
                ({"speed_kmh": 30}, "Velocita GNSS oltre il limite"),
                ({"lat": ORIGIN_LAT + math.degrees(1.1 / EARTH_RADIUS_M)}, "Errore laterale oltre 1 m")]:
            with self.subTest(reason=reason):
                follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True,
                                          confirm_faults=True)
                follower.align(gps, {"yaw": 0, "last_update": 100}, rtcm, 100)
                def apply(tick):
                    now = 100 + tick
                    bad = {**gps, "speed_kmh": 0, **issue, "last_update": now, "speed_update": now}
                    return follower.step(bad, {"yaw": 0, "last_update": now}, rtcm, now, tick, 0.2)
                self.assertEqual(apply(0)[0], (0, 0))
                self.assertEqual(apply(1)[0], (0, 0))
                with self.assertRaisesRegex(RouteStop, reason):
                    apply(1.01)

    def test_rtk_recovery_requires_five_seconds_at_zero_and_two_fresh_fixes_within_a_minute(self):
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        for return_at, resume_at in ((2, 6), (58, 59), (60.5, None)):
            with self.subTest(return_at=return_at):
                follower = RoverFollower(RouteReplay(mission(), fence()), self.profile, adaptive=True,
                                          confirm_faults=True)
                follower.align(gps, {"yaw": 0, "last_update": 100}, rtcm, 100)

                def drive(tick, *, status="FIX", sample_at=None, corrections=rtcm):
                    now = 100 + tick
                    fix = {**gps, "rtk_status": status,
                           "last_update": now if sample_at is None else 100 + sample_at}
                    return follower.step(fix, {"yaw": 0, "last_update": now}, corrections, now, tick, 0.2)

                self.assertGreater(drive(0)[0][0], 0)
                self.assertEqual(drive(1, status="FLOAT")[0], (0, 0))
                self.assertEqual(drive(return_at, sample_at=0)[0], (0, 0))
                self.assertEqual(drive(return_at + 0.1)[0], (0, 0))
                if resume_at is None:
                    with self.assertRaisesRegex(RouteStop, "Ripresa RTK scaduta dopo 60 s"):
                        drive(61)
                else:
                    if return_at < 5:
                        self.assertEqual(drive(5.9)[0], (0, 0))
                    self.assertEqual(drive(resume_at, corrections={**rtcm, "connected": False})[0], (0, 0))
                    if return_at > 5:
                        self.assertEqual(drive(resume_at + 0.1, sample_at=return_at + 0.1)[0], (0, 0))
                    self.assertGreater(drive(resume_at + 0.2)[0][0], 0)
                    self.assertIsNone(follower.rtk_wait_since)

    def test_web_allows_one_second_control_gap_without_increasing_motor_ramp_step(self):
        follower = RoverFollower(RouteReplay(mission(), fence()), self.profile, adaptive=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(gps, imu, rtcm, 100)
        command, _ = follower.step(gps, imu, rtcm, 100, 0, 1.0)
        self.assertEqual(command, (10, 10))
        with self.assertRaisesRegex(RouteStop, "Ritardo nel ciclo di controllo"):
            follower.step(gps, imu, rtcm, 100, 1.01, 1.01)

    def test_web_tapers_traction_before_limit_and_reports_rmc_and_fix_speed_on_stop(self):
        profile = {**self.profile, "max_speed_mps": 0.5, "slowdown_start_mps": 0.4}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(gps, imu, rtcm, 100)
        follower.previous = (18, 18)
        # RMC speed can be present without a fresh course.
        moving = {**gps, "speed_kmh": 0.46 * 3.6, "speed_update": 100}
        command, plan = follower.step(moving, imu, rtcm, 100, 0, 0.2)
        self.assertEqual(command, (14, 14))
        self.assertAlmostEqual(plan["speed_ceiling_mps"], 0.2)
        overspeed = {**moving, "speed_kmh": 0.52 * 3.6, "last_update": 100.2}
        with self.assertRaisesRegex(RouteStop, r"RMC 0\.520 m/s, tra FIX 0\.000 m/s, PWM SX/DX 14/14%"):
            follower.step(overspeed, imu, rtcm, 100.2, 0.2, 0.2)

    def test_jump_between_fixes_still_stops_with_missing_rmc_speed(self):
        profile = {**self.profile, "max_speed_mps": 0.5}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(gps, imu, rtcm, 100)
        follower.step(gps, imu, rtcm, 100, 0, 0.2)
        east = math.degrees(0.52 / (EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT))))
        jump = {**gps, "lon": gps["lon"] + east, "last_update": 101}
        with self.assertRaisesRegex(RouteStop, r"Spostamento GNSS .*RMC assente, tra FIX 0\.520 m/s"):
            follower.step(jump, {**imu, "last_update": 101}, rtcm, 101, 1, 0.2)

    def test_web_rmc_thresholds_do_not_raise_the_fix_or_motor_limits(self):
        profile = {**self.profile, "max_speed_mps": 0.5,
                   "rmc_slowdown_start_mps": 1.0, "rmc_stop_mps": 2.0}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True)
        gps = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX", "last_update": 100,
               "speed_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(gps, imu, rtcm, 100)
        _, before = follower.step({**gps, "speed_kmh": 3.6}, imu, rtcm, 100, 0, 0.2)
        self.assertAlmostEqual(before["speed_ceiling_mps"], 0.5)
        _, taper = follower.step({**gps, "speed_kmh": 1.5 * 3.6}, imu, rtcm, 100, 0.2, 0.2)
        self.assertAlmostEqual(taper["speed_ceiling_mps"], 0.25)
        with self.assertRaisesRegex(RouteStop, r"Velocita GNSS oltre il limite \(limite 2\.000 m/s"):
            follower.step({**gps, "speed_kmh": 2.01 * 3.6}, imu, rtcm, 100, 0.4, 0.2)
        east = math.degrees(0.52 / (EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT))))
        jump = {**gps, "lon": gps["lon"] + east, "last_update": 101, "speed_kmh": 3.6}
        with self.assertRaisesRegex(RouteStop, r"Spostamento GNSS .*limite 0\.500 m/s"):
            follower.step(jump, {**imu, "last_update": 101}, rtcm, 101, 1, 0.2)

    def test_fix_speed_uses_receiver_interval_even_across_midnight(self):
        profile = {**self.profile, "max_speed_mps": 0.5}
        follower = RoverFollower(RouteReplay(mission(), fence()), profile, adaptive=True)
        first = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "rtk_status": "FIX",
                 "last_update": 100, "fix_utc_sod": 86399.5}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower.align(first, imu, rtcm, 100)
        follower.step(first, imu, rtcm, 100, 0, 0.2)
        dx = math.degrees(0.4 / (EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT))))
        next_fix = {**first, "lon": first["lon"] + dx, "last_update": 100.75, "fix_utc_sod": 0.5}
        _, plan = follower.step(next_fix, {**imu, "last_update": 100.75}, rtcm, 100.75, 0.75, 0.2)
        self.assertAlmostEqual(plan["fix_speed_mps"], 0.4)
        self.assertAlmostEqual(follower.fix_interval, 1.0)

    def test_inconsistent_receiver_interval_cannot_hide_a_position_jump(self):
        follower = RoverFollower(self.route, self.profile, adaptive=True)
        follower._check_speed({"last_update": 100, "fix_utc_sod": 20}, (0, 0), 100)
        with self.assertRaisesRegex(RouteStop, r"Intervallo FIX incoerente .*GNSS 10\.000 s"):
            follower._check_speed({"last_update": 101, "fix_utc_sod": 30}, (1, 0), 101)
        with self.assertRaisesRegex(RouteStop, "timestamp FIX non crescente"):
            follower._check_speed({"last_update": 101, "fix_utc_sod": 19}, (0.2, 0), 101)

    def test_resume_joins_at_least_one_metre_ahead_without_restarting_the_mission(self):
        route = RouteReplay(mission(), fence())
        progress = 1.1
        east_per_degree = EARTH_RADIUS_M * math.cos(math.radians(ORIGIN_LAT)) * math.pi / 180
        anchor = {"lat": ORIGIN_LAT, "lon": ORIGIN_LON + progress / east_per_degree, "imu_yaw_deg": 0}
        gps = {**anchor, "rtk_status": "FIX", "last_update": 100}
        imu = {"yaw": 0, "last_update": 100}
        rtcm = {"connected": True, "age_seconds": 0.1}
        follower = RoverFollower(route, self.profile, approach_reference=([(0, 0)], anchor),
                                 straight=True, adaptive=True, entry_radius=5, resume_from_m=progress)
        self.assertTrue(follower.align(gps, imu, rtcm, 100)["ready"])
        self.assertTrue(follower.approaching)
        self.assertGreaterEqual(follower.route.length_m, 1)
        self.assertGreaterEqual(follower.ordered.progress, progress + 0.99)
        joined_at = follower.ordered.progress
        joined = {**gps, "lon": ORIGIN_LON + (joined_at - 0.4) / east_per_degree}
        _, plan = follower.step(joined, imu, rtcm, 100, 0, 0.2)
        self.assertEqual(plan["phase"], "traccia")
        self.assertGreaterEqual(follower.ordered.progress, joined_at)
        self.assertLess(plan["remaining_route_m"], route.length_m - progress)

    def test_resume_requires_both_alignment_and_geofence_clearance(self):
        ordered = OrderedRoute([(0, 0), (8, 0)])
        with self.assertRaisesRegex(RouteStop, "Nessun raccordo di ripresa valido"):
            resume_entry(ordered, 2, (2, 0), 180, lambda _: 10, 2)
        with self.assertRaisesRegex(RouteStop, "Nessun raccordo di ripresa valido"):
            resume_entry(ordered, 2, (2, 0), 0, lambda point: 1 if 2.2 < point[0] < 2.6 else 10, 2)

    def test_closed_loop_keeps_driving_across_successive_laps(self):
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
        self.assertTrue(initial["repeat_loop"])
        commands = []
        for index in range(2 * samples + 20):
            command, plan = follower.step(*snapshot(index), index * 0.2, 0.2)
            commands.append(command)
            self.assertTrue(plan["repeat_loop"])
            self.assertTrue(all(value >= 0 for value in command))
        for crossing in (samples, 2 * samples):
            self.assertTrue(all(min(command) > 0 for command in commands[crossing-1:crossing+2]))
        self.assertGreater(follower.ordered.progress, 2 * route.length_m)

    def test_loss_of_fix_or_operator_hold_stops_motion(self):
        self.drive("RTK FIX assente", fault="fix")
        self.drive("Comando di presenza operatore scaduto", fault="presence")

    def test_broken_wheels_cannot_arm(self):
        with self.assertRaisesRegex(ValueError, "ruote"):
            RoverFollower(self.route, self.profile | {"wheels_verified": False})


if __name__ == "__main__":
    unittest.main()
