import asyncio
import gzip
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from modules.lidar_live import LidarFeed
from modules.replay_sensors import SensorLog, frame
from test_lidar_live import Serial


class SyncTest(unittest.IsolatedAsyncioTestCase):
    def test_signed_time_and_quality(self):
        def sample(status="FIX", stamp=10, heading=1):
            gps = dict(last_update=stamp, lat=45, lon=12, rtk_status=status)
            imu = dict(last_update=10.14, yaw=-1, heading_deg=heading)
            return frame(10.15, 8, gps, imu, [(1, 7.9, 10.1, [])], 0, None)
        packet = sample()["lidar"][0]
        self.assertEqual((packet["gps_dt_ms"], packet["imu_dt_ms"]), (100, -40))
        self.assertTrue(packet["paired"])
        for row in (sample("FLOAT"), sample(stamp=9), sample(stamp=11), sample(heading=None)):
            self.assertFalse(row["lidar"][0]["paired"])
        self.assertIsNone(sample("NO FIX")["gps"]["lat"])

    async def test_video_subscription_repeated_timestamps_and_final_drain(self):
        sensor = Serial()
        feed = LidarFeed(lambda: sensor)
        self.addCleanup(feed.close)
        gps = lambda: dict(last_update=time.time(), lat=45, lon=12, rtk_status="FIX")
        imu = lambda: dict(last_update=time.time(), heading_deg=42, roll=3, pitch=2, yaw=1)
        with tempfile.TemporaryDirectory() as root, feed.packets(threading.Event()) as video:
            feed._publish(time.time(), [(180, 555, 0)])
            next(video)
            log = SensorLog(Path(root), time.time(), "test", "Prova", (gps, imu), feed)
            try:
                stamp = time.time()
                for d in (0, 1000):
                    feed._publish(stamp, [(359.75, d, 40)])
                    self.assertEqual(next(video)[1][0][1], d)
                await asyncio.sleep(1.1)
                feed._publish(time.time(), [(0, 2000, 10)])
            finally:
                log.stop()
                feed._publish(time.time(), [(0, 3000, 10)])
                await asyncio.wait_for(log.task, 2)
            self.assertEqual(sensor.opens, 1)
            with gzip.open(next(Path(root).glob("*.gz")), "rt") as f:
                rows = [json.loads(line) for line in f]
            packets = [p for row in rows for p in row.get("lidar", [])]
            self.assertEqual([p["samples"][0][1] for p in packets], [0, 1000, 2000])
            self.assertEqual(rows[-1]["packets"], 3)
            self.assertEqual(rows[-1]["lost"], 0)

    async def test_overflow_is_counted(self):
        sensor = Serial()
        feed = LidarFeed(lambda: sensor)
        self.addCleanup(feed.close)
        feed.snapshot()
        with tempfile.TemporaryDirectory() as root:
            log = SensorLog(Path(root), time.time(), "test", "Prova", (dict, dict), feed)
            for i in range(132):
                feed._publish(time.time(), [(0, i, 1)])
            log.stop()
            await asyncio.wait_for(log.task, 2)
            with gzip.open(next(Path(root).glob("*.gz")), "rt") as f:
                last = json.loads(list(f)[-1])
            self.assertEqual((last["lost"], last["packets"], last["paired"]), (4, 128, 0))
