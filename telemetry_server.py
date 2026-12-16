#!/usr/bin/env python3
"""
Telemetry & Control Server - Terminator Rover
- Hub centralizzato hardware: GPS (/dev/ttyS0), IMU (campioni del servizio WT9011DCL), Motori MDDS30 (GPIO 22/19)
- Streaming video USB su porte 8081/8082 e CSI su /camera/csi/stream
- Logica di trazione progressiva: START_PCT 20%, STEP_PCT 10%
- Watchdog della teleoperazione a 2.6 secondi per arresto motori
- Registrazione tracce GPS su /home/terminator/Documents/missions/
- Serve Mappa Live, i widget e l'ingresso alla Plancia HP
"""

import sys
import os
import glob
import math
from copy import copy
import hmac
import json
import logging
from uuid import uuid4
import asyncio
import time
from collections import deque
from contextlib import ExitStack
from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path
import subprocess
import shutil
import sqlite3
import socket
from urllib.parse import quote, urljoin, urlsplit
import aiohttp
from aiohttp import web

BASE_DIR = "/home/terminator/Documents"
STATIC_DIR = os.path.join(BASE_DIR, "static")
MISSIONS_DIR = os.environ.get("ROVER_MISSIONS_DIR") or os.path.join(BASE_DIR, "missions")
os.makedirs(MISSIONS_DIR, exist_ok=True)
GEOFENCING_DIR = os.path.join(BASE_DIR, "Geofencing")
os.makedirs(GEOFENCING_DIR, exist_ok=True)
sys.path.append(BASE_DIR)

from modules.gps import GPSReader
from modules.rtcm_client import RTCMClient
from modules.witmotion import WitMotionReader, compass_heading
from modules.hub_outbox import OutboxFull
from modules.hub_reporter import HubReporter
from modules.motor import MotorDriver
from modules.motor_ramp import TeleopMotorRamp
from modules.gcs_presence import GCS_PROTOCOL, GCS_PRESENCE_PERIOD_S, GCS_SEND_TIMEOUT_S, GcsPresence
from modules.mission_archive import mission_body, persist_mission, save_local_mission
from modules.filare_recording import ARTIFACTS, CAMERA_STREAMS, FilareRecording, artifact_path
from modules.route_replay import RouteReplay, load_mission, list_mission_history, _finite
from modules.follow_route import (ENTRY_RADII_M, STRAIGHT_ALIGNMENT_DEG, STRAIGHT_ENTRY_RADIUS_M,
                                  GEOFENCE, RouteStop, angle_delta, straight_approach)
from modules.pure_pursuit import latlon_to_local_xy
from modules.geofence_store import save_geofence, load_geofence, list_geofences, normalize_geofence
from modules.csi_camera import CSICamera
from modules.camera_presets import CAMERA_IMAGE_PRESETS, fit_control_to_range, current_control_value
from modules.video_jpeg import compact_jpeg
from modules.web_replay import PROTOCOL as REPLAY_PROTOCOL, WEB_ENTRY_RADIUS_M, WebReplay

# Inizializzazione Hardware
gps = GPSReader(port="/dev/ttyS0", baudrate=115200)
SCATTER_STREAM_ID = uuid4().hex
imu = WitMotionReader()
motors = None
video_processes = {}
VIDEO_TEST_PROTOCOL = "terminator-video-test-v1"
VIDEO_DRIVE_PROTOCOL = "terminator-video-drive-v1"
WEBRTC_DRIVE_PROTOCOL = "terminator-webrtc-drive-v1"
VIDEO_DRIVE_PROTOCOLS = (VIDEO_DRIVE_PROTOCOL, WEBRTC_DRIVE_PROTOCOL)
VIDEO_DRIVE_LIMIT = 40
VIDEO_DRIVE_HOLD_S = 0.8
VIDEO_SIZES = ("640x480", "1920x1080")
VIDEO_CAPTURE_FPS = (4, 15, 30)
VIDEO_COMPACT_AVAILABLE = find_spec("PIL") is not None
video_compression_lock = asyncio.Lock()
usb1_resolution = VIDEO_SIZES[0]
usb1_capture_fps = 30
usb1_configuring = False
video_drive_deadline = 0.0
usb_camera_devices = []
CSI_CAMERA_ENABLED = os.environ.get("CSI_CAMERA_ENABLED", "0").strip() == "1"
csi_camera = CSICamera() if CSI_CAMERA_ENABLED else None

BASE_TAILSCALE_HOST = os.environ.get("BASE_TAILSCALE_HOST", "").strip()
BASE_RTCM_PORT = int(os.environ.get("BASE_RTCM_PORT", "5000"))
BASE_API_URL = os.environ.get("BASE_API_URL", "").strip()
if not BASE_API_URL and BASE_TAILSCALE_HOST:
    BASE_API_URL = f"http://{BASE_TAILSCALE_HOST}:8080/api/rover"
BASE_API_TOKEN = os.environ.get("BASE_API_TOKEN", "").strip()
rtcm_client = RTCMClient(BASE_TAILSCALE_HOST, BASE_RTCM_PORT, gps.write_rtcm)
base_uplink_task_handle = None
base_state_task_handle = None
rtcm_task_handle = None
hub_reporter = None
hub_task_handle = None
pwm_trace_task_handle = None
pwm_trace = deque(maxlen=512)

# =========================================================================
# PARAMETRI E STATO TRAZIONE (LOGICA TEST_MOTORI.PY)
# =========================================================================
START_PCT = 20  # Primo gradino da fermo per vincere l'attrito (20%)
STEP_PCT  = 10  # Incremento/decremento a ogni pressione tasto (10%)
MOTOR_TRIM_LIMIT_PCT = 20
MOTOR_TRIM_CONFIG_PATH = os.environ.get(
    "MOTOR_TRIM_CONFIG_PATH", os.path.join(BASE_DIR, "motor_calibration.json")
)


def _clamp_motor_pct(value):
    return max(-100, min(100, int(round(float(value)))))


def _clamp_motor_trim(value):
    return max(-MOTOR_TRIM_LIMIT_PCT, min(MOTOR_TRIM_LIMIT_PCT, int(round(float(value)))))


def _load_motor_trim():
    try:
        trim = _clamp_motor_trim(os.environ.get("MOTOR_TRIM_PCT", "0"))
    except (TypeError, ValueError):
        trim = 0
    try:
        with open(MOTOR_TRIM_CONFIG_PATH, "r", encoding="utf-8") as config_file:
            config = json.load(config_file)
        trim = _clamp_motor_trim(config.get("differential_trim_pct", trim))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        pass
    return trim


def _save_motor_trim(trim_pct):
    config_dir = os.path.dirname(MOTOR_TRIM_CONFIG_PATH) or "."
    os.makedirs(config_dir, exist_ok=True)
    temp_path = f"{MOTOR_TRIM_CONFIG_PATH}.{os.getpid()}.tmp"
    with open(temp_path, "w", encoding="utf-8") as config_file:
        json.dump({
            "schema_version": 1,
            "differential_trim_pct": trim_pct,
            "sign": "positive boosts right and reduces left",
        }, config_file, indent=2)
        config_file.write("\n")
    os.replace(temp_path, MOTOR_TRIM_CONFIG_PATH)


def _trimmed_motor_outputs(left_pct, right_pct, trim_pct):
    """Apply relative bias; positive trim speeds up right to correct right drift."""
    left = _clamp_motor_pct(left_pct * (1.0 - trim_pct / 100.0))
    right = _clamp_motor_pct(right_pct * (1.0 + trim_pct / 100.0))
    return left, right


def _motor_us(pct):
    return int(1500 + _clamp_motor_pct(pct) * 5)


def _motor_diagnostics():
    return {
        "command_left_pct": pwr_sx,
        "command_right_pct": pwr_dx,
        "trim_pct": motor_trim_pct,
        "driver_left_pct": driver_pwr_sx,
        "driver_right_pct": driver_pwr_dx,
        "driver_left_us": _motor_us(driver_pwr_sx),
        "driver_right_us": _motor_us(driver_pwr_dx),
        "dry_run": is_dry_run,
    }


def _record_motor_event(event_type, command=None):
    if not is_recording:
        return
    recorded_events.append({
        "timestamp": time.time(),
        "event": event_type,
        "command": command,
        **_motor_diagnostics(),
    })

pwr_sx = 0
pwr_dx = 0
motor_trim_pct = _load_motor_trim()
driver_pwr_sx = 0
driver_pwr_dx = 0
last_motor_command = "startup"
last_motor_command_timestamp = time.time()
is_dry_run = False
last_heartbeat = time.monotonic()
WATCHDOG_TIMEOUT = 2.6
teleop_ramp = TeleopMotorRamp()
teleop_owner = None

# Stato Registrazione Filari GPS
is_recording = False
has_unsaved_record = False
record_save_in_progress = False
record_save_key = None
filare_capture = None
current_mission_name = "Filare_1"
recorded_points = []
recorded_events = []
last_recorded_fix_timestamp = 0.0

# La riproduzione e' per ora una diagnosi a motori fermi. Il controllo fisico
# richiede calibrazione e monitor ostacoli; nessun messaggio WS puo' abilitarlo.
replay_route = None
replay_mission = None
replay_preview = None

def base_position(lat, lon):
    if (
        type(lat) in (int, float) and type(lon) in (int, float)
        and -90 <= lat <= 90 and -180 <= lon <= 180
        and (lat != 0 or lon != 0)
    ):
        return {"lat": lat, "lon": lon, "available": True}
    return {"lat": None, "lon": None, "available": False}


# Coordinate manuali facoltative per le installazioni esistenti.
try:
    MANUAL_BASE_POSITION = base_position(float(os.environ["BASE_LAT"]), float(os.environ["BASE_LON"]))
except (KeyError, ValueError):
    MANUAL_BASE_POSITION = base_position(None, None)


ws_clients = set()


