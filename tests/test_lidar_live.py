"""Simulated COIN-D6. No GPIO, physical serial port or motor commands."""
import json
from queue import Queue, Empty
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from modules.lidar_live import LidarFeed
from modules.filare_recording import FilareRecording


class Serial:
    in_waiting = 0

    def __init__(self):
        self.queue = Queue()
        self.closed = threading.Event()
        self.opens = 0

    def __enter__(self):
        self.opens += 1
        return self

    def __exit__(self, *_):
        self.closed.set()

    def reset_input_buffer(self):
        pass

    def read(self, _size):
        try:
            return self.queue.get(timeout=.01)
        except Empty:
            return b""


def packet(mm):
    return struct.pack("<2sBBHHHBH", b"\xaa\x55", 0, 1, 180*128, 180*128, 0, 120, mm*4)


class LidarTest(unittest.TestCase):
    def setUp(self):
        self.sensor = Serial()
        self.feed = LidarFeed(lambda: self.sensor)
        self.addCleanup(self.feed.close)

    def wait(self, fn):
        end = time.monotonic()+2
        while not fn():
            self.assertLess(time.monotonic(), end)
            time.sleep(.005)

    def test_one_reader_and_unfiltered_recording(self):
        self.assertIsNone(self.feed.snapshot()["age_ms"])
        with tempfile.TemporaryDirectory() as root, patch("modules.filare_recording.lidar",self.feed):
            rec = FilareRecording(root, "b"*32, "usb1", False)
            task = threading.Thread(target=rec._record_lidar,daemon=True)
            task.start()
            try:
                self.wait(lambda: self.feed.subscriber is not None)
                self.sensor.queue.put(packet(4800))
                self.wait(lambda: rec.lidar_packets==1)
                result = self.feed.snapshot()
                self.assertEqual(result["points"][0][:3], (0,4800,120))
                self.sensor.queue.put(packet(0))
                self.wait(lambda: rec.lidar_packets==2)
                self.assertEqual(self.feed.snapshot()["points"], [])
                self.assertEqual(self.feed.snapshot()["rays"], 1)
                self.assertEqual(self.sensor.opens,1)
                with self.feed.condition:
                    self.feed.until = 0
                self.assertFalse(self.sensor.closed.wait(.05))
            finally:
                rec.stop_event.set()
                task.join(2)
            self.assertTrue(self.sensor.closed.wait(1))
            self.assertTrue(rec.lidar_saved)
            lines = (rec.directory/"lidar.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(r)["samples"][0][1] for r in lines],[4800,0])

    def test_record_first_then_view_and_idle_release(self):
        with self.feed.packets(threading.Event()) as packets:
            self.sensor.queue.put(packet(3200))
            self.assertEqual(next(packets)[1][0][1],3200)
            for _ in range(3):
                self.assertEqual(self.feed.snapshot()["points"][0][1],3200)
            self.assertEqual(self.sensor.opens,1)
        self.assertFalse(self.sensor.closed.wait(.05))
        with self.feed.condition:
            self.feed.until = 0
        self.assertTrue(self.sensor.closed.wait(1))

    def test_expired_points(self):
        self.feed.snapshot()
        self.feed._publish(time.time(),[(90,900,20)])
        with patch("modules.lidar_live.time.monotonic",return_value=time.monotonic()+.4):
            self.assertEqual(self.feed.snapshot()["points"], [])

    def test_unavailable_sensor(self):
        def fail():
            raise OSError("Occupato")
        self.feed.open_sensor = fail
        with self.assertRaisesRegex(OSError,"LiDAR non disponibile"):
            with self.feed.packets(threading.Event()) as packets:
                next(packets)
        self.assertIsNotNone(self.feed.snapshot()["error"])
        self.assertEqual(self.feed.snapshot()["points"], [])
