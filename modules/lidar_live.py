"""Single COIN-D6 serial reader for passive browser views and recording."""
from collections import deque
from contextlib import contextmanager
import os
import threading
import time

from modules.lidar_coin_d6 import BAUD_RATE, DEFAULT_PORT, CoinD6Decoder


def open_sensor():
    import serial
    return serial.Serial(os.environ.get("ROVER_LIDAR_PORT", DEFAULT_PORT),
                         BAUD_RATE, timeout=0.1, exclusive=True)


class LidarFeed:
    # Browser polling renews the lease. A recorder keeps the sensor open independently.
    def __init__(self, opener=open_sensor):
        self.open_sensor = opener
        self.condition = threading.Condition()
        self.reader = None
        self.subscriber = None
        self.until = 0
        self.retry_at = 0
        self.closed = False
        self.error = None
        self.recent = deque(maxlen=128)
        self.sequence = 0

    def _ensure_reader(self):
        if self.closed:
            raise OSError("Servizio in chiusura")
        if self.reader is None:
            self.error = None
            self.recent.clear()
            self.reader = threading.Thread(target=self._read, name="COIN-D6", daemon=True)
            self.reader.start()

    def snapshot(self):
        with self.condition:
            now = time.monotonic()
            self.until = now + 2
            if now >= self.retry_at and not self.closed:
                self._ensure_reader()
            packets = list(self.recent)
            error = self.error
        age = round((now - packets[-1][1])*1000) if packets else None
        # Latest sample per angular bin. Never reuse returns older than 150 ms.
        rays = {}
        for _, at, _, samples in packets:
            if now - at <= 0.150:
                for a, distance, quality in samples:
                    rays[round(a*2) % 720] = (round(a, 2), distance, quality, round((now-at)*1000))
        points = [p for p in rays.values() if p[1] > 80]
        return dict(error=error, age_ms=age, rays=len(rays), points=points)

    def raw_since(self, cursor):
        """Independent cursor for replay. Keep zero returns and repeated timestamps."""
        with self.condition:
            now = time.monotonic()
            self.until = now + 2
            if not self.closed and now >= self.retry_at:
                self._ensure_reader()
            packets = []
            for packet in reversed(self.recent):
                if packet[0] <= cursor:
                    break
                packets.append(packet)
            return self.sequence, packets[::-1], self.error

    @contextmanager
    def packets(self, stop):
        queue = deque()
        with self.condition:
            if self.subscriber is not None:
                raise OSError("Registrazione LiDAR già attiva")
            self._ensure_reader()
            self.subscriber = queue

        def receive():
            while not stop.is_set():
                with self.condition:
                    if not queue:
                        self.condition.wait(0.1)
                        continue
                    item = queue.popleft()
                if isinstance(item, Exception):
                    raise item
                yield item

        try:
            yield receive()
        finally:
            with self.condition:
                if self.subscriber is queue:
                    self.subscriber = None

    def _publish(self, timestamp, samples):
        with self.condition:
            self.sequence += 1
            self.recent.append((self.sequence, time.monotonic(), timestamp, samples))
            if self.subscriber is not None:
                if len(self.subscriber) >= 1024:
                    self.subscriber.append(OSError("Scrittura LiDAR troppo lenta"))
                    self.subscriber = None
                else:
                    self.subscriber.append((timestamp, samples))
                self.condition.notify_all()

    def _wanted(self):
        return not self.closed and (self.subscriber is not None or time.monotonic() < self.until)

    def _read(self):
        error = None
        try:
            with self.open_sensor() as sensor:
                sensor.reset_input_buffer()
                decoder = CoinD6Decoder()
                last = time.monotonic()
                while True:
                    with self.condition:
                        if not self._wanted():
                            break
                    data = sensor.read(min(sensor.in_waiting, 4096) or 64)
                    timestamp = time.time()
                    for _, samples in decoder.feed(data):
                        self._publish(timestamp, samples)
                        last = time.monotonic()
                    if time.monotonic()-last > 3:
                        raise TimeoutError("Nessun pacchetto LiDAR da 3 s")
        except ImportError:
            error = "pySerial non disponibile sul Raspberry"
        except TimeoutError:
            error = "Nessun pacchetto LiDAR da 3 s"
        except Exception as exc:
            error = f"LiDAR non disponibile ({getattr(exc, 'strerror', None) or type(exc).__name__})"
        finally:
            with self.condition:
                self.reader = None
                self.recent.clear()
                self.error = error
                if error or self.closed:
                    self.retry_at = time.monotonic()+2
                    if self.subscriber is not None:
                        self.subscriber.append(OSError(error or "Servizio in chiusura"))
                        self.subscriber = None
                        self.condition.notify_all()
                elif self._wanted():
                    # A new client arrived during serial close.
                    self._ensure_reader()

    def close(self):
        with self.condition:
            self.closed = True
            reader = self.reader
        if reader:
            reader.join(timeout=1)


lidar = LidarFeed()
