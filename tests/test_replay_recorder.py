import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from modules.filare_recording import FilareRecording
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

    async def begin(self, armed):
        self.task = asyncio.create_task(self.replay.run(self.session, FakeFollower(), 30, record_trace=True))
        self.addAsyncCleanup(self.cleanup_run)
        await self.socket.until("ready")
        self.replay.set_capture(self.session, armed)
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
