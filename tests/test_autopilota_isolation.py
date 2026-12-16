"""Esegue il gestore WS e il watchdog con tempo virtuale, senza importare i GPIO."""
import ast
import asyncio
import json
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock

from modules.motor_ramp import TeleopMotorRamp
from modules.gcs_presence import GCS_PROTOCOL


class Isolation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)  # 30 000 tick virtuali
        self.now = 0
        self.queue = asyncio.Queue()
        self.tick = asyncio.Queue()
        self.ws_protocol = None
        self.prepare = AsyncMock()
        self.send_json = AsyncMock()
        self.motors = Mock()
        self.env = dict(
            asyncio=SimpleNamespace(gather=asyncio.gather, sleep=self.sleep),
            json=json, time=SimpleNamespace(monotonic=lambda: self.now,
                                            time=time.time, perf_counter_ns=time.perf_counter_ns),
            web=SimpleNamespace(WebSocketResponse=lambda **kwargs: self,
                                WSMsgType=SimpleNamespace(TEXT=1)),
            GCS_PROTOCOL=GCS_PROTOCOL, ws_clients=set(), CSI_CAMERA_ENABLED=False,
            teleop_owner=None, teleop_ramp=TeleopMotorRamp(), motors=self.motors,
            web_replay=SimpleNamespace(owns_motors=False, owner=None, invalidate_heading=Mock(),
                                       stop=Mock(return_value=False)),
            pwr_sx=0, pwr_dx=0, driver_pwr_sx=0, driver_pwr_dx=0, motor_trim_pct=0,
            is_dry_run=False, _record_motor_event=Mock(),
        )
        names = {"ws_handler", "watchdog_task", "stop_all_motors", "teleop_watchdog_stop",
                 "apply_motor_speeds", "_trimmed_motor_outputs", "_clamp_motor_pct",
                 "step_up", "step_down"}
        constants = {"VIDEO_DRIVE_PROTOCOL", "WEBRTC_DRIVE_PROTOCOL", "VIDEO_DRIVE_PROTOCOLS",
                     "START_PCT", "STEP_PCT", "WATCHDOG_TIMEOUT"}
        path = Path(__file__).resolve().parents[1] / "telemetry_server.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        tree.body = [n for n in tree.body if getattr(n, "name", None) in names or
                     (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in constants)]
        exec(compile(tree, str(path), "exec"), self.env)
        self.control = asyncio.create_task(self.env["ws_handler"](None))
        self.watchdog = asyncio.create_task(self.env["watchdog_task"]())

    async def asyncTearDown(self):
        for task in (self.control, self.watchdog):
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def __aiter__(self):
        while (item := await self.queue.get()) is not None:
            yield SimpleNamespace(type=1, data=json.dumps(item))

    async def sleep(self, duration):
        await self.tick.get()

    async def advance(self, seconds, message=None):
        self.now += seconds
        if message:
            self.queue.put_nowait(message)
            await asyncio.sleep(0)
        self.tick.put_nowait(True)
        await asyncio.sleep(0)

    async def cruise(self):
        for _ in range(4):
            await self.advance(.1, {"type": "motor_step", "cmd": "w"})
        await self.advance(.7, {"type": "heartbeat"})
        self.motors.set_motors.assert_called_with(50, 50)
        self.motors.reset_mock()

    async def test_cruise_and_stop(self):
        await self.cruise()
        # 600 secondi, con pause del loop e heartbeat occasionalmente persi.
        for i in range(30000):
            if i % 1000 in range(1, 21):
                self.now += .02
                continue
            heartbeat = i % 40 == 0 and i % 400 != 0
            await self.advance(.02, {"type": "heartbeat"} if heartbeat else None)
        self.assertEqual(self.motors.mock_calls, [])
        self.assertEqual(self.env["teleop_ramp"].base_output, (50, 50))
        await self.advance(0, {"type": "stop"})
        self.motors.stop.assert_called_once()
        self.assertIsNone(self.env["teleop_owner"])

    async def test_link_loss_requires_new_command(self):
        await self.cruise()
        await self.advance(2.61)
        self.motors.stop.assert_called_once()
        await self.advance(.1, {"type": "heartbeat"})
        self.motors.set_motors.assert_not_called()
        self.assertIsNone(self.env["teleop_owner"])

    async def test_disconnect(self):
        await self.cruise()
        self.queue.put_nowait(None)
        await self.control
        self.motors.stop.assert_called_once()
