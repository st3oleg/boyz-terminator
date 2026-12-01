import asyncio
import json
import math
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from modules.follow_route import GEOFENCE, HOLD_TIMEOUT_S, RouteStop
from modules.pure_pursuit import EARTH_RADIUS_M
from modules.web_replay import ReplaySession, WebReplay, build_follower


ROOT = Path(__file__).resolve().parents[1]


class FakeSocket:
    closed = False

    def __init__(self):
        self.messages = asyncio.Queue()

    async def send_json(self, message):
        self.messages.put_nowait(message)

    async def until(self, state):
        while True:
            message = await asyncio.wait_for(self.messages.get(), timeout=2)
            if message["state"] == state:
                return message


class FakeFollower:
    route = mission_route = None
    approaching = False
    run_seconds = 30

    def __init__(self):
        self.approach_reference = (None, {"fix_timestamp": time.time()})

    def align(self, *_):
        pass

    def reference_pose_delta(self, *_):
        return 0, 0

    def step(self, gps, *_):
        if gps["rtk_status"] != "FIX":
            raise RouteStop("RTK FIX assente")
        return (10, 10), {}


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
        self.task = asyncio.create_task(self.replay.run(self.session, FakeFollower(), 30))

    async def asyncTearDown(self):
        self.replay.stop("Fine test")
        await asyncio.wait_for(self.task, timeout=2)

    def snapshot(self):
        now = time.time()
        return ({"rtk_status": self.fix, "last_update": now}, {"last_update": now},
                {"connected": True, "age_seconds": 0.1}, now)

    async def hold(self):
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic())
        await self.socket.until("running")
        self.assertEqual(await asyncio.wait_for(self.commands.get(), 1), (10, 10))

    async def test_stale_presence_never_starts_and_stop_releases_ownership(self):
        await self.socket.until("ready")
        pulse = await self.socket.until("presence")
        self.session.accept_hold(pulse["challenge"], time.monotonic() + HOLD_TIMEOUT_S)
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
        self.assertEqual(self.commands.get_nowait(), (0, 0))

    async def test_connection_closed_neutralizes_motion(self):
        await self.hold()
        self.socket.closed = True
        await asyncio.wait_for(self.task, 1)
        self.assertEqual(self.commands.get_nowait(), (0, 0))
        self.assertIsNone(self.replay.owner)


class ReplayFenceTest(unittest.TestCase):
    def test_selected_fence_cannot_replace_onboard_perimeter(self):
        path = ROOT / "Geofencing" / GEOFENCE
        other = json.loads(path.read_text(encoding="utf-8-sig"))
        other["geometry"]["coordinates"][0][1][0] += 0.00001
        with self.assertRaisesRegex(ValueError, "geofence selezionato"):
            build_follower({"mission": {"points": []}, "entry_radius_m": 3, "geofence": other},
                           None, ROOT / "profilo_guida.json", path)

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
                replay.confirm_stopped_pose([(0, 0)], moving, FakeSocket()).send(None)
        self.assertEqual(done.exception.value["fix_timestamp"], 102)
        self.assertGreater(done.exception.value["lon"], moving["lon"])
