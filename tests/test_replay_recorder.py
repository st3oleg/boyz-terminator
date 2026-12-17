import asyncio
import gzip
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from modules.filare_recording import FilareRecording
from modules.lidar_live import LidarFeed
from modules.witmotion import SOURCE
from modules.replay_recorder import ReplayRecorder, recording_names
from modules.web_replay import ReplaySession, WebReplay
from test_web_replay import FakeFollower, FakeSocket, ROOT


class FakeCapture(FilareRecording):
    def start(self):
        self.video_frames = 10
        self.lidar_packets = 5
        self.video_saved = self.lidar_saved = True


class ReplayRecorderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.rec = ReplayRecorder(self.root, lambda: True)
        self.socket = FakeSocket()
        self.session = ReplaySession(self.socket)
        self.session.replay_input = {"mission":{"mission":"Giro 2"}}
        self.commands = []
        self.replay = WebReplay(self.snapshot, lambda: (0,0,True), lambda *p: self.commands.append(p),
                                lambda: self.commands.append((0,0)), profile_path=ROOT/"profilo_guida.json",
                                fence_path=ROOT/"unused", recorder=self.rec)
        self.replay.owner = self.session
        mock = patch("modules.replay_recorder.FilareRecording", FakeCapture)
        mock.start()
        self.addCleanup(mock.stop)
        self.fix = time.time()

    def snapshot(self):
        return (dict(lat=45, lon=11, rtk_status="FIX", last_update=self.fix), {},
                dict(connected=True, age_seconds=0), time.time())

    async def begin(self, armed, full=False):
        self.task = asyncio.create_task(self.replay.run(self.session, FakeFollower(), 30, record_trace=True))
        self.addAsyncCleanup(self.cleanup_run)
        await self.socket.until("ready")
        self.replay.set_capture(self.session, armed, full)
        self.assertFalse(self.rec.busy)
        self.assertIsNone(self.session.last_hold)
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic())
        await self.socket.until("running")

    async def cleanup_run(self):
        self.replay.stop("Fine test")
        await asyncio.wait_for(self.task, 2)
        await self.rec.shutdown()

    async def test_stop_before_finalize_and_save_distinct_fixes(self):
        release = asyncio.Event()
        async def finish(capture):
            self.assertEqual(self.commands[-1], (0,0))
            await asyncio.wait_for(release.wait(), 2)
            return await FilareRecording.finish(capture)
        with patch.object(FakeCapture, "finish", finish):
            await self.begin(True)
            self.assertEqual((await self.socket.until("capture_status"))["capture_phase"], "active")
            await self.socket.until("trace_samples")
            self.replay.stop("Arresto operatore")
            await asyncio.wait_for(self.task, 1)
            self.assertIsNone(self.replay.owner)
            self.assertTrue(self.rec.busy)
            release.set()
            await self.rec.shutdown()
        path = next(self.root.glob("*.json"))
        mission = json.loads(path.read_bytes())
        meta = mission["capture"]
        self.assertEqual((mission["mission"], path.name), recording_names(meta["started_at"], meta["id"]))
        self.assertEqual(mission["timestamp"], meta["started_at"])
        self.assertEqual(mission["source_mission"], "Giro 2")
        self.assertEqual(mission["points_count"], 1)
        self.assertEqual(mission["points"][0]["fix_timestamp"], self.fix)
        self.assertEqual(mission["capture"]["video"]["camera"], "usb1")
        self.assertEqual(mission["capture"]["lidar"]["packets"], 5)

    async def test_toggle_only_own_session_and_does_not_stop_drive(self):
        await self.begin(False)
        self.replay.set_capture(ReplaySession(FakeSocket()), True)
        self.assertFalse(self.rec.busy)
        self.replay.set_capture(self.session, True)
        await self.socket.until("capture_status")
        self.replay.set_capture(self.session, False)
        await self.rec.task
        self.assertIs(self.replay.owner, self.session)
        self.assertIsNone(self.session.stop_reason)
        self.assertNotIn((0,0), self.commands)

    async def test_full_capture_keeps_drive_and_links_existing_sensor_logs(self):
        feed = LidarFeed()
        feed.snapshot = lambda: dict(error="Nessuna corsia")
        def raw_since(cursor):
            feed.sequence = cursor+1
            return feed.sequence, [(feed.sequence, time.monotonic(), time.time(), [(0, 1000, 24)])], None
        feed.raw_since = raw_since
        self.replay.offsets_dir = self.root / "scostamenti"
        self.replay.sensor_readers = (
            lambda: dict(self.snapshot()[0], last_update=time.time()),
            lambda: dict(source=SOURCE, last_update=time.time(), heading_deg=12, roll=1, pitch=2, yaw=3))
        with patch("modules.replay_offsets.lidar", feed):
            await self.begin(True, full=True)
            await self.socket.until("trace_samples")
            await asyncio.sleep(.25)
            self.replay.stop("Arresto operatore")
            await self.task
            await self.rec.shutdown()
        self.assertEqual(self.commands[-1], (0, 0))
        mission = json.loads(next(self.root.glob("*.json")).read_bytes())
        full = mission["full_recording"]
        self.assertEqual(mission["capture_warning"], "")
        self.assertGreater(full["imu_updates"], 0)
        self.assertGreater(full["samples"], mission["points_count"])
        folder = self.root / "media" / mission["capture"]["id"]
        rows = [json.loads(line) for line in (folder / full["drive"]).read_text().splitlines()]
        self.assertEqual(rows[0]["reference"]["mission"], "Giro 2")
        self.assertEqual(rows[1]["pwm"], [10, 10])
        self.assertTrue(rows[1]["rtcm_connected"])
        self.assertEqual(rows[-1]["event"], "stop")
        self.assertEqual(len(rows)-2, full["samples"])
        self.assertTrue((self.replay.offsets_dir / full["offsets"]).is_file())
        with gzip.open(self.replay.offsets_dir / full["sensors"], "rt") as file:
            sensors = [json.loads(line) for line in file]
        self.assertEqual(sensors[0]["capture_id"], rows[0]["sensor_id"])
        self.assertEqual(sensors[1]["imu"]["yaw"], 3)
        self.assertEqual(sensors[-1]["event"], "stop")

    async def test_full_capture_unavailable_does_not_silently_record_only_video(self):
        self.replay.set_capture(self.session, True, True)
        self.assertEqual((await self.socket.until("capture_status"))["capture_phase"], "error")
        self.assertFalse(self.session.record_media)
        self.assertFalse(self.rec.busy)

    def test_recording_names(self):
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo("Europe/Rome")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA zone data missing")
        for month, hour in ((1, "11"), (7, "12")):
            timestamp = datetime(2026, month, 5, 10, 4, 9, tzinfo=timezone.utc).timestamp()
            title, filename = recording_names(timestamp, "a"*32)
            self.assertEqual(title, f"Riproduzione 2026-{month:02}-05 {hour}:04:09")
            self.assertEqual(filename, f"Riproduzione_2026-{month:02}-05_{hour}-04-09_{'a'*32}.json")
            self.assertNotEqual(filename, recording_names(timestamp, "b"*32)[1])

    async def test_low_space_and_busy(self):
        with patch.object(self.rec, "free_space", return_value=False):
            self.rec.start(self.session)
            await self.rec.task
        self.assertEqual((await self.socket.until("capture_status"))["capture_phase"], "error")
        self.rec.available = lambda: False
        self.rec.start(self.session)
        self.assertEqual((await self.socket.until("capture_status"))["capture_phase"], "error")
        self.assertEqual(list(self.root.iterdir()), [])