def calc_distance_m(lat1, lon1, lat2, lon2):
    """Calcola la distanza geodetica in metri tra due coordinate."""
    R = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def rileva_webcam_usb():
    """Trova i nodi video USB, escludendo duplicati e nodi metadata."""
    devices = []
    paths = sorted(glob.glob("/dev/v4l/by-id/*index0*"))
    for p in paths:
        reale = os.path.realpath(p)
        if os.path.exists(reale) and reale not in devices:
            devices.append(reale)

    # Fallback: solo nodi USB di acquisizione. La CSI espone anche nodi V4L2.
    if not devices:
        for path in sorted(glob.glob("/dev/v4l/by-path/*usb*index0*")):
            device = os.path.realpath(path)
            if os.path.exists(device) and device not in devices:
                devices.append(device)
    if not devices:
        for dev in sorted(glob.glob("/dev/video[0-9]*")):
            sysfs_device = os.path.realpath(
                f"/sys/class/video4linux/{os.path.basename(dev)}/device"
            )
            index_path = f"/sys/class/video4linux/{os.path.basename(dev)}/index"
            try:
                with open(index_path, encoding="ascii") as index_file:
                    is_capture_node = index_file.read().strip() == "0"
            except OSError:
                is_capture_node = False
            if is_capture_node and "/usb" in sysfs_device and os.path.exists(dev) and dev not in devices:
                devices.append(dev)
    return devices[:2]


async def handle_csi_snapshot(request):
    if csi_camera is None:
        return web.Response(text="Camera CSI disattivata", status=503)
    _, frame = csi_camera.latest()
    if frame is None:
        return web.Response(text="Camera CSI non disponibile", status=503)
    return web.Response(body=frame, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def handle_camera_view(request):
    if request.path == "/camera/csi" and csi_camera is None:
        return web.Response(text="Camera CSI disattivata", status=503)
    file_path = os.path.join(STATIC_DIR, "camera_view.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/camera_view.html non trovato!", status=404)


async def handle_camera_ping(request):
    return web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})


async def handle_csi_stream(request):
    if csi_camera is None:
        return web.Response(text="Camera CSI disattivata", status=503)
    if csi_camera.latest()[1] is None:
        return web.Response(text="Camera CSI non disponibile", status=503)
    response = web.StreamResponse(
        headers={
            "Content-Type": "multipart/x-mixed-replace; boundary=frame",
            "Cache-Control": "no-store",
        }
    )
    await response.prepare(request)
    last_sequence = -1
    last_frame_time = time.monotonic()
    try:
        while True:
            sequence, frame = csi_camera.latest()
            if frame is not None and sequence != last_sequence:
                last_sequence = sequence
                last_frame_time = time.monotonic()
                await response.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(frame)).encode("ascii") + b"\r\n\r\n" + frame + b"\r\n"
                )
            elif time.monotonic() - last_frame_time > 3:
                break
            await asyncio.sleep(0.07)
    except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
        pass
    return response


