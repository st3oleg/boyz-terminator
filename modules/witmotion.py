"""Read the WT9011DCL attitude notifications over Bluetooth LE."""

import asyncio
import logging
import math
import os
import struct
import threading
import time
from contextlib import suppress

ADDRESS = "FC:5B:C2:31:D2:6D"
NOTIFY_UUIDS = (
    "0000ffe4-0000-1000-8000-00805f9a34fb",
    "0000ffe4-0000-1000-8000-00805f9b34fb",
)
MAX_AGE_S = 0.5
SCAN_TIMEOUT_S = 12
CONNECT_TIMEOUT_S = 30
NOTIFY_TIMEOUT_S = 5
STREAM_TIMEOUT_S = 3
SOURCE = "WT9011DCL"


def decode_angles(packet):
    if len(packet) != 20 or packet[:2] != b"\x55\x61":
        return None
    return tuple(value * 180 / 32768 for value in struct.unpack_from("<hhh", packet, 14))


def compass_heading(data, now):
    heading = data.get("heading_deg")
    stamp = data.get("last_update", 0)
    if (data.get("source") == SOURCE and isinstance(heading, (int, float))
            and 0 <= heading < 360 and 0 <= now - stamp <= MAX_AGE_S):
        return heading
    return None


class WitMotionReader:
    def __init__(self):
        self.address = os.environ.get("WITMOTION_BLE_ADDRESS", ADDRESS)
        try:
            self.sign = int(os.environ.get("WITMOTION_HEADING_SIGN", "0"))
            self.offset = float(os.environ.get("WITMOTION_HEADING_OFFSET_DEG", "nan"))
        except ValueError:
            self.sign, self.offset = 0, math.nan
        self.calibrated = self.sign in (-1, 1) and math.isfinite(self.offset)
        self._sample = None
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _notify(self, _, packet):
        angles = decode_angles(packet)
        if angles is not None:
            with self._lock:
                if self._stop.is_set():
                    return
                self._sample = (angles, time.time(), time.monotonic())

    def _clear(self):
        with self._lock:
            self._sample = None

    def get_data(self):
        with self._lock:
            sample = self._sample
        data = dict(source=SOURCE, roll=None, pitch=None, yaw=None, heading_deg=None, last_update=0)
        if sample is not None and time.monotonic() - sample[2] <= MAX_AGE_S:
            (roll, pitch, yaw), stamp, _ = sample
            data.update(roll=roll, pitch=pitch, yaw=yaw, last_update=stamp)
            if self.calibrated:
                data["heading_deg"] = (self.sign * yaw + self.offset) % 360
        return data

    async def _read(self):
        try:
            from bleak import BleakClient, BleakScanner
        except ImportError:
            logging.error("Per il WT9011DCL installare Bleak nel Python del Rover")
            return
        while not self._stop.is_set():
            phase = "scansione BLE"
            try:
                logging.info("%s %s: ricerca del sensore", SOURCE, self.address)
                device = await BleakScanner.find_device_by_address(self.address, timeout=SCAN_TIMEOUT_S)
                if device is None:
                    raise TimeoutError("sensore non rilevato")
                phase = "connessione BLE"
                logging.info("%s %s: rilevato, connessione in corso", SOURCE, self.address)
                async with BleakClient(device, timeout=CONNECT_TIMEOUT_S) as client:
                    phase = "attivazione notifiche FFE4"
                    characteristic = next((uuid for uuid in NOTIFY_UUIDS
                                           if client.services.get_characteristic(uuid)), None)
                    if characteristic is None:
                        raise ValueError("caratteristica assente")
                    await asyncio.wait_for(client.start_notify(characteristic, self._notify), NOTIFY_TIMEOUT_S)
                    connected_at = time.monotonic()
                    phase = "attesa del primo pacchetto angolare"
                    while client.is_connected and not self._stop.is_set():
                        with self._lock:
                            sample = self._sample
                        if sample is not None and phase != "ricezione angoli":
                            phase = "ricezione angoli"
                            logging.info("%s %s: primo pacchetto angolare ricevuto", SOURCE, self.address)
                        if time.monotonic() - (sample[2] if sample else connected_at) > STREAM_TIMEOUT_S:
                            raise TimeoutError("nessun pacchetto angolare valido negli ultimi 3 s")
                        await asyncio.sleep(0.1)
                    if not self._stop.is_set():
                        raise ConnectionError("sensore disconnesso")
            except Exception as exc:
                logging.warning("%s %s durante %s: %r. Nuovo tentativo tra 1 s.",
                                SOURCE, self.address, phase, exc)
            finally:
                self._clear()
            if not self._stop.is_set():
                await asyncio.sleep(1)

    async def _run(self):
        task = asyncio.create_task(self._read())
        try:
            while not self._stop.is_set() and not task.done():
                await asyncio.sleep(0.1)
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=lambda: asyncio.run(self._run()), daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        self._clear()
        if self._thread:
            self._thread.join(timeout=2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    reader = WitMotionReader()
    print(f"Test WT9011DCL via BLE ({reader.address}, Ctrl+C per uscire)", flush=True)
    reader.start()
    try:
        while True:
            print(reader.get_data(), flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        reader.stop()
