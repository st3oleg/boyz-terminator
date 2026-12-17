import asyncio
import csv
import gzip
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules.replay_offsets import HEADER, OffsetLog, interpolate, offset_row
from modules.lidar_live import LidarFeed
from modules.route_replay import OrderedRoute
from modules.web_replay import ReplaySession, WebReplay, replay_offset, trace_sample
from test_web_replay import FakeFollower, FakeSocket


def scan():
    points = [(math.degrees(math.atan2(x, y)), math.hypot(x, y)*1000, 100, 10)
              for x in (-1.6, 1.4) for y in range(-3, 4)]
    return dict(points=points, rays=len(points), age_ms=8)


class OffsetRecordingTest(unittest.IsolatedAsyncioTestCase):
    async def test_one_hz_fix_five_hz_scan_csv_and_browser(self):
        session = ReplaySession(FakeSocket())
        route = OrderedRoute([(0, 0), (0, 10)])
        with tempfile.TemporaryDirectory() as root:
            log = OffsetLog(root, session, replay_offset, 10)
            log.stop()
            await log.finish()
            log.sensors = SimpleNamespace(headings=[(10.49, 0), (10.69, 0), (10.89, 0)])
            exported = []
            for n in range(6):
                at = 10.1+n*.2
                fix = 10+n//5
                plan = dict(phase="traccia", cross_track_error_m=.02)
                view = (route, 3, (.02, 3), 90, None, plan)
                session.comparison_input = (view, "FIX", fix, at, 1.5)
                rtk = replay_offset(session, at, recording=True)
                row = log.measure(at, scan(), rtk)
                rows = log.collect(at, row, rtk)
                log.latest = (at, row)
                exported.append(trace_sample(FakeFollower(), ({}, {}, {}, at), (0, 0), plan,
                                             n, use_compass=False, offsets=log)["drive"]["offsets"])
                if rows:
                    log.append(rows)
            with log.path.open(encoding="utf8") as file:
                saved = list(csv.DictReader(file))
            self.assertEqual([r["campione_utc"] for r in saved], [r["campione_utc"] for r in exported])
            self.assertEqual([r["confronto"] for r in saved], [r["confronto"] for r in exported])
            self.assertEqual([r["confronto"] for r in saved], ["OK"]*2+["OK interpolato"]*3+["OK"])

    def test_scan_between_two_fixes_and_stop_without_extrapolation(self):
        log = OffsetLog.__new__(OffsetLog)
        log.anchor, log.pending = None, []
        log.sensors = SimpleNamespace(headings=[(10.49, 0), (10.62, 90)])
        log.sensor_readers, log.mission = None, "Collaudo"
        first = dict(fix=10, bearing=359, offset_m=.02, progress_m=3)
        last = dict(fix=11, bearing=1, offset_m=.06, progress_m=3.5)
        wait = dict(wait_for_fix=10, error="Attesa FIX RTK recente")
        log.collect(10.1, {}, first)
        row = log.measure(10.51, scan(), wait)
        self.assertEqual(log.collect(10.51, row, wait), [])
        self.assertTrue(row["sync_pending"])
        self.assertEqual(log.collect(11.1, {}, last), [row, {}])
        self.assertNotIn("sync_pending", row)
        self.assertEqual(row["confronto"], "OK interpolato")
        self.assertEqual((row["rtk_dx_m"], row["lidar_meno_rtk_m"]), (.04, .06))
        self.assertEqual((row["dt_imu_ms"], row["intervallo_fix_ms"]), (10, 1000))
        self.assertIsNone(row["eta_fix_ms"])
        wait.update(wait_for_fix=11)
        tail = log.measure(11.5, scan(), wait)
        log.collect(11.5, tail, wait)
        self.assertEqual(log.flush_pending(), [tail])
        self.assertNotIn("sync_pending", tail)
        self.assertIsNone(tail["rtk_dx_m"])

    def test_reject_inconsistent_geometry_timing_or_missing_imu(self):
        first = dict(fix=10, bearing=0, offset_m=.02, progress_m=3)
        for change, imu in [({}, []), ({}, [(10.3, 0)]), ({}, [(10.5, 15)]),
                            ({"fix": 11.4}, [(10.5, 0)]), ({"fix": 10.4}, [(10.5, 0)]),
                            ({"progress_m": 2}, [(10.5, 0)]), ({"bearing": 30}, [(10.5, 0)])]:
            row = dict(prua_dx_gradi=0, scarto_dx_m=.1)
            interpolate(row, 10.5, first, {**first, "fix": 11, **change}, imu)
            self.assertNotIn("rtk_dx_m", row)
            self.assertNotIn("lidar_meno_rtk_m", row)

    def test_trace_includes_drive_parameters_and_only_recent_offsets(self):
        follower = FakeFollower()
        follower.parameters = {"straight_pwm_pct": 60, "max_speed_mps": .9}
        gps = dict(lat=45, lon=12, last_update=100, rtk_status="FIX",
                   speed_kmh=1.8, speed_update=100)
        plan = dict(phase="traccia", straight_target_pct=50, straight_braking=True,
                    speed_ceiling_mps=.9, command_curvature_1pm=.03)
        def sample(now):
            return trace_sample(follower, (gps, {}, {}, now), (50, 51), plan, 1,
                                use_compass=False, offsets=self)["drive"]
        self.latest = (100, {"memoria_json": '{"ends":[[1,2]]}'})
        drive = sample(100.2)
        self.assertEqual(drive["offsets"], self.latest[1])
        self.assertEqual((drive["slider_pct"], drive["target_pct"], drive["gps_mps"]), (60, 50, .5))
        self.assertTrue(drive["braking"])
        self.assertIsNone(sample(100.4)["offsets"])
        self.assertIsNone(sample(102)["gps_mps"])

    def test_turn_preserves_previous_geometry_without_current_lane(self):
        memory = dict(turning=True, lines=[[[1, 2], [3, 4]]], ends=[[3, 4]])
        row = dict(zip(HEADER, offset_row(1, {"error": "Filari insufficienti"},
                                         {"error": "Svolta"}, "A", memory=memory)))
        self.assertEqual(json.loads(row["memoria_json"]), memory)
        self.assertIsNone(row["scarto_dx_m"])

    def test_partial_and_divergent_samples(self):
        fix = dict(offset_m=-.03, angle_deg=0, fix_age_ms=100, progress_m=5)
        for lidar in ({"error": "Assente"}, dict(scan(), age_ms=180), dict(scan(), points=[])):
            row = dict(zip(HEADER, offset_row(1, lidar, fix, "A")))
            self.assertEqual(row["rtk_dx_m"], -.03)
            self.assertIsNone(row["scarto_dx_m"])
            self.assertIsNone(row["lidar_meno_rtk_m"])
        for rtk in ({"error": "FLOAT"}, dict(fix, angle_deg=11)):
            row = dict(zip(HEADER, offset_row(1, scan(), rtk, "A")))
            self.assertEqual(row["scarto_dx_m"], .1)
            self.assertIsNone(row["lidar_meno_rtk_m"])

    async def test_disk_full_and_sensor_failure(self):
        session = ReplaySession(FakeSocket())
        session.replay_input = {"mission": {"mission": "Giro 1"}}
        with tempfile.TemporaryDirectory() as root, patch("modules.replay_offsets.lidar.snapshot", side_effect=OSError):
            with patch("modules.replay_offsets.shutil.disk_usage", side_effect=OSError("disco pieno")):
                log = OffsetLog(root, session, lambda *_: {"error": "FLOAT"}, time.time())
                await asyncio.wait_for(log.task, 2)
                self.assertEqual(log.count, 0)
            log = OffsetLog(root, session, lambda *_: {"error": "FLOAT"}, time.time())
            try:
                async with asyncio.timeout(2):
                    while not log.count:
                        await asyncio.sleep(.01)
            finally:
                log.end.set()
                await log.task
            with log.path.open(encoding="utf8") as file:
                row = next(csv.DictReader(file))
                self.assertEqual(row["traccia"], "Giro 1")
                self.assertIn("LiDAR", row["supporto"])
                self.assertEqual(row["confronto"], "FLOAT")

    async def test_automatic_replay_without_media_or_browser(self):
        class Follower(FakeFollower):
            ordered = OrderedRoute([(0, 0), (10, 0)])

            def _position(self, gps):
                return (0, .03)

            def step(self, gps, *args):
                return (10, 10), dict(phase="traccia", cross_track_error_m=.03)

        def snapshot():
            now = time.time()
            return (dict(lat=45.9, lon=12.4, rtk_status="FIX", last_update=now), {},
                    dict(connected=True, age_seconds=.1), now)

        socket = FakeSocket()
        session = ReplaySession(socket)
        commands = []
        feed = LidarFeed()
        feed.snapshot = scan
        feed.raw_since = lambda cursor: (cursor, [], "Sensore simulato assente")
        with tempfile.TemporaryDirectory() as root, patch("modules.replay_offsets.lidar", feed):
            replay = WebReplay(snapshot, lambda: (0, 0, True), lambda *pwm: commands.append(pwm),
                               lambda: commands.append((0, 0)), profile_path="unused", fence_path="unused",
                               offsets_dir=root, sensor_readers=(lambda: snapshot()[0], dict))
            replay.owner = session
            task = asyncio.create_task(replay.run(session, Follower(), 30, record_trace=True))
            try:
                await socket.until("ready")
                pulse = await socket.until("presence")
                self.assertEqual(list(Path(root).iterdir()), [])
                session.accept_hold(pulse["challenge"], time.monotonic())
                await socket.until("running")
                await asyncio.sleep(.5)
            finally:
                replay.stop("Fine test")
                await asyncio.wait_for(task, 3)
            self.assertEqual(commands[-1], (0, 0))
            path, = Path(root).glob("Riproduzione_*.csv")
            with path.open(encoding="utf8") as file:
                rows = list(csv.DictReader(file))
            self.assertGreaterEqual(len(rows), 2)
            self.assertEqual(rows[0]["confronto"], "OK")
            self.assertEqual(float(rows[0]["lidar_meno_rtk_m"]), .13)
            with gzip.open(path.with_suffix(".sensori.jsonl.gz"), "rt") as stream:
                data = [json.loads(line) for line in stream]
            self.assertEqual(data[0]["event"], "start")
            self.assertEqual(data[-1]["event"], "stop")
            self.assertTrue(data[1]["gps"]["valid"])
            self.assertFalse(data[1]["imu"]["valid"])
            self.assertEqual(data[1]["lidar_error"], "Sensore simulato assente")