def apply_camera_image_preset(preset: str, devices=None) -> dict:
    """Apply an allow-listed V4L2 image preset to the selected USB cameras."""
    settings = CAMERA_IMAGE_PRESETS.get(preset)
    if not settings:
        return {"ok": False, "preset": preset, "detail": "Preset non valido."}

    camera_devices = list(usb_camera_devices if devices is None else devices)
    if not camera_devices:
        return {"ok": False, "preset": preset, "detail": "Nessuna webcam USB rilevata."}

    v4l2_ctl = shutil.which("v4l2-ctl")
    if not v4l2_ctl:
        return {"ok": False, "preset": preset, "detail": "v4l2-ctl non installato."}

    errors = []
    applied = 0
    applied_values = []
    camera_values = []
    for index, device in enumerate(camera_devices[:2], start=1):
        try:
            limits = subprocess.run(
                [v4l2_ctl, f"--device={device}", "--list-ctrls"],
                capture_output=True, text=True, timeout=4, check=False,
            )
            if limits.returncode != 0:
                errors.append(f"{device}: {(limits.stderr or limits.stdout).strip()}")
                continue
            exposure = fit_control_to_range(
                limits.stdout, "exposure_time_absolute", settings["exposure"]
            )
            gain = fit_control_to_range(limits.stdout, "gain", settings["gain"])
            controls = (
                "auto_exposure=1,"
                f"exposure_time_absolute={exposure},"
                f"gain={gain},backlight_compensation=0"
            )
            result = subprocess.run(
                [v4l2_ctl, f"--device={device}", f"--set-ctrl={controls}"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if result.returncode == 0:
                applied += 1
                try:
                    actual = subprocess.run(
                        [v4l2_ctl, f"--device={device}",
                         "--get-ctrl=exposure_time_absolute,gain"],
                        capture_output=True, text=True, timeout=4, check=False,
                    )
                    actual_exposure = current_control_value(actual.stdout, "exposure_time_absolute")
                    actual_gain = current_control_value(actual.stdout, "gain")
                except (OSError, subprocess.TimeoutExpired):
                    actual_exposure = actual_gain = None
                camera_values.append({"usb": index, "exposure_100us": actual_exposure, "gain": actual_gain,
                                      "requested_exposure_100us": exposure, "requested_gain": gain})
                if actual_exposure is not None and actual_gain is not None:
                    applied_values.append(f"USB {index}: exp {actual_exposure}, gain {actual_gain}")
                else:
                    applied_values.append(f"USB {index}: exp {exposure}, gain {gain} (lettura non disponibile)")
            else:
                errors.append(f"{device}: {(result.stderr or result.stdout).strip()}")
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{device}: {exc}")

    return {
        "ok": applied == min(2, len(camera_devices)),
        "preset": preset,
        "label": settings["label"],
        "applied": applied,
        "camera_values": camera_values,
        "detail": (
            "; ".join(errors) if errors else
            f"Preset {settings['label']} applicato a {applied} webcam: " + "; ".join(applied_values)
        ),
    }


# --- FUNZIONI DI SCALATA SIMMETRICHE (TEST_MOTORI.PY) ---

def step_up(val: int, start_pct: int = START_PCT) -> int:
    """Aumenta la percentuale verso +100% passando per i multipli di 10."""
    if val == 0:
        return start_pct
    elif val == -start_pct:
        return 0
    elif val < 0:
        return val + STEP_PCT
    else:
        return min(100, val + STEP_PCT)


def step_down(val: int, start_pct: int = START_PCT) -> int:
    """Diminuisce la percentuale verso -100% passando per i multipli di 10."""
    if val == 0:
        return -start_pct
    elif val == start_pct:
        return 0
    elif val > 0:
        return val - STEP_PCT
    else:
        return max(-100, val - STEP_PCT)


def apply_motor_speeds(sx: int, dx: int, *, trial_ramp=None):
    """Set the nominal target and ramp the trimmed base command."""
    global pwr_sx, pwr_dx
    pwr_sx = _clamp_motor_pct(sx)
    pwr_dx = _clamp_motor_pct(dx)
    target = _trimmed_motor_outputs(pwr_sx, pwr_dx, motor_trim_pct)
    teleop_ramp.retarget(target, time.monotonic(), trial=trial_ramp)


def stop_all_motors():
    """Arresto immediato e azzeramento al neutro (1500 us)."""
    global pwr_sx, pwr_dx, driver_pwr_sx, driver_pwr_dx, teleop_owner
    teleop_ramp.cancel()
    teleop_owner = None
    pwr_sx = 0
    pwr_dx = 0
    driver_pwr_sx = 0
    driver_pwr_dx = 0
    if motors:
        motors.stop()


def apply_replay_speeds(sx, dx, *, source="replay"):
    global pwr_sx, pwr_dx, driver_pwr_sx, driver_pwr_dx
    global last_motor_command, last_motor_command_timestamp
    if motors is None or is_dry_run:
        raise RouteStop("Trazione reale disabilitata")
    # The follower already applies the measured curves for each side.
    motors.set_motors(sx, dx)
    pwr_sx = driver_pwr_sx = sx
    pwr_dx = driver_pwr_dx = dx
    last_motor_command = source
    last_motor_command_timestamp = time.time()


def apply_replay_manual_speeds(sx, dx):
    left, right = _trimmed_motor_outputs(sx, dx, motor_trim_pct)
    apply_replay_speeds(max(-50, min(50, left)), max(-50, min(50, right)), source="replay_manual")


web_replay = WebReplay(
    lambda: (gps.get_data(), imu.get_data(), rtcm_client.snapshot(), time.time()),
    lambda: (driver_pwr_sx, driver_pwr_dx, motors is not None and not is_dry_run
             and not is_recording and not teleop_ramp.pending),
    apply_replay_speeds, stop_all_motors,
    use_compass=True,
    profile_path=os.path.join(BASE_DIR, "profilo_guida.json"),
    fence_path=os.path.join(GEOFENCING_DIR, GEOFENCE),
    manual_drive=apply_replay_manual_speeds,
    log_dir=os.environ.get("ROVER_REPLAY_LOG_DIR") or Path(MISSIONS_DIR).parent / "replay-runs",
)


# --- GESTIONE FILE E ROTTE HTTP ---

async def handle_health(request):
    return web.json_response({"status": "ready"}, headers={"Cache-Control": "no-store"})


async def handle_scatter_samples(request):
    cursor = request.query.get("after")
    if cursor is not None and (not cursor.isascii() or not cursor.isdecimal() or len(cursor) > 15):
        return web.json_response({"error": "invalid_cursor"}, status=400)
    same_stream = request.query.get("stream") == SCATTER_STREAM_ID
    after = int(cursor) if cursor is not None and same_stream else (0 if cursor is not None else None)
    samples = gps.scatter_samples(after)
    return web.json_response(
        {"stream": SCATTER_STREAM_ID, "rtk_status": gps.get_data()["rtk_status"], "samples": samples},
        headers={"Cache-Control": "no-store"},
    )


async def handle_map_telemetry(request):
    sample = map_telemetry_snapshot()
    timestamp = sample["fix_timestamp"]
    sample["fix_age_seconds"] = max(0.0, time.time() - timestamp) if timestamp else None
    return web.json_response(sample, headers={"Cache-Control": "no-store"})


def preview_replay_pose(route, g_data, i_data, **options):
    rtcm_state = rtcm_client.snapshot()
    now = time.time()
    return route.preview(
        require_compass=True, measured_heading_deg=compass_heading(i_data, now),
        lat=g_data["lat"], lon=g_data["lon"],
        rtk_status=g_data["rtk_status"],
        fix_timestamp=g_data["last_update"], now=now,
        imu_age_seconds=(now - i_data["last_update"] if i_data["last_update"] else None),
        rtcm_age_seconds=rtcm_state.get("age_seconds"),
        rtcm_connected=rtcm_state.get("connected", False),
        obstacle_clear=False,
        **options,
    )


def validate_replay_snapshot(data):
    if not isinstance(data, dict) or not isinstance(data.get("mission"), dict):
        raise ValueError("Missione non valida")
    candidate = RouteReplay(data["mission"], normalize_geofence(data.get("geofence")))
    g_data, i_data = gps.get_data(), imu.get_data()
    result = {"ok": True, "points_count": len(candidate.path), "length_m": round(candidate.length_m, 2)}
    calibration = data.get("calibration")
    if calibration is None:
        return {**result, "preview": preview_replay_pose(candidate, g_data, i_data)}

    result["preview"] = preview_replay_pose(candidate, g_data, i_data)
    try:
        radius = _finite(data.get("entry_radius_m", STRAIGHT_ENTRY_RADIUS_M), "tolleranza di ingresso")
        if radius not in (*ENTRY_RADII_M, WEB_ENTRY_RADIUS_M) or not isinstance(calibration, dict):
            raise ValueError("Calibrazione o tolleranza non valida")
        heading = compass_heading(i_data, time.time())
        if heading is None:
            raise ValueError("Bussola WT9011DCL assente, scaduta o da calibrare")
        lat = _finite(calibration.get("lat"), "latitudine calibrazione")
        lon = _finite(calibration.get("lon"), "longitudine calibrazione")
        stamp = _finite(calibration.get("fix_timestamp"), "ora calibrazione")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Coordinate di calibrazione non valide")
        if (g_data.get("rtk_status") != "FIX"
                or not 0 <= time.time() - _finite(g_data.get("last_update"), "ora del FIX") <= 1.5):
            raise ValueError("Serve un RTK FIX attuale")
        current_lat, current_lon = _finite(g_data.get("lat"), "latitudine"), _finite(g_data.get("lon"), "longitudine")
        if not 0 <= g_data["last_update"] - stamp <= 120 or math.hypot(
            *latlon_to_local_xy(current_lat, current_lon, lat, lon)
        ) > 0.5:
            raise ValueError("Posa cambiata o calibrazione scaduta. Ripeti la misura.")

        pose = latlon_to_local_xy(current_lat, current_lon, candidate.origin_lat, candidate.origin_lon)
        start = candidate.path[0]
        ahead = next((point for point in candidate.path[1:] if math.dist(start, point) >= 0.5), None)
        if ahead is None:
            raise ValueError("Direzione iniziale della traccia indisponibile")
        arrival = math.degrees(math.atan2(ahead[1] - start[1], ahead[0] - start[0]))
        distance = math.dist(pose, start)
        radius_label = f"{radius:g} m" if radius >= 1 else f"{radius * 100:g} cm"
        if distance > radius:
            _, points = straight_approach(pose, start, 90 - heading, arrival,
                                          candidate.boundary_clearance, candidate.margin_m)
            connector = copy(candidate)
            connector.path = points
            result["preview"] = preview_replay_pose(connector, g_data, i_data,
                                                    goal_radius_m=radius)
            result["approach"] = {
                "segment": [[current_lat, current_lon], [candidate.origin_lat, candidate.origin_lon]],
                "reason": f"Raccordo rettilineo di {distance:.2f} m · ingresso entro {radius_label}",
            }
        else:
            if abs(angle_delta(90 - heading - arrival)) > STRAIGHT_ALIGNMENT_DEG:
                raise ValueError("Rover entro la tolleranza ma non allineato al primo tratto")
            result["preview"] = preview_replay_pose(candidate, g_data, i_data,
                                                    entry_extension_m=radius)
            result["approach"] = {"reason": f"Rover entro {radius_label} dalla partenza"}
    except (RouteStop, ValueError) as exc:
        result["approach"] = {"reason": str(exc)}
    return result


def authorized_hub(request):
    token = os.environ.get("ROVER_HUB_TOKEN", "")
    header = request.headers.get("Authorization", "")
    return bool(token and header.isascii() and hmac.compare_digest(header, "Bearer " + token))


async def handle_replay_validation(request):
    if not authorized_hub(request):
        return web.json_response({"error": "unauthorized"}, status=401)
    try:
        data = await request.clone(client_max_size=5_100_000).json()
        result = await asyncio.to_thread(validate_replay_snapshot, data)
    except (TypeError, ValueError, RecursionError) as exc:
        result = {"ok": False, "detail": str(exc)}
    return web.json_response(result, headers={"Cache-Control": "no-store"})


async def handle_replay_selection(request):
    if not authorized_hub(request):
        return web.json_response({"error": "unauthorized"}, status=401)
    try:
        data = await request.clone(client_max_size=5_200_000).json()
        mission = data.get("mission") if isinstance(data, dict) else None
        if not isinstance(mission, dict) or not isinstance(mission.get("points"), list):
            raise ValueError("Missione non valida")
        geofence = await asyncio.to_thread(normalize_geofence, data.get("geofence"))
        key = web_replay.store_hub_selection(mission, geofence)
    except (TypeError, ValueError, RecursionError) as exc:
        return web.json_response({"ok": False, "detail": str(exc)})
    return web.json_response({"ok": True, "hub_selection": key}, headers={"Cache-Control": "no-store"})


async def handle_index(request):
    file_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/index.html non trovato!", status=404)


async def handle_vigneto(request):
    file_path = os.path.join(STATIC_DIR, "vigneto.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/vigneto.html non trovato!", status=404)


async def handle_widgets(request):
    file_path = os.path.join(STATIC_DIR, "impostazioni_widgets.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/impostazioni_widgets.html non trovato!", status=404)


async def handle_plancia(request):
    hub_url = next(
        (value for name in ("ROVER_HP_WEB_ORIGIN", "ROVER_MAP_HUB_URL", "ROVER_HUB_URL")
         if (value := os.environ.get(name, "").strip())),
        "",
    )
    try:
        target = urlsplit(hub_url)
    except ValueError:
        target = None
    if target and target.scheme == "https" and target.hostname and not target.username and not target.password:
        raise web.HTTPFound(f"https://{target.netloc}/plancia.html")
    return web.Response(
        status=503, content_type="text/html",
        text='<p>Indirizzo HTTPS dell’Hub non configurato.</p><a href="/automatico.html">Apri Automatico di recupero</a>',
    )


async def handle_automatico(request):
    file_path = os.path.join(STATIC_DIR, "autopilota.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/autopilota.html non trovato!", status=404)


async def handle_autopilota2(request):
    file_path = os.path.join(STATIC_DIR, "autopilota2.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    raise web.HTTPNotFound()


async def handle_riproduzione(request):
    file_path = os.path.join(STATIC_DIR, "riproduzione.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/riproduzione.html non trovato!", status=404)


async def handle_riproduzione_js(request):
    file_path = os.path.join(STATIC_DIR, "riproduzione.js")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/riproduzione.js non trovato!", status=404)


async def handle_replay_missions(request):
    names = sorted(
        name for name in os.listdir(MISSIONS_DIR)
        if name.endswith(".json") and os.path.isfile(os.path.join(MISSIONS_DIR, name))
    )
    return web.json_response({"missions": names})


async def handle_mission_download(request):
    filename = request.query.get("filename", "")
    try:
        mission = await asyncio.to_thread(load_mission, MISSIONS_DIR, filename)
        return web.json_response(mission, dumps=lambda value: json.dumps(
            value, allow_nan=False, ensure_ascii=False, separators=(",", ":")
        ))
    except (OSError, ValueError, RecursionError):
        return web.json_response({"error": "mission_unavailable"}, status=404)


async def handle_recording_artifact(request):
    if not authorized_hub(request):
        raise web.HTTPUnauthorized()
    filename = request.query.get("filename", "")
    kind = request.match_info["kind"]
    try:
        mission = await asyncio.to_thread(load_mission, MISSIONS_DIR, filename)
        path = await asyncio.to_thread(artifact_path, MISSIONS_DIR, mission.get("capture"), kind)
    except (OSError, ValueError, RecursionError):
        raise web.HTTPNotFound() from None
    suffix, content_type = ARTIFACTS[kind]
    download = quote(f"{Path(filename).stem}-{suffix}", safe="")
    return web.FileResponse(path, headers={
        "Content-Type": content_type,
        "Content-Disposition": f"attachment; filename*=UTF-8''{download}",
        "Cache-Control": "private, no-store",
    })


async def handle_vineyard_js(request):
    return web.FileResponse(os.path.join(STATIC_DIR, "vineyard.js"))


async def handle_scatter_analysis(request):
    file_path = os.path.join(STATIC_DIR, "scatter_analysis.html")
    if os.path.exists(file_path):
        return web.FileResponse(file_path)
    return web.Response(text="File static/scatter_analysis.html non trovato!", status=404)


async def handle_runtime_config(request):
    """Expose the non-secret runtime API URL config to the locally hosted UI."""
    config_path = os.path.join(STATIC_DIR, "runtime-config.js")
    config = "window.TERMINATOR_CONFIG = { apiBaseUrl: '' };"
    if os.path.isfile(config_path):
        with open(config_path, encoding="utf-8") as config_file:
            config = config_file.read()
    hub_url = os.environ.get("ROVER_MAP_HUB_URL", "").strip() or os.environ.get("ROVER_HUB_URL", "").strip()
    if hub_url:
        config += "\nwindow.TERMINATOR_CONFIG.hubMapUrl = " + json.dumps(hub_url) + ";"
    config += "\nwindow.TERMINATOR_CONFIG.csiEnabled = " + json.dumps(CSI_CAMERA_ENABLED) + ";"
    return web.Response(text=config, content_type="application/javascript", headers={"Cache-Control": "no-store"})


# --- GESTIONE COMANDI WEBSOCKET ---

def hub_control_allowed(peer, origin, hub_endpoint):
    if peer != "127.0.0.1" or not hub_endpoint:
        return False
    try:
        url = urlsplit(hub_endpoint)
    except ValueError:
        return False
    return bool(url.scheme == "https" and url.hostname and origin == f"https://{url.netloc}")


async def hub_ws_handler(request):
    hub_endpoint = os.environ.get("ROVER_HP_WEB_ORIGIN") or os.environ.get("ROVER_HUB_URL", "")
    if not hub_control_allowed(request.remote, request.headers.get("Origin"), hub_endpoint):
        raise web.HTTPForbidden()
    protocol = request.headers.get("Sec-WebSocket-Protocol")
    if protocol == REPLAY_PROTOCOL:
        return await web_replay.handle(request)
    if protocol == VIDEO_TEST_PROTOCOL:
        return await video_test_socket(request)
    if protocol in VIDEO_DRIVE_PROTOCOLS:
        return await ws_handler(request, video_drive_protocol=protocol)
    return await ws_handler(request)


def open_usb_stream(device, port, resolution, capture_fps=4):
    return subprocess.Popen([
        "ustreamer", f"--device={device}", "--host=0.0.0.0", f"--port={port}",
        f"--resolution={resolution}", f"--desired-fps={capture_fps}", "--format=mjpeg",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def usb1_video_sizes(device):
    try:
        formats = subprocess.check_output(
            ["v4l2-ctl", f"--device={device}", "--list-formats-ext"], text=True, timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return [VIDEO_SIZES[0]]
    sizes = set()
    mjpeg = False
    for line in formats.splitlines():
        entry = line.strip()
        if entry.startswith("["):
            mjpeg = "'MJPG'" in entry
        elif mjpeg and entry.startswith("Size: Discrete "):
            sizes.add(entry.split()[-1])
    return [size for size in VIDEO_SIZES if size == VIDEO_SIZES[0] or size in sizes]


def restart_usb1(device, resolution, capture_fps):
    process = video_processes.get(8081)
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
    process = open_usb_stream(device, 8081, resolution, capture_fps)
    video_processes[8081] = process
    time.sleep(0.35)
    if process.poll() is not None:
        raise OSError("uStreamer non avviato")


def usb1_snapshot_jpeg(payload):
    # Le Emeet possono aggiungere padding V4L2 dopo il marcatore di fine JPEG.
    end = payload.rfind(b"\xff\xd9", 2)
    if not payload.startswith(b"\xff\xd8") or end < 0:
        raise ValueError("JPEG USB 1 incompleto")
    return bytes(payload[:end + 2])


async def video_test_socket(request):
    global usb1_resolution, usb1_capture_fps, usb1_configuring
    ws = web.WebSocketResponse(protocols=(VIDEO_TEST_PROTOCOL,), max_msg_size=1024, heartbeat=10)
    await ws.prepare(request)
    device = usb_camera_devices[0] if usb_camera_devices else None
    sizes = await asyncio.to_thread(usb1_video_sizes, device) if device else []
    await ws.send_json({"type": "config", "sizes": sizes, "resolution": usb1_resolution,
                        "capture_fps": usb1_capture_fps, "capture_options": VIDEO_CAPTURE_FPS, "diagnostics": True,
                        "jpeg_compact_available": VIDEO_COMPACT_AVAILABLE,
                        "presets": {key: values["label"] for key, values in CAMERA_IMAGE_PRESETS.items()} if device else {}})
    timeout = aiohttp.ClientTimeout(total=1.5)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        async for message in ws:
            if message.type != web.WSMsgType.TEXT:
                continue
            command = message.data
            if command.startswith("ping:"):
                nonce = command.removeprefix("ping:")
                if 0 < len(nonce) <= 10 and nonce.isascii() and nonce.isdecimal():
                    await ws.send_json({"type": "diagnostic_pong", "nonce": int(nonce)})
            elif command.startswith("preset:"):
                preset = command.removeprefix("preset:")
                if usb1_configuring or teleop_owner is not None or web_replay.owns_motors:
                    result = {"ok": False, "preset": preset, "detail": "Ferma il Rover prima di cambiare l’esposizione."}
                else:
                    usb1_configuring = True
                    try:
                        result = await asyncio.to_thread(apply_camera_image_preset, preset, [device] if device else [])
                    finally:
                        usb1_configuring = False
                await ws.send_json({"type": "preset_result", **result})
            elif command in sizes or command.startswith("mode:"):
                if command.startswith("mode:"):
                    _, _, mode = command.partition(":")
                    size, _, fps = mode.partition(":")
                    if size not in sizes or fps not in tuple(map(str, VIDEO_CAPTURE_FPS)):
                        await ws.send_json({"type": "config", "sizes": sizes, "resolution": usb1_resolution,
                                            "capture_fps": usb1_capture_fps, "error": "Modalità USB 1 non disponibile."})
                        continue
                    capture_fps = int(fps)
                else:
                    size, capture_fps = command, usb1_capture_fps
                changed = (size, capture_fps) != (usb1_resolution, usb1_capture_fps)
                if usb1_configuring or (changed and (
                    teleop_owner is not None or web_replay.owns_motors or is_recording or filare_capture is not None
                )):
                    await ws.send_json({"type": "config", "sizes": sizes, "resolution": usb1_resolution,
                                        "capture_fps": usb1_capture_fps,
                                        "error": "Ferma il Rover e termina guida e registrazione prima di cambiare modalità video."})
                    continue
                error = None
                if changed:
                    usb1_configuring = True
                    try:
                        await asyncio.to_thread(restart_usb1, device, size, capture_fps)
                        usb1_resolution, usb1_capture_fps = size, capture_fps
                    except (OSError, subprocess.SubprocessError):
                        error = "Cambio modalità video fallito."
                        try:
                            await asyncio.to_thread(restart_usb1, device, usb1_resolution, usb1_capture_fps)
                        except (OSError, subprocess.SubprocessError):
                            error = "Cambio modalità video fallito e USB 1 indisponibile."
                    finally:
                        usb1_configuring = False
                await ws.send_json({"type": "config", "sizes": sizes, "resolution": usb1_resolution,
                                    "capture_fps": usb1_capture_fps, "error": error})
            elif command in ("frame", "diagnostic_frame", "compact_frame"):
                try:
                    started = time.monotonic()
                    source_age_ms = None
                    if usb1_configuring:
                        raise ValueError("Risoluzione in aggiornamento")
                    async with client.get("http://127.0.0.1:8081/snapshot") as response:
                        response.raise_for_status()
                        if response.headers.get("X-UStreamer-Online") != "true":
                            raise ValueError("Camera USB 1 offline")
                        grab_time = response.headers.get("X-UStreamer-Grab-Timestamp") or response.headers.get(
                            "X-UStreamer-Grab-End-Time")
                        send_time = response.headers.get("X-UStreamer-Send-Timestamp") or response.headers.get(
                            "X-UStreamer-Send-Time")
                        if grab_time and send_time:
                            age = float(send_time) - float(grab_time)
                            if not 0 <= age < 1:
                                raise ValueError("Fotogramma USB 1 scaduto alla sorgente")
                            source_age_ms = round(age * 1000, 1)
                        jpeg = bytearray()
                        async for chunk in response.content.iter_chunked(65536):
                            jpeg.extend(chunk)
                            if len(jpeg) > 2_000_000:
                                raise ValueError("JPEG USB 1 troppo grande")
                    payload = usb1_snapshot_jpeg(jpeg)
                    snapshot_ms = round((time.monotonic() - started) * 1000, 1)
                    original_bytes = len(payload)
                    compression_ms = 0
                    quality = None
                    if command == "compact_frame":
                        if not VIDEO_COMPACT_AVAILABLE:
                            raise ValueError("Compressione JPEG indisponibile. Installa python3-pil sul Rover.")
                        if usb1_resolution != VIDEO_SIZES[0] or usb1_configuring:
                            raise ValueError("La compressione JPEG richiede 640 × 480.")
                        if video_compression_lock.locked():
                            raise ValueError("Compressione JPEG in uso da un altro client.")
                        async with video_compression_lock:
                            compression_started = time.monotonic()
                            payload, quality = await asyncio.to_thread(compact_jpeg, payload)
                            compression_ms = round((time.monotonic() - compression_started) * 1000, 1)
                    if command != "frame":
                        await asyncio.wait_for(ws.send_json({
                            "type": "frame_timing", "camera_age_at_snapshot_ms": source_age_ms,
                            "rover_snapshot_ms": snapshot_ms, "rover_compression_ms": compression_ms,
                            "jpeg_profile": "compact" if command == "compact_frame" else "original",
                            "original_jpeg_bytes": original_bytes, "jpeg_quality": quality,
                        }), timeout=1.5)
                    await asyncio.wait_for(ws.send_bytes(payload), timeout=1.5)
                except ValueError as exc:
                    await asyncio.wait_for(ws.send_json({"type": "frame_error", "error": str(exc)}), timeout=1.5)
                except (aiohttp.ClientError, TimeoutError):
                    await asyncio.wait_for(ws.send_json({"type": "frame_error",
                                                        "error": "Timeout o errore di collegamento con USB 1."}), timeout=1.5)
    return ws


def stop_teleop_for_link(reason, *, presence=None, error=None, event="watchdog_stop"):
    global last_motor_command, last_motor_command_timestamp
    stopped_at = time.monotonic()
    protocol = teleop_owner.ws_protocol
    previous_command = last_motor_command
    before = _motor_diagnostics()
    stop_all_motors()
    if event == "watchdog_stop":
        last_motor_command = event
        last_motor_command_timestamp = time.time()
        _record_motor_event(event)

    report = {
        "event": event,
        "reason": reason,
        "protocol": protocol or "legacy_heartbeat",
        "previous_command": previous_command,
        "before": before,
        "after": _motor_diagnostics(),
    }
    if presence is not None:
        report["presence"] = presence.diagnostics(stopped_at)
    if protocol is None:
        report["heartbeat_age_ms"] = round((stopped_at - last_heartbeat) * 1000)
    if error is not None:
        report["error"] = error
    logging.getLogger(__name__).warning("[TELEOP] %s", json.dumps(report, separators=(",", ":")))


async def supervise_gcs(ws, presence):
    try:
        while not ws.closed:
            now = time.monotonic()
            if ws is teleop_owner and not web_replay.owns_motors and not presence.is_fresh(now):
                stop_teleop_for_link("gcs_presence_expired", presence=presence)
            challenge = presence.issue(now)
            if challenge is not None:
                await asyncio.wait_for(ws.send_json({"type": "gcs_presence", "challenge": challenge}),
                                       timeout=GCS_SEND_TIMEOUT_S)
            await asyncio.sleep(GCS_PRESENCE_PERIOD_S)
    except Exception as exc:
        if ws is teleop_owner and not web_replay.owns_motors:
            stop_teleop_for_link("presence_send_failed", presence=presence, error=type(exc).__name__)
        print(f"[GCS] Invio presenza interrotto: {type(exc).__name__}", flush=True)
        await ws.close()


async def pause_replay_for_gcs(ws, command_id=None):
    web_replay.stop("Arresto dalla teleoperazione")
    released = await web_replay.wait_for_motor_release()
    detail = ("Riproduzione in pausa. Premi di nuovo un tasto per guidare."
              if released else "Trazione ancora occupata. Usa STOP.")
    result = {"type": "gcs_takeover_result", "detail": detail}
    if command_id is not None:
        result.update(type="command_ack", command_id=command_id, accepted=False)
    await ws.send_json(result)


async def save_current_recording():
    global is_recording, has_unsaved_record, record_save_in_progress, record_save_key, filare_capture
    is_recording = False
    record_save_in_progress = True
    try:
        capture = await filare_capture.finish() if filare_capture is not None else None
        if record_save_key is None:
            timestamp = capture["started_at"] if capture else time.time()
            identifier = capture["id"] if capture else uuid4().hex[:8]
            record_save_key = (f"{current_mission_name}_{int(timestamp)}_{identifier}.json", timestamp)
        filename, timestamp = record_save_key
        mission = {
            "schema_version": 3,
            "mission": current_mission_name,
            "timestamp": timestamp,
            "points_count": len(recorded_points),
            "sampling": "one sample per new GNSS GGA update",
            "motor_calibration": {
                "differential_trim_pct": motor_trim_pct,
                "trim_sign": "positive boosts right and reduces left",
                "nominal_percentages_are_dashboard_commands": True,
                "driver_percentages_are_pwm_command_setpoints": True,
            },
            "diagnostic_events": recorded_events,
            "points": recorded_points,
        }
        if capture is not None:
            mission["capture"] = capture
        content = await asyncio.to_thread(mission_body, mission)
        if capture is not None:
            storage = "rover"
            out_path = await asyncio.to_thread(save_local_mission, MISSIONS_DIR, filename, content)
        else:
            storage, out_path = await persist_mission(MISSIONS_DIR, filename, content)
        has_unsaved_record = False
        filare_capture = None
        return filename, storage, out_path, capture
    finally:
        record_save_in_progress = False


async def autopilota2_ws_handler(request):
    return await ws_handler(request, trial_ramp=True)


async def ws_handler(request, *, video_drive_protocol=None, trial_ramp=False):
    global last_heartbeat, is_dry_run, is_recording, has_unsaved_record, teleop_owner, video_drive_deadline
    global current_mission_name, recorded_points, last_recorded_fix_timestamp
    global record_save_key, filare_capture
    global recorded_events, pwr_sx, pwr_dx, motor_trim_pct
    global last_motor_command, last_motor_command_timestamp
    global replay_route, replay_mission, replay_preview

    protocol = video_drive_protocol or GCS_PROTOCOL
    video_drive = protocol in VIDEO_DRIVE_PROTOCOLS
    limited_drive = protocol == VIDEO_DRIVE_PROTOCOL
    ws = web.WebSocketResponse(max_msg_size=2048 if video_drive else 8_000_000, protocols=(protocol,))
    if trial_ramp and ws.can_prepare(request).protocol != GCS_PROTOCOL:
        raise web.HTTPBadRequest(text="Autopilota2 richiede il protocollo GCS.")
    await ws.prepare(request)
    presence = GcsPresence() if ws.ws_protocol == protocol else None
    presence_task = None
    ws_clients.add(ws)
    camera_task = None
    requested_preset = None

    async def send_camera_presets():
        nonlocal requested_preset
        while requested_preset is not None and not ws.closed:
            preset, requested_preset = requested_preset, None
            result = await asyncio.to_thread(apply_camera_image_preset, preset)
            if not ws.closed:
                try:
                    await ws.send_str(json.dumps({"type": "camera_image_preset_result", **result}))
                except ConnectionError:
                    break

    try:
        cameras = [
            {"id": f"usb{index}", "label": ("Anteriore", "Retro")[index - 1],
             "device": f"USB {index}"}
            for index in range(1, len(usb_camera_devices) + 1)
        ]
        if CSI_CAMERA_ENABLED:
            cameras.append({"id": "csi", "label": "CSI", "device": "OV5647"})
        await ws.send_json({"type": "camera_config", "csi_enabled": CSI_CAMERA_ENABLED, "cameras": cameras})
        if presence is not None:
            presence_task = asyncio.create_task(supervise_gcs(ws, presence))
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                received_at_ns = time.perf_counter_ns()
                msg_type = "unknown"
                try:
                    cmd_data = json.loads(msg.data)
                    msg_type = cmd_data.get("type")
                    if video_drive and msg_type not in (
                        "gcs_hold", "motor_step", "motor_turn", "motor_turn_keepalive", "release", "stop", "diagnostic_ping",
                    ):
                        continue

                    if msg_type == "diagnostic_ping" and video_drive:
                        nonce = cmd_data.get("nonce")
                        if type(nonce) is int and 0 <= nonce <= 9_999_999_999:
                            await ws.send_json({"type": "diagnostic_pong", "nonce": nonce})
                    elif msg_type == "gcs_hold" and presence is not None:
                        now = time.monotonic()
                        previous = presence.last_valid_at
                        presence.accept(cmd_data.get("challenge"), now)
                        if (video_drive and ws is teleop_owner and cmd_data.get("held") is True
                                and presence.last_valid_at != previous and now < video_drive_deadline):
                            video_drive_deadline = now + VIDEO_DRIVE_HOLD_S
                    elif msg_type == "release" and video_drive:
                        if ws is teleop_owner and not web_replay.owns_motors:
                            stop_all_motors()
                    elif msg_type == "heartbeat":
                        if presence is None and ws is teleop_owner:
                            last_heartbeat = time.monotonic()

                    elif msg_type in ("motor_turn", "motor_turn_keepalive"):
                        direction = cmd_data.get("direction")
                        if type(direction) is not int or direction not in (-1, 0, 1):
                            continue
                        if (not video_drive and msg_type == "motor_turn" and direction and web_replay.owner is not None
                                and presence is not None and presence.is_fresh(time.monotonic())):
                            await pause_replay_for_gcs(ws)
                            continue
                        if (ws is not teleop_owner or web_replay.owns_motors
                                or (presence is not None and not presence.is_fresh(time.monotonic()))):
                            continue
                        now = time.monotonic()
                        if msg_type == "motor_turn_keepalive":
                            teleop_ramp.refresh_turn(direction, now)
                        elif direction == 0 or (pwr_sx, pwr_dx) != (0, 0):
                            teleop_ramp.set_turn(direction, now)
                            last_motor_command = "motor_turn"
                            last_motor_command_timestamp = time.time()
                            _record_motor_event("motor_turn", direction)

                    elif msg_type == "automatico_takeover":
                        reason = "Arresto dalla teleoperazione"
                        if not web_replay.stop(reason):
                            stop_all_motors()
                        ok = await web_replay.wait_for_motor_release()
                        await ws.send_str(json.dumps({
                            "type": "automatico_takeover_result", "ok": ok,
                            "detail": ("Riproduzione fermata. Comandi disponibili." if ok else
                                       "Trazione ancora occupata. Usa STOP e ricarica la pagina."),
                        }))

                    elif msg_type == "replay_history":
                        history = await asyncio.to_thread(list_mission_history, MISSIONS_DIR)
                        await ws.send_str(json.dumps({"type": "replay_history_result", "history": history}))

                    elif msg_type == "replay_read":
                        filename = cmd_data.get("filename")
                        try:
                            mission = await asyncio.to_thread(load_mission, MISSIONS_DIR, filename)
                            response = {"type": "replay_trace_result", "ok": True,
                                        "filename": filename, "mission": mission,
                                        "request_id": cmd_data.get("request_id")}
                        except (ValueError, OSError, json.JSONDecodeError, TypeError) as exc:
                            response = {"type": "replay_trace_result", "ok": False,
                                        "detail": str(exc), "request_id": cmd_data.get("request_id")}
                        await ws.send_str(json.dumps(response))

                    elif msg_type == "geofence_list":
                        entries = await asyncio.to_thread(list_geofences, GEOFENCING_DIR)
                        await ws.send_str(json.dumps({"type": "geofence_list_result", "geofences": entries}))

                    elif msg_type == "geofence_read":
                        try:
                            feature = await asyncio.to_thread(load_geofence, GEOFENCING_DIR, cmd_data.get("filename"))
                            response = {"type": "geofence_read_result", "ok": True,
                                        "filename": cmd_data.get("filename"), "geofence": feature}
                        except (ValueError, OSError, json.JSONDecodeError, TypeError) as exc:
                            response = {"type": "geofence_read_result", "ok": False, "detail": str(exc)}
                        await ws.send_str(json.dumps(response))

                    elif msg_type == "geofence_save":
                        try:
                            filename = await asyncio.to_thread(
                                save_geofence, GEOFENCING_DIR, cmd_data.get("name", "Geofence"), cmd_data.get("geofence"))
                            response = {"type": "geofence_save_result", "ok": True,
                                        "filename": filename, "folder": GEOFENCING_DIR}
                        except (ValueError, OSError, TypeError) as exc:
                            response = {"type": "geofence_save_result", "ok": False, "detail": str(exc)}
                        await ws.send_str(json.dumps(response))

                    elif msg_type == "replay_load":
                        replay_route = None
                        replay_mission = None
                        replay_preview = None
                        try:
                            filename = cmd_data.get("filename")
                            mission = cmd_data.get("mission")
                            if mission is None:
                                mission = load_mission(MISSIONS_DIR, filename)
                            elif not isinstance(mission, dict):
                                raise ValueError("JSON missione non valido")
                            candidate = RouteReplay(mission, normalize_geofence(cmd_data.get("geofence")))
                        except (ValueError, OSError, json.JSONDecodeError, TypeError) as exc:
                            await ws.send_str(json.dumps({"type": "replay_load_result", "ok": False, "detail": str(exc)}))
                        else:
                            replay_route = candidate
                            replay_mission = filename
                            replay_preview = None
                            await ws.send_str(json.dumps({
                                "type": "replay_load_result", "ok": True,
                                "detail": "Traccia validata. Anteprima attiva; motori disabilitati.",
                                "mission": filename, "points_count": len(candidate.path),
                                "length_m": round(candidate.length_m, 2),
                            }))

                    elif msg_type == "replay_unload":
                        replay_route = None
                        replay_mission = None
                        replay_preview = None
                        await ws.send_str(json.dumps({"type": "replay_load_result", "ok": True, "detail": "Anteprima chiusa."}))

                    elif msg_type == "camera_image_preset":
                        requested_preset = str(cmd_data.get("preset", ""))
                        if camera_task is None or camera_task.done():
                            camera_task = asyncio.create_task(send_camera_presets())

                    elif msg_type == "set_dry_run":
                        previous_mode = is_dry_run
                        is_dry_run = bool(cmd_data.get("enabled", False))
                        if is_dry_run:
                            if not web_replay.stop("Dry-run attivato"):
                                stop_all_motors()
                            last_motor_command = "dry_run_stop"
                            last_motor_command_timestamp = time.time()
                            _record_motor_event("dry_run_stop")
                        elif previous_mode:
                            stop_all_motors()

                    elif msg_type == "set_motor_trim":
                        if web_replay.owns_motors:
                            continue
                        old_trim = motor_trim_pct
                        try:
                            new_trim = _clamp_motor_trim(cmd_data.get("trim_pct", 0))
                        except (TypeError, ValueError):
                            saved = False
                            detail = f"Valore non valido; trim attuale {motor_trim_pct:+d}%."
                        else:
                            motor_trim_pct = new_trim
                            apply_motor_speeds(pwr_sx, pwr_dx)
                            try:
                                _save_motor_trim(motor_trim_pct)
                                saved = True
                                detail = "Trim applicato e salvato."
                            except OSError as exc:
                                saved = False
                                detail = f"Trim attivo, ma salvataggio non riuscito: {exc}"
                        last_motor_command = "motor_trim"
                        last_motor_command_timestamp = time.time()
                        _record_motor_event("motor_trim_changed", {
                            "previous_trim_pct": old_trim,
                            "applied_trim_pct": motor_trim_pct,
                            "requested_trim_pct": cmd_data.get("trim_pct"),
                        })
                        await ws.send_str(json.dumps({
                            "type": "motor_trim_result",
                            "trim_pct": motor_trim_pct,
                            "saved": saved,
                            "detail": detail,
                        }))

                    elif msg_type == "motor_step" and cmd_data.get("cmd", "").lower() not in (" ", "stop", "estop"):
                        cmd = cmd_data.get("cmd", "").lower()
                        if video_drive and (usb1_configuring or web_replay.owns_motors
                                            or (teleop_owner is not None and ws is not teleop_owner)
                                            or cmd not in ("w", "s", "a", "d")):
                            await ws.send_json({"type": "drive_blocked", "detail": "Trazione occupata o camera in configurazione."})
                            continue
                        if web_replay.owns_motors:
                            if (web_replay.owner is not None and presence is not None
                                    and presence.is_fresh(time.monotonic())
                                    and cmd in ("w", "s", "a", "d", "1", "2",
                                                "arrowup", "arrowdown", "arrowleft", "arrowright")):
                                await pause_replay_for_gcs(ws, cmd_data.get("command_id"))
                                continue
                            if cmd_data.get("command_id") is not None:
                                await ws.send_str(json.dumps({
                                    "type": "command_ack", "command_id": cmd_data["command_id"],
                                    "accepted": False, "detail": "Riproduzione in controllo della trazione. Attendi lo stop.",
                                }))
                            continue
                        if presence is not None and not presence.is_fresh(time.monotonic()):
                            if cmd_data.get("command_id") is not None:
                                await ws.send_str(json.dumps({
                                    "type": "command_ack", "command_id": cmd_data["command_id"],
                                    "accepted": False, "detail": "Attendi la conferma di presenza GCS.",
                                }))
                            continue

                        start_pct = VIDEO_DRIVE_LIMIT if limited_drive else START_PCT
                        if cmd in ('w', 'arrowup'):
                            pwr_sx = step_up(pwr_sx, start_pct)
                            pwr_dx = step_up(pwr_dx, start_pct)
                        elif cmd in ('s', 'arrowdown'):
                            pwr_sx = step_down(pwr_sx, start_pct)
                            pwr_dx = step_down(pwr_dx, start_pct)
                        elif cmd in ('a', 'arrowleft'):
                            pwr_sx = step_down(pwr_sx, start_pct)
                            pwr_dx = step_up(pwr_dx, start_pct)
                        elif cmd in ('d', 'arrowright'):
                            pwr_sx = step_up(pwr_sx, start_pct)
                            pwr_dx = step_down(pwr_dx, start_pct)
                        elif cmd == '1':
                            pwr_sx = step_up(pwr_sx)
                        elif cmd == '2':
                            pwr_dx = step_up(pwr_dx)
                        else:
                            continue

                        if limited_drive:
                            pwr_sx = max(-VIDEO_DRIVE_LIMIT, min(VIDEO_DRIVE_LIMIT, pwr_sx))
                            pwr_dx = max(-VIDEO_DRIVE_LIMIT, min(VIDEO_DRIVE_LIMIT, pwr_dx))
                        if video_drive:
                            video_drive_deadline = time.monotonic() + VIDEO_DRIVE_HOLD_S
                        if ws is not teleop_owner:
                            teleop_ramp.set_turn(0, time.monotonic())
                        teleop_owner = ws
                        last_heartbeat = time.monotonic()
                        if not is_dry_run and motors:
                            web_replay.invalidate_heading()
                        apply_motor_speeds(pwr_sx, pwr_dx, trial_ramp=trial_ramp)
                        last_motor_command = cmd or "unknown"
                        last_motor_command_timestamp = time.time()
                        _record_motor_event("motor_step", cmd)

                        command_id = cmd_data.get("command_id")
                        if command_id is not None:
                            await ws.send_str(json.dumps({
                                "type": "command_ack",
                                "command_id": command_id,
                                "server_process_ms": (time.perf_counter_ns() - received_at_ns) / 1_000_000,
                                "actuator_active": bool(motors and not is_dry_run),
                                "ramping": teleop_ramp.pending,
                                "left_pct": pwr_sx,
                                "right_pct": pwr_dx,
                            }))

                    elif msg_type in ("stop", "estop", "motor_step"):
                        if not web_replay.stop("Arresto dalla teleoperazione"):
                            stop_all_motors()
                        last_motor_command = "estop" if msg_type == "estop" else "stop"
                        last_motor_command_timestamp = time.time()
                        _record_motor_event(last_motor_command)
                        command_id = cmd_data.get("command_id")
                        if command_id is not None:
                            await ws.send_str(json.dumps({
                                "type": "command_ack",
                                "command_id": command_id,
                                "server_process_ms": (time.perf_counter_ns() - received_at_ns) / 1_000_000,
                                "actuator_active": bool(motors)
                            }))

                    elif msg_type == "start_record":
                        if record_save_in_progress or web_replay.owns_motors or is_recording or has_unsaved_record:
                            await ws.send_json({
                                "type": "record_start_error",
                                "message": "Salva la registrazione in corso o termina la riproduzione prima di avviarne un’altra.",
                            })
                            continue
                        camera = cmd_data.get("record_camera")
                        if camera is not None and (not isinstance(camera, str) or camera not in CAMERA_STREAMS):
                            await ws.send_json({"type": "record_start_error", "message": "Camera non valida."})
                            continue
                        requested_name = cmd_data.get("mission_name", "Filare")
                        if not isinstance(requested_name, str):
                            requested_name = ""
                        requested_name = requested_name.strip() or "Filare"
                        if (len(requested_name) > 64 or
                                any(not (char.isalnum() or char in " _-") for char in requested_name)):
                            await ws.send_str(json.dumps({
                                "type": "record_start_error",
                                "message": "Nome missione non valido: usa lettere, numeri, spazi, _ o - (massimo 64 caratteri).",
                            }))
                            continue
                        record_save_key = None
                        current_mission_name = requested_name
                        recorded_points = []
                        recorded_events = []
                        last_recorded_fix_timestamp = 0.0
                        is_recording = True
                        has_unsaved_record = True
                        if camera is not None:
                            if camera == "csi":
                                camera_available = csi_camera is not None
                            else:
                                process = video_processes.get(8081 if camera == "usb1" else 8082)
                                camera_available = process is not None and process.poll() is None
                            filare_capture = FilareRecording(MISSIONS_DIR, uuid4().hex, camera, camera_available)
                            filare_capture.start()
                        print(f"[REC] Avvio '{current_mission_name}'")

                    elif msg_type == "stop_record":
                        if record_save_in_progress:
                            continue
                        if not has_unsaved_record:
                            await ws.send_str(json.dumps({
                                "type": "record_save_error",
                                "message": "Non ci sono punti in attesa di salvataggio.",
                            }))
                            continue

                        try:
                            filename, storage, out_path, capture = await save_current_recording()
                        except (OSError, ValueError, RecursionError) as exc:
                            print(f"[REC] Salvataggio non riuscito ({type(exc).__name__})")
                            await ws.send_str(json.dumps({
                                "type": "record_save_error",
                                "message": "Salvataggio non riuscito. I dati restano in memoria: riprova.",
                            }))
                            continue
                        print(f"[REC] Salvata '{filename}' su {storage} punti={len(recorded_points)}")

                        resp = json.dumps({
                            "type": "record_completed",
                            "mission": current_mission_name,
                            "points_count": len(recorded_points),
                            "filename": filename,
                            "file_path": out_path,
                            "storage": storage,
                            "capture": capture,
                            "diagnostic_events_count": len(recorded_events),
                            "centerline": recorded_points
                        })
                        if hub_reporter is not None:
                            try:
                                await hub_reporter.enqueue("mission_index", {
                                    "filename": filename,
                                    "mission": current_mission_name,
                                    "points_count": len(recorded_points),
                                })
                            except (sqlite3.Error, OutboxFull, ValueError) as exc:
                                print(f"[HUB] Accodamento indice missione fallito ({type(exc).__name__}).")
                        for c in list(ws_clients):
                            try:
                                await c.send_str(resp)
                            except Exception:
                                ws_clients.discard(c)

                except Exception as exc:
                    print(f"[WS] Errore comando {msg_type!r}: {exc}")
    finally:
        ws_clients.discard(ws)
        if ws is teleop_owner and not web_replay.owns_motors:
            stop_teleop_for_link("websocket_closed", presence=presence, event="link_stop")
        tasks = [task for task in (camera_task, presence_task) if task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return ws


# --- TASKS DI BACKGROUND ---

def write_pwm_trace(samples, event="change"):
    logger = logging.getLogger(__name__)
    for timestamp_ns, sequence, left_us, right_us in samples:
        timestamp = datetime.fromtimestamp(timestamp_ns / 1_000_000_000, timezone.utc)
        logger.warning("[PWM] at=%s event=%s seq=%d sx_us=%d dx_us=%d",
                       timestamp.isoformat(timespec="milliseconds"), event, sequence, left_us, right_us)


async def pwm_trace_task():
    latest = None
    next_hold = 0.0
    while True:
        now = time.monotonic()
        if pwm_trace:
            # Il driver accoda dal thread del server. Il journal viene scritto fuori dal ciclo di guida.
            samples = list(pwm_trace)
            pwm_trace.clear()
            latest = samples[-1]
            next_hold = now + 1.0
            await asyncio.to_thread(write_pwm_trace, samples)
        elif (latest is not None and now >= next_hold
              and latest[2:] != (MotorDriver.NEUTRO_US, MotorDriver.NEUTRO_US)):
            next_hold = now + 1.0
            await asyncio.to_thread(write_pwm_trace, [(time.time_ns(), *latest[1:])], "hold")
        await asyncio.sleep(0.2)


async def watchdog_task():
    """Advance the teleoperation ramp only while its controller is present."""
    global driver_pwr_sx, driver_pwr_dx, teleop_owner
    while True:
        await asyncio.sleep(0.02)
        if web_replay.owns_motors or teleop_owner is None:
            continue
        tick = time.monotonic()
        protocol = teleop_owner.ws_protocol
        if protocol in VIDEO_DRIVE_PROTOCOLS and tick >= video_drive_deadline:
            stop_teleop_for_link("video_drive_hold_expired")
            continue
        if (protocol != GCS_PROTOCOL and protocol not in VIDEO_DRIVE_PROTOCOLS
                and tick - last_heartbeat > WATCHDOG_TIMEOUT):
            stop_teleop_for_link("heartbeat_expired")
            continue
        outputs = teleop_ramp.output(tick)
        if outputs != (driver_pwr_sx, driver_pwr_dx):
            try:
                if motors and not is_dry_run:
                    motors.set_motors(*outputs)
                driver_pwr_sx, driver_pwr_dx = outputs
            except Exception as exc:
                print(f"[MOTOR] Rampa trazione interrotta: {exc}", flush=True)
                stop_all_motors()
        if not teleop_ramp.pending and teleop_ramp.base_output == (0, 0):
            teleop_ramp.cancel()
            teleop_owner = None


async def telemetry_broadcaster(app):
    """Invia a 5 Hz il payload unificato per la Mappa e per la dashboard FPV."""
    global last_recorded_fix_timestamp, replay_preview
    displayed_route = ()
    route_recipients = set()
    while True:
        await asyncio.sleep(0.2)

        g_data = gps.get_data()
        i_data = imu.get_data()
        if replay_route is not None:
            replay_preview = preview_replay_pose(replay_route, g_data, i_data)

        # Registra una sola volta ogni nuovo GGA, normalmente a 1 Hz.
        fix_timestamp = float(g_data.get("last_update") or 0.0)
        now = time.time()
        if web_replay.sessions:
            web_replay.sample(g_data, rtcm_client.snapshot(), now)
        fix_age = max(0.0, now - fix_timestamp) if fix_timestamp else None
        valid_quality = g_data.get("rtk_status") in ("FIX", "FLOAT", "DGPS", "SINGLE")
        if (
            is_recording
            and g_data["lat"] != 0.0
            and g_data["lon"] != 0.0
            and valid_quality
            and fix_timestamp > last_recorded_fix_timestamp
            and fix_timestamp - last_recorded_fix_timestamp >= 0.9
            and fix_age is not None
            and fix_age <= 3.0
        ):
            rtcm_data = rtcm_client.snapshot()
            recorded_points.append({
                "sample_index": len(recorded_points) + 1,
                "lat": g_data["lat"],
                "lon": g_data["lon"],
                "alt": g_data["alt"],
                "rtk_status": g_data["rtk_status"],
                "satellites": g_data.get("satellites"),
                "fix_timestamp": fix_timestamp,
                "fix_age_seconds": round(fix_age, 3),
                "speed_kmh": g_data.get("speed_kmh", 0.0),
                "course_over_ground_deg": g_data.get("heading", 0.0),
                "imu_yaw_deg": i_data.get("yaw", 0.0),
                "imu_pitch_deg": i_data.get("pitch", 0.0),
                "imu_roll_deg": i_data.get("roll", 0.0),
                "motor_last_command": last_motor_command,
                "motor_command_age_seconds": round(max(0.0, now - last_motor_command_timestamp), 3),
                "motor_trim_pct": motor_trim_pct,
                "motor_left_output_pct": driver_pwr_sx,
                "motor_right_output_pct": driver_pwr_dx,
                "motor_left_pct": pwr_sx,
                "motor_right_pct": pwr_dx,
                "motor_left_us": _motor_us(driver_pwr_sx),
                "motor_right_us": _motor_us(driver_pwr_dx),
                "dry_run": is_dry_run,
                "imu_age_seconds": round(max(0.0, now - i_data["last_update"]), 3) if i_data.get("last_update") else None,
                "rtcm_connected": rtcm_data.get("connected", False),
                "rtcm_bytes_received": rtcm_data.get("bytes_received", 0),
                "rtcm_age_seconds": rtcm_data.get("age_seconds"),
                "timestamp": now
            })
            last_recorded_fix_timestamp = fix_timestamp

        if not ws_clients:
            continue

        us_sx = _motor_us(driver_pwr_sx)
        us_dx = _motor_us(driver_pwr_dx)

        payload = {
            "type": "telemetry",
            "timestamp": int(time.time() * 1000),

            # Dati per la Plancia e per Automatico di recupero
            "gps": {
                "lat": g_data["lat"],
                "lon": g_data["lon"],
                "alt": g_data["alt"],
                "satellites": g_data["satellites"],
                "rtk_status": g_data["rtk_status"],
                "fix_timestamp": g_data["last_update"],
                "speed_kmh": g_data.get("speed_kmh", 0.0),
                "heading": g_data.get("heading", 0.0)
            },
            "imu": {
                "pitch": i_data["pitch"],
                "roll": i_data["roll"],
                "yaw": i_data["yaw"],
                "source": i_data["source"],
                "heading_calibrated": imu.calibrated,
                "heading_deg": compass_heading(i_data, now),
            },
            "motors": {
                # left/right_pct indicano i comandi nominali prima di trim e rampe.
                "left_pct": pwr_sx,
                "right_pct": pwr_dx,
                "trim_pct": motor_trim_pct,
                "driver_left_pct": driver_pwr_sx,
                "driver_right_pct": driver_pwr_dx,
                "left_us": us_sx,
                "right_us": us_dx,
                "dry_run": is_dry_run,
                "last_command": last_motor_command,
                "actuator_available": motors is not None,
                "command_age_seconds": round(max(0.0, now - last_motor_command_timestamp), 3)
            },
            "recorder": {
                "is_recording": is_recording,
                "can_save": has_unsaved_record and not record_save_in_progress,
                "is_saving": record_save_in_progress,
                "capture": filare_capture.status() if filare_capture is not None else None,
                "points_count": len(recorded_points),
                "last_point": (
                    {"lat": recorded_points[-1]["lat"], "lon": recorded_points[-1]["lon"]}
                    if recorded_points else None
                ),
            },
            "replay": {
                "mission": replay_mission,
                "actuation_enabled": False,
                "preview": replay_preview,
            },

            # Compatibilita' per index.html
            "rover": {
                "lat": g_data["lat"],
                "lon": g_data["lon"],
                "alt": g_data["alt"],
                "satellites": g_data["satellites"],
                "rtk_status": g_data["rtk_status"],
                "fix_timestamp": g_data["last_update"],
                "pitch": i_data["pitch"],
                "roll": i_data["roll"],
                "yaw": i_data["yaw"]
            },
            "base": app["base_position"],
            "rtcm": rtcm_client.snapshot()
        }

        route = web_replay.owner.map_track if web_replay.owner is not None else ()
        if route is not displayed_route:
            displayed_route = route
            route_recipients.clear()
        route_recipients.intersection_update(ws_clients)
        route_message = (
            json.dumps({"type": "autopilot_route", "points": displayed_route})
            if ws_clients - route_recipients else None
        )
        raw_json = json.dumps(payload)
        for client in list(ws_clients):
            try:
                if route_message is not None and client not in route_recipients:
                    await client.send_str(route_message)
                    route_recipients.add(client)
                await client.send_str(raw_json)
            except Exception:
                pass


async def poll_base_position(app):
    session = app["base_http_session"]
    state_url = urljoin(BASE_API_URL, "/api/state")
    while True:
        position = MANUAL_BASE_POSITION
        try:
            async with session.get(state_url, allow_redirects=False) as response:
                if response.status == 200:
                    state = await response.json()
                    base = state.get("base") if isinstance(state, dict) else None
                    if isinstance(base, dict) and base.get("available") is True:
                        candidate = base_position(base.get("lat"), base.get("lon"))
                        if candidate["available"]:
                            position = candidate
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            pass
        app["base_position"] = position
        await asyncio.sleep(5)


def map_telemetry_snapshot():
    g_data = gps.get_data()
    i_data = imu.get_data()
    return {
        "lat": g_data["lat"] if g_data["last_update"] else None,
        "lon": g_data["lon"] if g_data["last_update"] else None,
        "alt": g_data["alt"] if g_data["last_update"] else None,
        "satellites": g_data["satellites"],
        "rtk_status": g_data["rtk_status"],
        "fix_timestamp": g_data["last_update"] or None,
        "speed_kmh": g_data.get("speed_kmh", 0.0),
        "heading": g_data.get("heading", 0.0),
        "pitch": i_data.get("pitch", 0.0),
        "roll": i_data.get("roll", 0.0),
        "yaw": i_data.get("yaw", 0.0),
        "rtcm": rtcm_client.snapshot(),
    }


async def rover_uplink_task(app):
    """Send the latest Rover state to the Base for live/offline map display."""
    if not BASE_API_URL:
        print("[BASE] Uplink disattivato: configura BASE_API_URL o BASE_TAILSCALE_HOST.")
        return

    session = app["base_http_session"]
    headers = {"Content-Type": "application/json"}
    if BASE_API_TOKEN:
        headers["Authorization"] = f"Bearer {BASE_API_TOKEN}"

    while True:
        payload = map_telemetry_snapshot()
        try:
            async with session.post(BASE_API_URL, json=payload, headers=headers) as response:
                if response.status >= 400:
                    print(f"[BASE] Uplink HTTP {response.status}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[BASE] Uplink non disponibile: {exc}")
        await asyncio.sleep(1.0)


def hub_status_snapshot():
    data = gps.get_data()
    has_fix = bool(data["last_update"])
    return {
        "gnss": {
            "lat": data["lat"] if has_fix else None,
            "lon": data["lon"] if has_fix else None,
            "rtk_status": data["rtk_status"],
            "fix_timestamp": data["last_update"] or None,
        },
        "rtcm": rtcm_client.snapshot(),
    }


# --- LIFECYCLE APPLICAZIONE ---

async def on_startup(app):
    global motors, video_processes, usb_camera_devices, rtcm_task_handle
    global base_uplink_task_handle, base_state_task_handle
    global hub_reporter, hub_task_handle, pwm_trace_task_handle

    app["base_http_session"] = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3))
    app["base_position"] = MANUAL_BASE_POSITION

    # 1. Rilevamento dinamico ed avvio dei due stream USB su porte 8081/8082
    try:
        subprocess.run(["pkill", "-9", "-f", "ustreamer"], stderr=subprocess.DEVNULL)
        time.sleep(0.3)

        usb_camera_devices = rileva_webcam_usb()
        if not usb_camera_devices:
            print("[WARN] Nessuna webcam USB rilevata per ustreamer.")
        for index, cam_dev in enumerate(usb_camera_devices, start=1):
            port = 8080 + index
            process = open_usb_stream(cam_dev, port, VIDEO_SIZES[0], usb1_capture_fps)
            video_processes[port] = process
            time.sleep(0.2)
            if process.poll() is None:
                print(f"[INFO] Camera USB {index}: stream ustreamer su porta {port} ({cam_dev})")
            else:
                print(f"[WARN] ustreamer camera USB {index} terminato all'avvio ({cam_dev})")
        if usb_camera_devices:
            result = await asyncio.to_thread(apply_camera_image_preset, "balanced")
            level = "INFO" if result["ok"] else "WARN"
            print(f"[{level}] Preset videocamere: {result['detail']}")
    except Exception as e:
        print(f"[WARN] Impossibile avviare ustreamer: {e}")
        video_processes = {}

    if csi_camera is not None:
        csi_camera.start()
    else:
        print("[INFO] Camera CSI disattivata (CSI_CAMERA_ENABLED=0).")

    # 2. Inizializzazione Driver Motori MDDS30
    try:
        motors = MotorDriver(pwm_trace=pwm_trace)
    except Exception as e:
        print(f"[WARN] Impossibile avviare MotorDriver: {e}")
        motors = None

    # 3. Avvio Sensori & Tasks asincroni
    gps.start()
    if BASE_TAILSCALE_HOST:
        rtcm_task_handle = asyncio.create_task(rtcm_client.run())
    base_uplink_task_handle = asyncio.create_task(rover_uplink_task(app))
    asyncio.create_task(watchdog_task())
    if motors:
        pwm_trace_task_handle = asyncio.create_task(pwm_trace_task())
    if BASE_API_URL:
        base_state_task_handle = asyncio.create_task(poll_base_position(app))
    asyncio.create_task(telemetry_broadcaster(app))
    hub_endpoint = os.environ.get("ROVER_HUB_URL", "").strip()
    if hub_endpoint:
        try:
            hub_reporter = await asyncio.to_thread(
                HubReporter, hub_endpoint, os.environ.get("ROVER_HUB_DEVICE_ID", ""),
                os.environ.get("ROVER_HUB_TOKEN", ""),
                os.environ.get("ROVER_HUB_OUTBOX", os.path.join(BASE_DIR, "hub-outbox.sqlite3")),
            )
        except (OSError, sqlite3.Error, ValueError) as exc:
            print(f"[HUB] Invio non avviato ({type(exc).__name__}).")
        else:
            hub_task_handle = asyncio.create_task(hub_reporter.run(hub_status_snapshot))


async def on_shutdown(app):
    if not web_replay.stop("Servizio Rover in arresto"):
        stop_all_motors()
    for session in list(web_replay.sessions):
        await session.socket.close()
    if filare_capture is not None and not record_save_in_progress:
        try:
            await save_current_recording()
        except (OSError, ValueError, RecursionError) as exc:
            print(f"[REC] Salvataggio all'arresto non riuscito ({type(exc).__name__})")


async def on_cleanup(app):
    global motors, video_processes, rtcm_task_handle
    global base_uplink_task_handle, base_state_task_handle
    global hub_reporter, hub_task_handle, pwm_trace_task_handle

    tasks = (base_uplink_task_handle, base_state_task_handle, rtcm_task_handle, hub_task_handle, pwm_trace_task_handle)
    for task in tasks:
        if task:
            task.cancel()
    await asyncio.gather(
        *(task for task in tasks if task),
        return_exceptions=True,
    )
    base_uplink_task_handle = None
    base_state_task_handle = None
    rtcm_task_handle = None
    hub_task_handle = None
    pwm_trace_task_handle = None
    hub_reporter = None

    for process in video_processes.values():
        try:
            process.terminate()
            process.wait(timeout=2)
        except Exception:
            process.kill()
    video_processes = {}

    if csi_camera is not None:
        await asyncio.to_thread(csi_camera.stop)

    gps.stop()
    await app["base_http_session"].close()
    if motors:
        motors.close()
    if pwm_trace:
        samples = list(pwm_trace)
        pwm_trace.clear()
        await asyncio.to_thread(write_pwm_trace, samples)
    for client in list(ws_clients):
        await client.close()


app = web.Application()

# Rotte Pagine Web
app.router.add_get('/healthz', handle_health)
app.router.add_get('/api/map/telemetry', handle_map_telemetry)
app.router.add_get('/api/map/scatter', handle_scatter_samples)
app.router.add_get('/', handle_index)
app.router.add_get('/index.html', handle_index)
app.router.add_get('/vigneto.html', handle_vigneto)
app.router.add_get('/registrazioni.html', handle_vigneto)
app.router.add_get('/impostazioni_widgets.html', handle_widgets)
app.router.add_get('/plancia.html', handle_plancia)
app.router.add_get('/autopilota.html', handle_plancia)
app.router.add_get('/riproduzione.html', handle_riproduzione)
app.router.add_get('/riproduzione.js', handle_riproduzione_js)
app.router.add_get('/api/replay/missions', handle_replay_missions)
app.router.add_post('/api/replay/validate', handle_replay_validation)
app.router.add_post('/api/replay/selection', handle_replay_selection)
app.router.add_get('/api/recordings/mission', handle_mission_download)
app.router.add_get('/api/recordings/artifact/{kind}', handle_recording_artifact)
app.router.add_get('/vineyard.js', handle_vineyard_js)
app.router.add_get('/automatico.html', handle_automatico)
app.router.add_get('/autopilota2.html', handle_autopilota2)
app.router.add_get('/camera/usb1', handle_camera_view)
app.router.add_get('/camera/usb2', handle_camera_view)
app.router.add_get('/camera/csi', handle_camera_view)
app.router.add_get('/camera/ping', handle_camera_ping)
app.router.add_get('/camera/csi/stream', handle_csi_stream)
app.router.add_get('/camera/csi/snapshot', handle_csi_snapshot)
app.router.add_get('/scatter_analysis.html', handle_scatter_analysis)
app.router.add_get('/runtime-config.js', handle_runtime_config)

# Rotta WebSocket
app.router.add_get('/ws', ws_handler)
app.router.add_get('/ws/autopilota2', autopilota2_ws_handler)
app.router.add_get('/ws/hub', hub_ws_handler)

# File statici
if os.path.exists(STATIC_DIR):
    app.router.add_static('/static/', path=STATIC_DIR, name='static')

app.on_startup.append(on_startup)
app.on_shutdown.append(on_shutdown)
app.on_cleanup.append(on_cleanup)

if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("   SERVER TELEMETRIA, VIDEO E CONTROLLO TERMINATOR ATTIVO")
    print("   Mappa Live:         http://100.73.187.83:8080")
    print("   Plancia:           http://100.73.187.83:8080/plancia.html")
    print("   Recupero:          http://100.73.187.83:8080/automatico.html")
    print("   Video + Ping USB 1: http://100.73.187.83:8080/camera/usb1")
    print("   Video + Ping USB 2: http://100.73.187.83:8080/camera/usb2")
    if CSI_CAMERA_ENABLED:
        print("   Video + Ping CSI:   http://100.73.187.83:8080/camera/csi")
    print("   Watchdog:           1.0s Fail-Safe")
    print("=" * 60 + "\n")
    if os.environ.get("LISTEN_PID") == str(os.getpid()):
        count = os.environ.get("LISTEN_FDS")
        if count not in ("1", "2"):
            raise RuntimeError("Attesi i socket di ascolto da systemd")
        with ExitStack() as stack:
            listeners = [stack.enter_context(socket.socket(fileno=fd)) for fd in range(3, 3 + int(count))]
            for listener in listeners:
                os.set_inheritable(listener.fileno(), False)
            web.run_app(app, sock=listeners)
    else:
        web.run_app(app, host='0.0.0.0', port=8080)
