#!/usr/bin/env python3
"""
Modulo Lettura GPS RTK - Terminator Rover
Interfaccia seriale: /dev/ttyS0
Supporta parsing NMEA GGA/RMC con rilevamento stato RTK e coordinate decimali.
"""

from collections import deque
import threading
import time
import serial

FIX_TIMEOUT_SECONDS = 3.0


class GPSReader:
    def __init__(self, port="/dev/ttyS0", baudrate=115200, timeout=1.0, *, on_nmea=None):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.on_nmea = on_nmea
        self.running = False
        self.thread = None
        self.ser = None

        self.lock = threading.Lock()
        self.serial_write_lock = threading.Lock()
        self._scatter_samples = deque(maxlen=900)
        self._scatter_sequence = 0
        self._scatter_second = None
        self.data = {
            "lat": 0.0,
            "lon": 0.0,
            "alt": 0.0,
            "satellites": 0,
            "rtk_status": "NO FIX",
            "speed_kmh": 0.0,
            "heading": 0.0,
            "course_update": 0.0,
            "last_update": 0.0
        }

    def _convert_nmea_coord(self, raw_val: str, direction: str) -> float:
        if not raw_val or len(raw_val) < 4:
            return 0.0
        try:
            dot = raw_val.find('.')
            if dot == -1:
                return 0.0
            deg_digits = dot - 2
            deg = float(raw_val[:deg_digits])
            minutes = float(raw_val[deg_digits:])
            coord = deg + (minutes / 60.0)
            if direction in ('S', 'W'):
                coord = -coord
            return round(coord, 7)
        except Exception:
            return 0.0

    def _parse_gga(self, line: str):
        parts = line.split(',')
        if len(parts) >= 10:
            lat = self._convert_nmea_coord(parts[2], parts[3])
            lon = self._convert_nmea_coord(parts[4], parts[5])
            quality = parts[6]
            sats = int(parts[7]) if parts[7].isdigit() else 0
            alt = float(parts[9]) if parts[9] else 0.0

            rtk_map = {
                "4": "FIX",
                "5": "FLOAT",
                "1": "SINGLE",
                "2": "DGPS"
            }
            rtk_status = rtk_map.get(quality, "NO FIX")

            with self.lock:
                if lat != 0.0 and lon != 0.0:
                    self.data["lat"] = lat
                    self.data["lon"] = lon
                self.data["alt"] = round(alt, 2)
                self.data["satellites"] = sats
                self.data["rtk_status"] = rtk_status
                timestamp = time.time()
                self.data["last_update"] = timestamp
                # GGA UTC identifies the fix epoch even when serial delivery jitters.
                fix_second = parts[1].split(".", 1)[0]
                if (
                    rtk_status != "NO FIX" and lat != 0.0 and lon != 0.0
                    and abs(lat) <= 90 and abs(lon) <= 180
                    and len(fix_second) == 6 and fix_second.isascii() and fix_second.isdigit()
                    and fix_second != self._scatter_second
                ):
                    self._scatter_second = fix_second
                    self._scatter_sequence += 1
                    self._scatter_samples.append((
                        self._scatter_sequence, time.monotonic(), timestamp, lat, lon, rtk_status
                    ))

    def _parse_rmc(self, line: str):
        parts = line.split(',')
        if len(parts) >= 9 and parts[2] == 'A':
            speed_knots = float(parts[7]) if parts[7] else 0.0
            with self.lock:
                self.data["speed_kmh"] = round(speed_knots * 1.852, 2)
                if parts[8]:
                    self.data["heading"] = round(float(parts[8]), 1)
                    self.data["course_update"] = time.time()

    def _worker(self):
        while self.running:
            try:
                if not self.ser or not self.ser.is_open:
                    with self.serial_write_lock:
                        if not self.ser or not self.ser.is_open:
                            self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)

                raw_bytes = self.ser.readline()
                if not raw_bytes:
                    continue

                line = raw_bytes.decode('ascii', errors='replace').strip()
                if self.on_nmea is not None:
                    self.on_nmea(line)
                if line.startswith(('$GNGGA', '$GPGGA')):
                    self._parse_gga(line)
                elif line.startswith(('$GNRMC', '$GPRMC')):
                    self._parse_rmc(line)

            except Exception:
                time.sleep(0.5)

    def start(self):
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._worker, daemon=True)
            self.thread.start()

    def stop(self):
        self.running = False
        with self.serial_write_lock:
            if self.ser:
                try:
                    self.ser.close()
                except Exception:
                    pass

    def write_rtcm(self, data: bytes) -> bool:
        """Write raw RTCM bytes through this reader's serial connection."""
        if not data:
            return True
        with self.serial_write_lock:
            try:
                if not self.ser or not self.ser.is_open:
                    return False
                return self.ser.write(data) == len(data)
            except (serial.SerialException, OSError):
                return False

    def scatter_samples(self, after=None):
        with self.lock:
            if after is None:
                rows = [self._scatter_samples[-1]] if self._scatter_samples else []
            else:
                rows = [row for row in self._scatter_samples if row[0] > after]
        now = time.monotonic()
        return [
            {"sequence": sequence, "age_seconds": max(0.0, now - received),
             "fix_timestamp": timestamp, "lat": lat, "lon": lon, "rtk_status": status}
            for sequence, received, timestamp, lat, lon, status in rows
        ]

    def get_data(self) -> dict:
        with self.lock:
            data = dict(self.data)
        # Non mantenere FIX/FLOAT/SINGLE visualizzati se il flusso GNSS si interrompe.
        if not data["last_update"] or time.time() - data["last_update"] > FIX_TIMEOUT_SECONDS:
            data["rtk_status"] = "NO FIX"
            data["satellites"] = 0
        return data


if __name__ == "__main__":
    print("Test lettura GPS da /dev/ttyS0 (Ctrl+C per uscire)...")
    reader = GPSReader()
    reader.start()
    try:
        while True:
            d = reader.get_data()
            print(f"\rRTK: {d['rtk_status']:<7} | SAT: {d['satellites']:2d} | LAT: {d['lat']:.7f} | LON: {d['lon']:.7f} | ALT: {d['alt']:.1f}m", end="")
            time.sleep(0.5)
    except KeyboardInterrupt:
        reader.stop()
        print("\nTest terminato.")
