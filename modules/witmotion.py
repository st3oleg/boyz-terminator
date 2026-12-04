"""Read the WT9011DCL attitude notifications over Bluetooth LE."""

import asyncio
import logging
import math
import os
import struct
import threading
import time

ADDRESS = "FC:5B:C2:31:D2:6D"
NOTIFY_UUIDS = (
    "0000ffe4-0000-1000-8000-00805f9a34fb",
    "0000ffe4-0000-1000-8000-00805f9b34fb",
)
MAX_AGE_S = 0.5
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
            from bleak import BleakClient
        except ImportError:
            logging.error("Per il WT9011DCL installare Bleak nel Python del Rover")
            return
        while not self._stop.is_set():
            try:
                async with BleakClient(self.address, timeout=10) as client:
                    characteristic = next((uuid for uuid in NOTIFY_UUIDS
                                           if client.services.get_characteristic(uuid)), None)
                    if characteristic is None:
                        raise ValueError("Caratteristica BLE di notifica FFE4 assente")
                    await client.start_notify(characteristic, self._notify)
                    connected_at = time.monotonic()
                    while client.is_connected and not self._stop.is_set():
                        with self._lock:
                            last_packet = self._sample[2] if self._sample else connected_at
                        if time.monotonic() - last_packet > 3:
                            raise TimeoutError("Flusso BLE interrotto")
                        await asyncio.sleep(0.1)
            except Exception as exc:
                logging.warning("WT9011DCL %s: %s", self.address, exc)
            finally:
                self._clear()
            for _ in range(10):
                if self._stop.is_set():
                    break
                await asyncio.sleep(0.1)

    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=lambda: asyncio.run(self._read()), daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._clear()


if __name__ == "__main__":
    reader = WitMotionReader()
    reader.start()
    try:
        while True:
            print(reader.get_data(), flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        reader.stop()
