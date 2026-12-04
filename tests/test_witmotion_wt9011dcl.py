import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules.witmotion import ADDRESS, WitMotionReader, compass_heading
from modules.witmotion_collector import collect, publish_sample


class WitMotionWT9011DCLTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "sample.json"
        with patch.dict("os.environ", WITMOTION_HEADING_SIGN="1", WITMOTION_HEADING_OFFSET_DEG="10"):
            self.reader = WitMotionReader(self.path)

    def test_wt9011dcl_sample_preserves_timestamp_and_wraps_heading(self):
        sample = SimpleNamespace(roll=22.5, pitch=-22.5, yaw=-90, t=time.time())
        publish_sample(self.path, sample)
        data = self.reader.get_data()
        self.assertEqual((data["roll"], data["pitch"], data["yaw"]), (22.5, -22.5, -90))
        self.assertEqual(data["last_update"], sample.t)
        self.assertEqual(compass_heading(data, time.time()), 280)

    def test_wt9011dcl_stale_sample_and_bad_payload_are_unavailable(self):
        publish_sample(self.path, SimpleNamespace(roll=0, pitch=0, yaw=90, t=time.time() - 3))
        self.assertFalse(self.path.exists())
        publish_sample(self.path, SimpleNamespace(roll=0, pitch=0, yaw=90, t=time.time()))
        with patch("modules.witmotion.time.monotonic", return_value=time.monotonic() + 1):
            self.assertIsNone(self.reader.get_data()["heading_deg"])
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.path.write_text(json.dumps({**data, "source": "WT6061"}), encoding="utf-8")
        self.assertIsNone(self.reader.get_data()["heading_deg"])
        self.path.write_text("{", encoding="utf-8")
        self.assertEqual(self.reader.get_data()["last_update"], 0)


class WitMotionWT9011DCLCollectorTest(unittest.IsolatedAsyncioTestCase):
    async def test_wt9011dcl_uses_configured_device_and_clears_sample_on_stop(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(directory) / "sample.json"
        target = SimpleNamespace(address=ADDRESS)
        other = SimpleNamespace(address="00:11:22:33:44:55")
        first_sample_published = asyncio.Event()
        selected_devices = []

        class FakeWitClient:
            def __init__(self, *, on_status, on_disconnect):
                self.on_disconnect = on_disconnect
                self.is_connected = False

            async def scan(self, *, timeout):
                return [(other, None, -10), (target, None, -50)]

            async def connect_device(self, device):
                selected_devices.append(device)
                self.is_connected = True

            async def stream(self):
                yield SimpleNamespace(roll=1, pitch=2, yaw=3, t=time.time())
                first_sample_published.set()
                await asyncio.Future()

            async def disconnect(self):
                self.is_connected = False
                self.on_disconnect(True)

        task = asyncio.create_task(collect(FakeWitClient, ADDRESS, path))
        try:
            await asyncio.wait_for(first_sample_published.wait(), timeout=1)
            self.assertEqual(selected_devices, [target])
            self.assertEqual(WitMotionReader(path).get_data()["yaw"], 3)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=1)

        self.assertFalse(path.exists())
