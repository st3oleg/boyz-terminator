import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path

from modules.lidar_coin_d6 import BAUD_RATE, DEFAULT_PORT, CoinD6Decoder


CAMERA_STREAMS = {
    "usb1": "http://127.0.0.1:8081/stream",
    "usb2": "http://127.0.0.1:8082/stream",
    "csi": "http://127.0.0.1:8080/camera/csi/stream",
}
ARTIFACTS = {"video": ("video.mkv", "video/x-matroska"), "lidar": ("lidar.jsonl", "application/x-ndjson")}


def artifact_path(missions_dir, capture, kind):
    if not isinstance(capture, dict) or kind not in ARTIFACTS:
        raise ValueError("Allegato non disponibile")
    session_id = capture.get("id")
    stream = capture.get(kind)
    if (not isinstance(session_id, str) or not re.fullmatch(r"[a-f0-9]{32}", session_id)
            or not isinstance(stream, dict) or stream.get("saved") is not True):
        raise ValueError("Allegato non disponibile")
    root = Path(missions_dir).resolve() / "media"
    path = root / session_id / ARTIFACTS[kind][0]
    if path.resolve() != path or not path.is_file():
        raise ValueError("Allegato non disponibile")
    return path


class FilareRecording:
    def __init__(self, missions_dir, session_id, camera, camera_available):
        self.started_at = time.time()
        self.ended_at = None
        self.session_id = session_id
        self.camera = camera
        self.directory = Path(missions_dir) / "media" / session_id
        self.stop_event = threading.Event()
        self.video_stop = asyncio.Event()
        self.video_frames = 0
        self.video_saved = False
        self.video_error = None if camera_available else "Camera selezionata non disponibile"
        self.lidar_packets = 0
        self.lidar_saved = False
        self.lidar_error = None
        self.tasks = []

    def start(self):
        self.tasks.append(asyncio.create_task(asyncio.to_thread(self._record_lidar)))
        if self.video_error is None:
            self.tasks.append(asyncio.create_task(self._record_video()))

    async def finish(self):
        if self.ended_at is None:
            self.ended_at = time.time()
            self.stop_event.set()
            self.video_stop.set()
        await asyncio.gather(*(asyncio.shield(task) for task in self.tasks))
        return {
            "id": self.session_id,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "clock": "raspberry_pi_unix",
            "video": {
                "camera": self.camera, "saved": self.video_saved, "error": self.video_error,
                "time_origin": self.started_at, "frames": self.video_frames,
            },
            "lidar": {
                "saved": self.lidar_saved, "error": self.lidar_error, "packets": self.lidar_packets,
                "sample_fields": ["angle_deg_rover", "distance_mm", "confidence"],
            },
        }

    def status(self):
        return {
            "camera": self.camera,
            "video_frames": self.video_frames, "video_error": self.video_error,
            "lidar_packets": self.lidar_packets, "lidar_error": self.lidar_error,
        }

    async def _read_video_progress(self, pipe):
        async for line in pipe:
            key, _, value = line.partition(b"=")
            if key == b"frame" and value.strip().isdigit():
                self.video_frames = int(value)

    async def _record_video(self):
        destination = self.directory / ARTIFACTS["video"][0]
        temporary = destination.with_suffix(".part")
        try:
            await asyncio.to_thread(self.directory.mkdir, parents=True, exist_ok=True)
            # Keep MJPEG frames unchanged. Matroska PTS are relative to the session clock.
            process = await asyncio.create_subprocess_exec(
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats",
                "-copyts", "-rw_timeout", "3000000", "-use_wallclock_as_timestamps", "1",
                "-itsoffset", f"{-self.started_at:.6f}", "-f", "mpjpeg",
                "-probesize", "32", "-analyzeduration", "1", "-i", CAMERA_STREAMS[self.camera],
                "-map", "0:v:0", "-c:v", "copy", "-avoid_negative_ts", "disabled",
                "-f", "matroska", str(temporary),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except FileNotFoundError:
            self.video_error = "FFmpeg non disponibile sul Raspberry"
            return
        except OSError as exc:
            self.video_error = f"Avvio video non riuscito ({exc.strerror or type(exc).__name__})"
            return

        progress = asyncio.create_task(self._read_video_progress(process.stdout))
        exited = asyncio.create_task(process.wait())
        stop = asyncio.create_task(self.video_stop.wait())
        try:
            await asyncio.wait((exited, stop), return_when=asyncio.FIRST_COMPLETED)
            if process.returncode is None and self.video_stop.is_set():
                try:
                    process.stdin.write(b"q\n")
                    await process.stdin.drain()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                try:
                    await asyncio.wait_for(asyncio.shield(exited), timeout=5)
                except TimeoutError:
                    self.video_error = "Chiusura video scaduta"
            if process.returncode != 0 or not self.video_stop.is_set():
                self.video_error = self.video_error or "Flusso video interrotto"
        finally:
            stop.cancel()
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            await asyncio.gather(exited, progress, stop, return_exceptions=True)

        try:
            if self.video_frames and temporary.stat().st_size:
                await asyncio.to_thread(temporary.replace, destination)
                self.video_saved = True
            else:
                self.video_error = self.video_error or "Nessun fotogramma ricevuto"
                await asyncio.to_thread(temporary.unlink, missing_ok=True)
        except OSError as exc:
            self.video_error = f"Salvataggio video non riuscito ({exc.strerror or type(exc).__name__})"

    def _record_lidar(self):
        try:
            import serial
        except ImportError:
            self.lidar_error = "pySerial non disponibile sul Raspberry"
            return

        destination = self.directory / ARTIFACTS["lidar"][0]
        temporary = destination.with_suffix(".part")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            port = os.environ.get("ROVER_LIDAR_PORT", DEFAULT_PORT)
            with serial.Serial(port, BAUD_RATE, timeout=0.1, exclusive=True) as sensor, \
                    temporary.open("x", encoding="utf-8") as stream:
                sensor.reset_input_buffer()
                decoder = CoinD6Decoder()
                last_packet = time.monotonic()
                while not self.stop_event.is_set():
                    data = sensor.read(min(sensor.in_waiting, 4096) or 64)
                    timestamp = time.time()
                    if self.stop_event.is_set():
                        break
                    for _, samples in decoder.feed(data):
                        compact = [(round(angle, 4), distance, confidence) for angle, distance, confidence in samples]
                        stream.write(json.dumps({"timestamp": timestamp, "samples": compact},
                                                separators=(",", ":")) + "\n")
                        self.lidar_packets += 1
                        last_packet = time.monotonic()
                    if time.monotonic() - last_packet > 3:
                        self.lidar_error = "Nessun dato dal LiDAR negli ultimi 3 secondi"
                        break
        except (OSError, ValueError) as exc:
            detail = getattr(exc, "strerror", None) or type(exc).__name__
            self.lidar_error = f"Acquisizione LiDAR interrotta ({detail})"

        try:
            if self.lidar_packets:
                temporary.replace(destination)
                self.lidar_saved = True
            else:
                self.lidar_error = self.lidar_error or "Nessun dato ricevuto dal LiDAR"
                temporary.unlink(missing_ok=True)
        except OSError as exc:
            self.lidar_error = f"Salvataggio LiDAR non riuscito ({exc.strerror or type(exc).__name__})"
