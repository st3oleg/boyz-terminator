import asyncio
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from modules.witmotion import CONNECT_TIMEOUT_S, NOTIFY_UUIDS, WitMotionReader, compass_heading, decode_angles


class WitMotionWT9011DCLTest(unittest.TestCase):
    def test_wt9011dcl_attitude_and_heading_wrap(self):
        packet = struct.pack("<BB9h", 0x55, 0x61, 0, 0, 2048, 0, 0, 0, 4096, -4096, -16384)
        self.assertEqual(decode_angles(packet), (22.5, -22.5, -90))
        with patch.dict("os.environ", WITMOTION_HEADING_SIGN="1", WITMOTION_HEADING_OFFSET_DEG="10"):
            reader = WitMotionReader()
        reader._notify(None, packet)
        sample = reader.get_data()
        self.assertEqual(compass_heading(sample, sample["last_update"]), 280)
        self.assertIsNone(compass_heading(sample, sample["last_update"] + 0.6))
        self.assertIsNone(compass_heading({**sample, "source": "WT6061"}, sample["last_update"]))
        reader._clear()
        self.assertIsNone(reader.get_data()["heading_deg"])

    def test_wt9011dcl_rejects_register_response_and_truncated_packet(self):
        self.assertIsNone(decode_angles(bytes.fromhex("5571") + bytes(18)))
        self.assertIsNone(decode_angles(bytes.fromhex("5561") + bytes(17)))


class WitMotionWT9011DCLConnectionTest(unittest.IsolatedAsyncioTestCase):
    async def test_wt9011dcl_retries_connection_timeout_and_reads_angles(self):
        reader = WitMotionReader()
        device = object()
        scan = AsyncMock(return_value=device)
        failed_client = MagicMock()
        failed_client.__aenter__.side_effect = TimeoutError()
        connected_client = MagicMock()
        connected_client.__aenter__.return_value = connected_client
        connected_client.services.get_characteristic.side_effect = lambda uuid: uuid if uuid == NOTIFY_UUIDS[1] else None
        sample = {}

        async def send_notification(_uuid, callback):
            callback(None, struct.pack("<BB9h", 0x55, 0x61, 0, 0, 0, 0, 0, 0, 0, 0, 16384))
            sample.update(reader.get_data())
            reader._stop.set()

        connected_client.start_notify = AsyncMock(side_effect=send_notification)
        client = MagicMock(side_effect=[failed_client, connected_client])
        bleak = SimpleNamespace(BleakClient=client, BleakScanner=SimpleNamespace(find_device_by_address=scan))
        with patch.dict("sys.modules", bleak=bleak), self.assertLogs(level="WARNING") as logs:
            await asyncio.wait_for(reader._read(), timeout=3)

        self.assertIn("connessione BLE: TimeoutError()", logs.output[0])
        self.assertEqual(scan.await_count, 2)
        client.assert_called_with(device, timeout=CONNECT_TIMEOUT_S)
        connected_client.start_notify.assert_awaited_once_with(NOTIFY_UUIDS[1], reader._notify)
        self.assertEqual(sample["yaw"], 90)
        self.assertIsNone(reader.get_data()["yaw"])

    async def test_wt9011dcl_stop_cancels_pending_scan(self):
        reader = WitMotionReader()
        scan_started = asyncio.Event()

        async def scan(*_args, **_kwargs):
            scan_started.set()
            await asyncio.Future()

        scanner = AsyncMock(side_effect=scan)
        bleak = SimpleNamespace(BleakClient=MagicMock(), BleakScanner=SimpleNamespace(find_device_by_address=scanner))
        with patch.dict("sys.modules", bleak=bleak):
            task = asyncio.create_task(reader._run())
            await asyncio.wait_for(scan_started.wait(), timeout=1)
            reader.stop()
            await asyncio.wait_for(task, timeout=1)
        scanner.assert_awaited_once()
        bleak.BleakClient.assert_not_called()
