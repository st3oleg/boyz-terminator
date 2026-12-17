import asyncio
import csv
import gzip
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from modules.replay_offsets import HEADER, OffsetLog, offset_row
from modules.lidar_live import LidarFeed
from modules.route_replay import OrderedRoute
from modules.web_replay import ReplaySession, WebReplay, trace_sample
from test_web_replay import FakeFollower, FakeSocket


def scan():
    points = [(math.degrees(math.atan2(x, y)), math.hypot(x, y)*1000, 100, 10)
              for x in (-1.6, 1.4) for y in range(-3, 4)]
    return dict(points=points, rays=len(points), age_ms=8)


class OffsetRecordingTest(unittest.IsolatedAsyncioTestCase):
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
