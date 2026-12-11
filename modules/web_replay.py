"""Supervised replay over the HP's existing control WebSocket."""

import asyncio
from collections import deque
from contextlib import contextmanager, suppress
from dataclasses import dataclass
import json
import math
from pathlib import Path
import time
from uuid import uuid4

from modules.follow_route import (
    HOLD_TIMEOUT_S, PERIOD_S, READY_TIMEOUT_S, REJOIN_STATIONARY_TIMEOUT_S,
    RTK_RECOVERY_TIMEOUT_S, SUPERVISED_LOOKAHEAD_M,
    RouteStop, RoverFollower, angle_delta, replay_parameter_spec, replay_parameters,
)
from modules.geofence_store import load_geofence, normalize_geofence
from modules.pure_pursuit import latlon_to_local_xy
from modules.replay_log import ReplayLog
from modules.route_replay import MAX_FIX_AGE_S, WEB_LOOKAHEAD_M, RouteReplay, _finite, sample_age, sensor_checks
from modules.witmotion import MAX_AGE_S as COMPASS_MAX_AGE_S, compass_heading


PROTOCOL = "terminator-replay-v3"
WEB_ENTRY_RADIUS_M = 5.0
MEASURE_SECONDS = 10
CALIBRATION_SECONDS = 120
PRESENCE_EXPIRED = "Comando di presenza operatore scaduto"
PRESENCE_CONNECTION_LOST = "Connessione con l’operatore interrotta"
GUIDANCE_VIEW_PERIOD_S = 0.4
TRACE_BUFFER_SIZE = 256
WEB_REPLAY_HOLD_TIMEOUT_S = 4.0
WEB_REPLAY_REPLY_TIMEOUT_S = 1.5
WEB_REPLAY_RECOVERY_S = 5.0
PRESENCE_RECOVERING = "Supervisione in attesa. Tentativo di riconnessione"
HP_RECOVERING = "Server HP non raggiungibile. Tentativo di riconnessione"
PRESENCE_HISTORY_SIZE = 12
RESUME_CACHE_SECONDS = 600
RESUME_CACHE_LIMIT = 6
HUB_SELECTION_SECONDS = 1800
HUB_SELECTION_LIMIT = 8
MANUAL_COMMANDS = {"forward": (45, 45), "reverse": (-40, -40), "left": (0, 40), "right": (40, 0)}
MANUAL_RAMP_STEP = 4


@contextmanager
def check(checks, name, success):
    try:
        yield
    except (RouteStop, AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError) as exc:
        checks[name] = {"ok": False, "detail": str(exc)}
        if isinstance(exc, RouteStop) and exc.checks:
            checks.update(exc.checks)
        raise
    checks[name] = {"ok": True, "detail": success}


def snapshot_checks(gps, rtcm, now, **sensor_limits):
    checks = sensor_checks(gps.get("rtk_status"), sample_age(now, gps.get("last_update")),
                           rtcm.get("connected"), rtcm.get("age_seconds"), None, **sensor_limits)
    checks.pop("imu")
    return checks


def snapshot_valid(gps, rtcm, now):
    return all(check["ok"] for check in snapshot_checks(gps, rtcm, now).values())


def trace_sample(follower, snapshot, pwm, plan, index, *, use_compass):
    gps, imu, _, now = snapshot
    lat, lon, fix = gps.get("lat"), gps.get("lon"), gps.get("last_update")
    lat = lat if type(lat) in (float, int) and abs(lat) <= 90 else None
    lon = lon if type(lon) in (float, int) and abs(lon) <= 180 else None
    age = sample_age(now, fix)
    fix_valid = (lat is not None and lon is not None and gps.get("rtk_status") == "FIX"
                 and age is not None and 0 <= age <= follower.sensor_limits.get("fix_max_age_s", MAX_FIX_AGE_S))
    heading = None
    with suppress(ValueError, TypeError, KeyError):
        if use_compass:
            heading = compass_heading(imu, now, max_age_s=follower.parameters.get("compass_max_age_s", COMPASS_MAX_AGE_S))
        else:
            heading = (90 - follower.heading_deg(imu)) % 360
    return {"sequence": index, "timestamp": now, "lat": lat, "lon": lon,
            "fix_timestamp": fix if age is not None else None, "fix_valid": fix_valid,
            "rtk_status": gps.get("rtk_status"), "heading_deg": heading, "pwm": pwm,
            "phase": plan.get("phase"), "cross_track_error_m": plan.get("cross_track_error_m"),
            "progress_m": follower.ordered.progress if follower.ordered is not None else None,
            "recovery": plan.get("recovery")}


def measured_heading(samples):
    if len(samples) < 5:
        raise ValueError("Campioni RTK FIX in avanti insufficienti")
    first, last = samples[0], samples[-1]
    points = [latlon_to_local_xy(sample["lat"], sample["lon"], first["lat"], first["lon"])
              for sample in samples]
    east, north = points[-1]
    length = math.hypot(east, north)
    if length < 1:
        raise ValueError("Spostamento insufficiente: serve almeno un metro")
    if any(abs(x * north - y * east) / length > 0.15 for x, y in points):
        raise ValueError("Spostamento non rettilineo: ripeti la misura")
    return math.degrees(math.atan2(north, east)), last


def build_follower(data, reference, profile_path, fence_path, checks=None, *, resume_from_m=None, use_compass=False,
                   join_nearby=False, confirm_faults=False, hub_selection=False):
    if checks is None:
        checks = {}
    fence_status = ("Perimetro approvato in Gestione HP" if hub_selection
                    else "Perimetri di bordo e di riproduzione verificati")
    with check(checks, "fence", fence_status):
        selected_fence = normalize_geofence(data.get("geofence"))
        local_fence = selected_fence if hub_selection else load_geofence(fence_path.parent, fence_path.name)
    with check(checks, "profile", "Profilo motori e margine di arresto verificati"):
        profile = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        if not isinstance(profile, dict):
            raise ValueError("Profilo di guida non valido")
        if _finite(profile.get("clearance_m"), "margine di arresto") < 0.75:
            raise ValueError("Margine di arresto inferiore al minimo del geofence")
        parameters = replay_parameters(profile, data.get("parameters", {}), supervised=True)
        clearance = parameters["clearance_m"]
    with check(checks, "mission", "Geometria compatibile con il margine del profilo"):
        route = build_route(data, local_fence, clearance, None if hub_selection else selected_fence,
                            lookahead=parameters["lookahead_m"])
    with check(checks, "profile", f"Profilo motori verificato · margine {clearance:g} m"):
        return RoverFollower(route, profile, approach_reference=reference, straight=True,
                             entry_radius=WEB_ENTRY_RADIUS_M, allow_loop=True, adaptive=True,
                             resume_from_m=resume_from_m, gnss_heading_only=True, use_compass=use_compass,
                             join_nearby=join_nearby, confirm_faults=confirm_faults, parameters=parameters, supervised=True)


def build_route(data, local_fence, clearance, selected_fence, *, lookahead=WEB_LOOKAHEAD_M):
    mission = data.get("mission")
    if (not isinstance(mission, dict) or not isinstance(mission.get("points"), list)
            or any(not isinstance(point, dict) for point in mission["points"])):
        raise ValueError("Missione non valida")
    return RouteReplay(mission, local_fence, lookahead_m=lookahead, margin_m=clearance,
                       selected_geofence=selected_fence)


def parameter_capability(profile_path):
    profile = json.loads(profile_path.read_text(encoding="utf-8-sig"))
    motor = profile["motor_calibration"]
    # Older HP pages render only the inputs they know and iterate over every legacy field.
    fields = replay_parameter_spec(profile, extended=False, supervised=True)
    additional = {key: value for key, value in replay_parameter_spec(profile, supervised=True).items() if key not in fields}
    return {"fields": fields, "additional_fields": additional, "fixed_lookahead_m": SUPERVISED_LOOKAHEAD_M,
            "pivot_progress_timeout": True, "limits": {
        "pwm_min": motor.get("min_pct", 0), "pwm_max": motor.get("max_pct", 40),
        "ramp_pct_per_s": motor.get("ramp_pct_per_s", 20), "clearance_m": profile["clearance_m"],
    }}


def guidance_view_frame(ordered, progress, pose, heading, connector, plan):
    start = max(0.0, progress - 6.0)
    finish = progress + 12.0 if ordered.cyclic else min(ordered.length, progress + 12.0)
    count = max(1, math.ceil((finish - start) / 0.20))

    def pair(point):
        return [round(point[0], 3), round(point[1], 3)]

    track = [pair(ordered.point_at(start + (finish - start) * i / count)) for i in range(count + 1)]
    target = plan.get("target")
    return {
        "track": track,
        "connector": [pair(point) for point in connector] if connector else [],
        "pose": pair(pose),
        "heading_deg": round(heading, 2),
        "target": [target["x_east_m"], target["y_north_m"]] if target else None,
        "curvature": plan.get("command_curvature_1pm"),
        "heading_source": plan.get("heading_source"),
        "cross_track_error_m": plan.get("cross_track_error_m"),
        "boundary_clearance_m": plan.get("boundary_clearance_m"),
        "goal_distance_m": plan.get("goal_distance_m"),
        "remaining_route_m": plan.get("remaining_route_m"),
        "phase": plan["phase"],
        "lookahead_m": plan.get("lookahead_m"),
        "remaining_m": round(ordered.remaining(progress), 2),
        "repeat_loop": ordered.cyclic,
    }


@dataclass(frozen=True)
class ResumeCheckpoint:
    data: dict
    progress: float
    reference: tuple
    interruptions: int
    expires_at: float
    reconnect_until: float = 0.0
    stop_generation: int = -1
    mission_deadline: float = math.inf


class ReplaySession:
    def __init__(self, socket):
        self.socket = socket
        self.started_measurement = None
        self.measurement_failure = None
        self.samples = []
        self.reference = None
        self.measurement_task = None
        self.stop_reason = None
        self.task = None
        self.checks = {}
        self.replay_input = None
        self.resume_progress = None
        self.resume_reference = None
        self.interruptions = 0
        self.resume_key = uuid4().hex
        self.guidance_input = None
        self.guidance_frame = None
        self.allow_presence_recovery = False
        self.reconnect_until = 0.0
        self.reconnect_generation = -1
        self.reconnect_mission_deadline = math.inf
        self.reset_presence()

    def reset_presence(self):
        self.challenge = self.last_hold = None
        self.presence_sent = 0
        self.presence_accepted = 0
        self.presence_late = 0
        self.presence_unmatched = 0
        self.presence_last_rtt = None
        self.presence_confirmed_at = None
        self.unanswered_after = -math.inf
        self.hp_link_available = True
        self.pending_presence_pause = False
        self.presence_history = deque(maxlen=PRESENCE_HISTORY_SIZE)

    async def status(self, state, detail, **extra):
        await asyncio.wait_for(self.socket.send_json({
            "type": "replay_control", "state": state, "detail": detail, **extra,
        }), timeout=0.25)

    def request_presence(self, now):
        if self.challenge is not None:
            if now - self.challenge[1] <= WEB_REPLAY_REPLY_TIMEOUT_S:
                return None
            self.unanswered_after = self.challenge[1]
            self.pending_presence_pause = True
            previous = self.presence_history[-1]
            if previous["outcome"] == "pending":
                previous["outcome"] = "no_reply_before_retry"
        challenge = uuid4().hex
        self.challenge = (challenge, now)
        self.presence_sent += 1
        self.presence_history.append({"sequence": self.presence_sent, "sent_at": now,
                                      "challenge": challenge, "outcome": "pending"})
        return challenge

    def presence_unanswered(self, now):
        return (not self.hp_link_available or self.last_hold < self.unanswered_after or
                self.challenge is not None and now - self.challenge[1] > WEB_REPLAY_REPLY_TIMEOUT_S)

    def accept_hold(self, challenge, now, *, reply_timeout=HOLD_TIMEOUT_S / 2, browser=None):
        if self.stop_reason is not None:
            return
        attempt = next((entry for entry in reversed(self.presence_history)
                        if entry["challenge"] == challenge), None)
        if self.challenge is None or challenge != self.challenge[0]:
            self.presence_unmatched += 1
            if attempt is not None and attempt["outcome"] == "no_reply_before_retry":
                self.record_presence_reply(attempt, now, "reply_after_retry", browser)
            return
        _, issued = self.challenge
        rtt = now - issued
        if 0 <= rtt <= reply_timeout:
            self.last_hold = issued
            self.presence_confirmed_at = now
            self.challenge = None
            self.presence_accepted += 1
            self.presence_last_rtt = rtt
            if attempt is not None:
                self.record_presence_reply(attempt, now, "accepted", browser)
        else:
            self.presence_late += 1
            self.unanswered_after = issued
            self.pending_presence_pause = True
            if attempt is not None:
                self.record_presence_reply(attempt, now, "late", browser)

    @staticmethod
    def record_presence_reply(attempt, now, outcome, browser):
        attempt.update(outcome=outcome, rtt_ms=round((now - attempt["sent_at"]) * 1000))
        if not isinstance(browser, dict):
            return
        received = {}
        if browser.get("visibility") in ("visible", "hidden"):
            received["visibility"] = browser["visibility"]
        for key in ("receive_gap_ms", "dispatch_ms", "buffered_bytes"):
            value = browser.get(key)
            if type(value) is int and 0 <= value <= 2**31 - 1:
                received[key] = value
        if received:
            attempt["browser"] = received

    def presence_diagnostics(self, now):
        return {
            "sent": self.presence_sent,
            "accepted": self.presence_accepted,
            "late": self.presence_late,
            "unmatched": self.presence_unmatched,
            "last_rtt_ms": None if self.presence_last_rtt is None else round(self.presence_last_rtt * 1000),
            "last_valid_age_ms": None if self.last_hold is None else round((now - self.last_hold) * 1000),
            "reply_timeout_ms": round(WEB_REPLAY_REPLY_TIMEOUT_S * 1000),
            "hold_timeout_ms": round(WEB_REPLAY_HOLD_TIMEOUT_S * 1000),
            **({"recovery_timeout_ms": round(WEB_REPLAY_RECOVERY_S * 1000),
                "hp_link_available": self.hp_link_available} if self.allow_presence_recovery else {}),
            "recent_requests": [
                {**{k: v for k, v in attempt.items() if k not in ("challenge", "sent_at")},
                 "sent_age_ms": round((now - attempt["sent_at"]) * 1000)}
                for attempt in self.presence_history
            ],
        }


class WebReplay:
    def __init__(self, snapshot, motion_state, drive, neutral, *, profile_path, fence_path, manual_drive=None, log_dir=None, use_compass=False):
        self.snapshot = snapshot
        self.use_compass = use_compass
        self.motion_state = motion_state
        self.drive = drive
        self.neutral = neutral
        self.manual_drive = manual_drive
        self.profile_path = Path(profile_path)
        self.fence_path = Path(fence_path)
        self.log_dir = Path(log_dir) if log_dir is not None else None
        self.owner = None
        self.manual_owner = None
        self.manual_task = None
        self.sessions = set()
        self.stop_generation = 0
        self.resume_cache = {}
        self.hub_selections = {}

    def store_hub_selection(self, mission, geofence):
        now = time.monotonic()
        self.hub_selections = {
            key: value for key, value in self.hub_selections.items() if value[0] > now
        }
        if len(self.hub_selections) >= HUB_SELECTION_LIMIT:
            del self.hub_selections[next(iter(self.hub_selections))]
        key = uuid4().hex
        self.hub_selections[key] = (now + HUB_SELECTION_SECONDS, mission, geofence)
        return key

    def prune_checkpoints(self, now):
        for key in tuple(self.resume_cache):
            if self.resume_cache[key].expires_at <= now:
                del self.resume_cache[key]

    def park_checkpoint(self, session, now, reconnect_until=0.0, mission_deadline=math.inf):
        self.resume_cache.pop(session.resume_key, None)
        if session.replay_input is None or session.resume_progress is None or session.resume_reference is None:
            return
        self.prune_checkpoints(now)
        self.resume_cache[session.resume_key] = ResumeCheckpoint(
            session.replay_input, session.resume_progress, session.resume_reference, session.interruptions,
            now + RESUME_CACHE_SECONDS,
            reconnect_until, self.stop_generation, mission_deadline,
        )
        if len(self.resume_cache) > RESUME_CACHE_LIMIT:
            del self.resume_cache[next(iter(self.resume_cache))]

    def restore_checkpoint(self, session, key, now, *, reconnect=False):
        if not isinstance(key, str) or len(key) != 32 or session.replay_input is not None:
            return False
        if self.owns_motors:
            return False
        self.prune_checkpoints(now)
        checkpoint = self.resume_cache.get(key)
        if checkpoint is None:
            return False
        if reconnect and (now >= checkpoint.reconnect_until or self.stop_generation != checkpoint.stop_generation):
            return False
        del self.resume_cache[key]
        for previous in self.sessions:
            if previous.resume_key == key:
                previous.replay_input = None
                previous.resume_progress = previous.resume_reference = None
                break
        session.replay_input = checkpoint.data
        session.resume_progress = checkpoint.progress
        session.resume_reference = checkpoint.reference
        session.interruptions = checkpoint.interruptions
        if reconnect:
            session.resume_key = key
            session.reconnect_until = checkpoint.reconnect_until
            session.reconnect_generation = checkpoint.stop_generation
            session.reconnect_mission_deadline = checkpoint.mission_deadline
        self.resume_cache[session.resume_key] = checkpoint
        return True

    def stop(self, reason):
        self.stop_generation += 1
        if self.owner is not None and self.owner.stop_reason is None:
            self.owner.stop_reason = reason
            self.neutral()
        manual_active = self.stop_manual(reason)
        return self.owner is not None or manual_active

    def disconnect(self, session, reason):
        if self.owner is session and session.stop_reason is None:
            session.stop_reason = reason
            self.neutral()

    async def wait_for_motor_release(self):
        deadline = time.monotonic() + 2.0
        while self.owns_motors and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        return not self.owns_motors

    @property
    def owns_motors(self):
        return self.owner is not None or self.manual_owner is not None

    def stop_manual(self, reason):
        session = self.manual_owner
        if session is None:
            return False
        if session.stop_reason is None:
            session.stop_reason = reason
            self.neutral()
        return True

    def invalidate_heading(self):
        self.stop_generation += 1
        for session in self.sessions:
            session.reference = None
            if session.resume_reference is not None:
                session.resume_reference[1]["heading_timestamp"] = 0
        for checkpoint in self.resume_cache.values():
            checkpoint.reference[1]["heading_timestamp"] = 0

    def arm_manual(self, session, direction):
        if not isinstance(direction, str) or direction not in MANUAL_COMMANDS:
            raise RouteStop("Direzione manuale non valida")
        if self.owns_motors:
            raise RouteStop("Trazione già in uso")
        if any(other.measurement_task is not None and not other.measurement_task.done()
               for other in self.sessions):
            raise RouteStop("Attendi la conferma della posa ferma")
        if session.started_measurement is not None and direction != "forward":
            raise RouteStop("Durante la misura è disponibile solo la marcia in avanti")
        left, right, available = self.motion_state()
        if self.manual_drive is None or not available or left or right:
            raise RouteStop("Ferma il Rover e verifica che la trazione reale sia disponibile")
        self.invalidate_heading()
        self.manual_owner = session
        session.stop_reason = None
        session.reset_presence()
        self.manual_task = asyncio.create_task(self.run_manual(session, MANUAL_COMMANDS[direction]))

    async def run_manual(self, session, target):
        first_deadline = time.monotonic() + HOLD_TIMEOUT_S
        command = (0, 0)
        reason = "Comando manuale rilasciato"
        try:
            while not session.stop_reason and not session.socket.closed:
                tick = time.monotonic()
                last_hold = session.last_hold
                waiting_expired = last_hold is None and tick > first_deadline
                hold_expired = last_hold is not None and tick - last_hold > HOLD_TIMEOUT_S
                if waiting_expired or hold_expired:
                    reason = "Presenza manuale scaduta"
                    break
                if session.challenge is None or tick - session.challenge[1] > HOLD_TIMEOUT_S / 2:
                    session.challenge = (uuid4().hex, tick)
                    await session.status("manual_presence", "", challenge=session.challenge[0])
                if session.stop_reason or session.socket.closed:
                    break
                if session.last_hold is not None and time.monotonic() - session.last_hold <= HOLD_TIMEOUT_S:
                    if not self.motion_state()[2]:
                        reason = "Trazione reale disabilitata"
                        break
                    command = tuple(max(old - MANUAL_RAMP_STEP, min(old + MANUAL_RAMP_STEP, goal))
                                    for old, goal in zip(command, target))
                    self.manual_drive(*command)
                await asyncio.sleep(PERIOD_S)
        except (ConnectionError, asyncio.TimeoutError):
            reason = "Collegamento manuale interrotto"
        except Exception as exc:
            reason = "Errore nel comando manuale"
            print(f"[REPLAY] {type(exc).__name__}: {exc}", flush=True)
        finally:
            try:
                self.neutral()
            finally:
                self.manual_owner = None
                self.manual_task = None
        if not session.socket.closed:
            with suppress(ConnectionError, asyncio.TimeoutError):
                await session.status("manual_stopped", session.stop_reason or reason)

    def sample(self, gps, rtcm, now):
        if not self.sessions:
            return
        left, right, available = self.motion_state()
        tick = time.monotonic()
        for session in self.sessions:
            start = session.started_measurement
            if start is None or tick - start > MEASURE_SECONDS + PERIOD_S:
                continue
            checks = snapshot_checks(gps, rtcm, now)
            failure = next((check["detail"] for check in checks.values() if not check["ok"]), None)
            if self.owner is not None or self.manual_owner not in (None, session) or not available:
                failure = "Trazione non disponibile per la misura"
            elif left < 0 or right < 0:
                failure = "La misura richiede la marcia in avanti"
            if failure is not None:
                session.measurement_failure = failure
                session.started_measurement = None
                session.samples.clear()
                continue
            if left <= 0 or right <= 0 or gps["last_update"] < now - (tick - start):
                continue
            if session.samples and gps["last_update"] <= session.samples[-1]["fix_timestamp"]:
                continue
            session.samples.append({
                "lat": gps["lat"], "lon": gps["lon"], "fix_timestamp": gps["last_update"],
            })

    def align(self, follower, checks):
        checks["alignment"] = {"ok": None, "detail": "Da verificare dopo la conferma della posa"}
        left, right, available = self.motion_state()
        gps, imu, rtcm, now = self.snapshot()
        sensors = snapshot_checks(gps, rtcm, now, **follower.sensor_limits)
        checks.update(sensors)
        missing = [check["detail"] for check in sensors.values() if not check["ok"]]
        if missing:
            raise RouteStop(". ".join(missing))

        with check(checks, "position", "Rover fermo e posizione confermata"):
            if not available or left or right:
                raise RouteStop("Ferma il Rover e verifica che la trazione reale sia disponibile")
        anchor = follower.approach_reference[1]
        heading_timestamp = anchor.get("heading_timestamp", anchor["fix_timestamp"])
        age = now - heading_timestamp
        drift, _ = follower.reference_pose_delta(gps, imu)
        position_detail = f"Spostamento GNSS {drift:.2f} m (limite 0,50 m)"
        errors = []
        if drift > 0.5:
            errors.append(position_detail)
        checks["position"] = {"ok": drift <= 0.5, "detail": position_detail,
                              "actual": drift, "max": 0.5, "unit": "m"}
        if not 0 <= age <= CALIBRATION_SECONDS:
            detail = (f"Riferimento orientamento GNSS scaduto: età {age:.1f} s (limite {CALIBRATION_SECONDS} s)"
                      if heading_timestamp else "Orientamento GNSS da rimisurare dopo la guida manuale")
            errors.append(detail)
            checks["orientation"] = {"ok": False, "detail": detail, "actual": age if heading_timestamp else None,
                                     "min": 0, "max": CALIBRATION_SECONDS, "unit": "s"}
        else:
            checks["orientation"] = {"ok": True, "detail": f"Direzione GNSS confermata · età {age:.1f} s"}
        if errors:
            raise RouteStop(". ".join(errors) + ". Valida di nuovo la posa.")
        if self.use_compass:
            with check(checks, "orientation", "Bussola WT9011DCL verificata"):
                follower._compass_yaw(imu, now)
        with check(checks, "alignment", "Raccordo o ingresso in traccia verificato"):
            guidance = follower.align(gps, imu, rtcm, now)
        return guidance, gps, CALIBRATION_SECONDS - age

    async def confirm_stopped_pose(self, heading, moving, socket):
        deadline = time.monotonic() + 25
        stopped_since = None
        previous = None
        while time.monotonic() < deadline:
            if socket.closed:
                raise RouteStop("Connessione chiusa durante la misura")
            gps, imu, rtcm, now = self.snapshot()
            left, right, available = self.motion_state()
            if self.owner is not None or not available or left < 0 or right < 0:
                raise RouteStop("Arresta la trazione manuale e ripeti la misura in avanti")
            if left or right or not snapshot_valid(gps, rtcm, now):
                stopped_since = previous = None
            else:
                if stopped_since is None:
                    stopped_since = now
                stamp = gps["last_update"]
                if stamp >= stopped_since and (previous is None or stamp > previous["last_update"]):
                    if previous is not None and math.hypot(*latlon_to_local_xy(
                            gps["lat"], gps["lon"], previous["lat"], previous["lon"])) <= 0.15:
                        east, north = latlon_to_local_xy(gps["lat"], gps["lon"], moving["lat"], moving["lon"])
                        angle = math.radians(heading)
                        lateral = abs(-east * math.sin(angle) + north * math.cos(angle))
                        forward = east * math.cos(angle) + north * math.sin(angle)
                        if lateral > 0.30 or not -0.2 <= forward <= 2:
                            raise RouteStop(f"Spostamento GNSS durante l’arresto ({forward:.2f} m avanti, "
                                            f"{lateral:.2f} m di lato). Ripeti la misura")
                        if self.use_compass:
                            compass = compass_heading(imu, now)
                            if compass is None:
                                raise RouteStop("Bussola WT9011DCL assente, scaduta o da calibrare")
                            if abs(angle_delta(90 - compass - heading)) > 15:
                                raise RouteStop("Bussola e GNSS discordano di oltre 15° durante la misura in rettilineo")
                        return {**gps, "fix_timestamp": stamp}
                    previous = gps
            await asyncio.sleep(PERIOD_S)
        raise RouteStop("Posa ferma non confermata: servono due FIX consecutivi con i motori a zero")

    async def finish_measurement(self, session):
        try:
            heading, moving = measured_heading(session.samples)
            await session.status("settling", "Ferma il Rover. Attendo due nuovi FIX a motori fermi")
            anchor = await self.confirm_stopped_pose(heading, moving, session.socket)
            session.reference = (heading, anchor)
            await session.status("measured", "Orientamento acquisito a bordo", calibration={
                "heading_deg": (90 - heading) % 360,
                "lat": anchor["lat"], "lon": anchor["lon"],
                "fix_timestamp": anchor["fix_timestamp"],
            })
        except (RouteStop, KeyError, TypeError, ValueError) as exc:
            if not session.socket.closed:
                await session.status("blocked", str(exc))
        except (ConnectionError, asyncio.TimeoutError):
            await session.socket.close()

    async def confirm_resume_stationary(self, session, *, deadline=None, sensor_limits=None):
        deadline = time.monotonic() + 5.0 if deadline is None else deadline
        requested = time.time()
        previous = None
        while time.monotonic() < deadline:
            if self.owner is session and session.stop_reason:
                raise RouteStop(session.stop_reason)
            if session.socket.closed:
                raise RouteStop("Connessione chiusa durante la verifica di ripresa")
            gps, _, rtcm, now = self.snapshot()
            left, right, available = self.motion_state()
            sensors = snapshot_checks(gps, rtcm, now, **(sensor_limits or {}))
            session.checks.update(sensors)
            if available and left == right == 0 and all(sensor["ok"] for sensor in sensors.values()):
                stamp = gps["last_update"]
                if stamp >= requested and (previous is None or stamp > previous["last_update"]):
                    if previous is not None and math.hypot(*latlon_to_local_xy(
                            gps["lat"], gps["lon"], previous["lat"], previous["lon"])) <= 0.15:
                        return gps
                    previous = gps
            else:
                previous = None
            await asyncio.sleep(PERIOD_S)
        raise RouteStop("Posa non confermata: servono due FIX a motori fermi")

    async def prepare(self, session, data, *, resume=False, join_nearby=False, stationary_compass=False,
                      reconnect_until=None):
        if self.owns_motors:
            raise RouteStop("È già in corso una riproduzione")
        generation = self.stop_generation
        record_trace = data.get("record_trace") is True
        reference = session.reference
        stationary_compass = self.use_compass and stationary_compass
        progress = None
        if resume:
            progress = session.resume_progress
            checkpoint_reference = session.resume_reference
            if session.replay_input is None or progress is None or checkpoint_reference is None:
                raise RouteStop("Non c'è una corsa interrotta da riprendere", recovery_action="join_nearby")
            data = session.replay_input
            with check(session.checks, "position", "Due nuovi FIX confermati a motori fermi"):
                stopped = await self.confirm_resume_stationary(session, deadline=reconnect_until)
            heading, checkpoint = checkpoint_reference
            if stationary_compass or reference is None or checkpoint["fix_timestamp"] > reference[1]["fix_timestamp"]:
                east, north = latlon_to_local_xy(stopped["lat"], stopped["lon"], checkpoint["lat"], checkpoint["lon"])
                angle = math.radians(heading)
                forward = east * math.cos(angle) + north * math.sin(angle)
                lateral = abs(-east * math.sin(angle) + north * math.cos(angle))
                if lateral > 0.30 or not -0.2 <= forward <= 2:
                    advice = "Usa Aggancia da qui." if stationary_compass else "Ripeti la misura GNSS."
                    detail = f"Posa di ripresa cambiata ({forward:.2f} m avanti, {lateral:.2f} m di lato). {advice}"
                    session.checks["orientation"] = {"ok": False, "detail": detail}
                    if lateral > 0.30:
                        session.checks["resume_lateral_m"] = {"ok": False, "detail": detail, "actual": lateral,
                                                              "max": 0.30, "unit": "m"}
                    if not -0.2 <= forward <= 2:
                        session.checks["resume_forward_m"] = {"ok": False, "detail": detail, "actual": forward,
                                                              "min": -0.2, "max": 2.0, "unit": "m"}
                    raise RouteStop(detail, recovery_action="join_nearby" if stationary_compass else None)
                reference = (heading, {
                    "lat": stopped["lat"], "lon": stopped["lon"], "fix_timestamp": stopped["last_update"],
                    "heading_timestamp": checkpoint.get("heading_timestamp", checkpoint["fix_timestamp"]),
                })
        elif stationary_compass:
            with check(session.checks, "position", "Due nuovi FIX confermati a motori fermi"):
                stopped = await self.confirm_resume_stationary(session)
        if "parameters" in data and (not stationary_compass or "hub_selection" not in data):
            raise RouteStop("Per usare un set di prova serve una selezione HP e una posa confermata a motori fermi")
        if stationary_compass:
            with check(session.checks, "orientation", "Bussola WT9011DCL verificata"):
                _, imu, _, now = self.snapshot()
                heading = compass_heading(imu, now)
                if heading is None:
                    raise RouteStop("Bussola WT9011DCL assente, scaduta o da calibrare")
                reference = (90 - heading, {
                    "lat": stopped["lat"], "lon": stopped["lon"], "fix_timestamp": stopped["last_update"],
                    "heading_timestamp": imu["last_update"],
                })
        with check(session.checks, "orientation", "Orientamento acquisito a bordo"):
            if reference is None:
                raise RouteStop("Misura prima l’orientamento GNSS")
        hub_selection = "hub_selection" in data
        if hub_selection:
            key = data["hub_selection"]
            selection = self.hub_selections.get(key) if isinstance(key, str) else None
            with check(session.checks, "fence", "Selezione HP disponibile"):
                if selection is None or selection[0] <= time.monotonic():
                    raise RouteStop("Selezione HP scaduta. Conferma di nuovo la traccia e il geofence in Gestione")
            _, mission, geofence = selection
            approved = {"hub_selection": key, "mission": mission, "geofence": geofence}
            if "parameters" in data:
                approved["parameters"] = data["parameters"]
            data = approved
        follower = await asyncio.to_thread(build_follower, data, reference, self.profile_path,
                                           self.fence_path, session.checks, resume_from_m=progress,
                                           use_compass=self.use_compass, join_nearby=join_nearby,
                                           confirm_faults=self.use_compass, hub_selection=hub_selection)
        if self.owns_motors or generation != self.stop_generation:
            raise RouteStop("Preparazione interrotta. Avvia una nuova validazione")
        if reconnect_until is not None and time.monotonic() >= reconnect_until:
            raise RouteStop(PRESENCE_EXPIRED)
        if reconnect_until is not None and time.monotonic() >= session.reconnect_mission_deadline:
            raise RouteStop("Tempo massimo della prova raggiunto")
        run_seconds = follower.run_seconds
        guidance, gps, remaining = await asyncio.to_thread(self.align, follower, session.checks)
        if self.owns_motors or generation != self.stop_generation:
            raise RouteStop("Preparazione interrotta. Avvia una nuova validazione")
        approach = None
        if follower.approaching:
            route = follower.mission_route
            approach = [[gps["lat"], gps["lon"]], *(
                list(route.latlon_at(point)) for point in follower.route.path[1:]
            )]
        validation = {"points_count": len(follower.mission_route.path),
                      "length_m": round(follower.mission_route.length_m, 2), "loop": follower.loop,
                      "repeat_loop": follower.repeat_loop,
                      "entry_radius_m": follower.entry_tolerance if follower.entry_progress is not None else follower.approach_goal,
                      "join_progress_m": follower.join_progress_m,
                      "approach": approach, "guidance": guidance, "resumed": resume,
                      "remaining_seconds": remaining, "parameters": follower.parameters}
        if not resume:
            if "parameters" in data:
                data["parameters"] = follower.parameters
            self.resume_cache.pop(session.resume_key, None)
            session.replay_input = data
            session.resume_progress = session.resume_reference = None
            session.interruptions = 0
        self.stop_generation += 1
        self.owner = session
        self.resume_cache.pop(session.resume_key, None)
        session.stop_reason = None
        session.reset_presence()
        session.task = asyncio.create_task(self.run(session, follower, run_seconds, validation,
                                                   record_trace=record_trace, reconnect_until=reconnect_until,
                                                   mission_deadline=session.reconnect_mission_deadline
                                                   if reconnect_until is not None else math.inf))

    async def run(self, session, follower, run_seconds, validation=None, *, record_trace=False,
                  reconnect_until=None, mission_deadline=math.inf):
        stop_generation = self.stop_generation
        validity = validation["remaining_seconds"] if validation else READY_TIMEOUT_S
        parameters = (validation or {}).get("parameters")
        deadline = time.monotonic() + min(READY_TIMEOUT_S, validity)
        if reconnect_until is not None:
            deadline = min(deadline, reconnect_until)
        last_step = None
        view_task = None
        presence_task = None
        run_log = None
        trace_buffer = deque(maxlen=TRACE_BUFFER_SIZE) if record_trace else None
        trace_task = None
        trace_count = 0
        trace_last_snapshot = None
        incidents = []
        last_incident = None
        last_snapshot = None
        last_fix_at = None
        last_command = (0, 0)
        recovery_action = None
        presence_pause_at = None
        stationary_task = None
        last_alert_at = None
        session.guidance_input = session.guidance_frame = session.drive_alert = None
        reason = "Validazione scaduta. Verifica di nuovo la posa" if validation else "Attesa avvio scaduta"
        if reconnect_until is not None:
            reason = PRESENCE_EXPIRED
        try:
            await session.status("ready", "Pronto. Premi Avvia riproduzione",
                                 checks=session.checks, validation=validation)
            presence_task = asyncio.create_task(self.publish_presence(session))
            while time.monotonic() < deadline:
                if session.stop_reason or session.socket.closed:
                    raise RouteStop(session.stop_reason or "Connessione chiusa")
                tick = time.monotonic()
                if session.last_hold is not None:
                    expired = tick - session.last_hold > WEB_REPLAY_HOLD_TIMEOUT_S
                    unanswered = session.presence_unanswered(tick)
                    if session.allow_presence_recovery and last_step is not None and (
                        expired or unanswered or session.pending_presence_pause or presence_pause_at is not None
                    ):
                        if presence_pause_at is None:
                            presence_pause_at = tick
                            self.neutral()
                            follower.previous = last_command = (0, 0)
                            stationary_task = asyncio.create_task(self.confirm_resume_stationary(
                                session, deadline=tick + WEB_REPLAY_RECOVERY_S,
                                sensor_limits=follower.sensor_limits))
                            detail = PRESENCE_RECOVERING if session.hp_link_available else HP_RECOVERING
                            session.drive_alert = (detail, {
                                "kind": "presence", "age_s": tick - session.last_hold, "elapsed_s": 0.0,
                                "limit_s": WEB_REPLAY_RECOVERY_S})
                            entry = {"timestamp": time.time(), "recovery": "presence", "detail": detail,
                                     "pwm": (0, 0), "presence": session.presence_diagnostics(tick)}
                            incidents.append(entry)
                            if len(incidents) > 200:
                                incidents.pop(0)
                            if run_log is not None:
                                run_log.sample("incident", **entry)
                            if view_task is None or view_task.done():
                                view_task = asyncio.create_task(self.publish_guidance(session))
                        if tick - presence_pause_at >= WEB_REPLAY_RECOVERY_S:
                            reason = "Posa ferma non confermata dopo il recupero del collegamento"
                            if not session.hp_link_available:
                                reason = "Server HP non raggiungibile. Recupero scaduto"
                            elif expired or unanswered:
                                reason = PRESENCE_EXPIRED
                            raise RouteStop(reason)
                        if (not expired and not unanswered and session.presence_confirmed_at >= presence_pause_at
                                and stationary_task.done()):
                            stationary_task.result()
                            stationary_task = None
                            presence_pause_at = None
                            session.pending_presence_pause = False
                            follower.progress_at = tick
                            follower.traction_boost_started = None
                            if getattr(follower, "pivot_yaw", None) is not None:
                                follower.pivot_yaw = (follower.pivot_yaw[0], tick)
                            last_step = tick - PERIOD_S
                        else:
                            await asyncio.sleep(PERIOD_S)
                            continue
                    elif expired:
                        raise RouteStop(PRESENCE_EXPIRED)
                    if last_step is None:
                        session.pending_presence_pause = False
                        if self.log_dir is not None and not record_trace:
                            mission = (session.replay_input or {}).get("mission", {})
                            run_log = ReplayLog(self.log_dir, mission=mission.get("mission"),
                                                resumed=bool(validation and validation["resumed"]), parameters=parameters)
                        # Replan on the first hold against the actual starting pose.
                        follower.route = follower.mission_route
                        follower.approaching = False
                        follower.run_seconds = run_seconds
                        await asyncio.to_thread(self.align, follower, session.checks)
                        if session.stop_reason or time.monotonic() - session.last_hold > WEB_REPLAY_HOLD_TIMEOUT_S:
                            raise RouteStop(session.stop_reason or PRESENCE_EXPIRED)
                        if reconnect_until is not None and time.monotonic() >= reconnect_until:
                            raise RouteStop(PRESENCE_EXPIRED)
                        left, right, available = self.motion_state()
                        if left or right or not available:
                            raise RouteStop("Trazione cambiata durante il calcolo del raccordo. Valida di nuovo")
                        await session.status("running", "Riproduzione in corso", trace_recording=record_trace,
                                             trace_resumed=bool(validation and validation["resumed"]))
                        if session.stop_reason or time.monotonic() - session.last_hold > WEB_REPLAY_HOLD_TIMEOUT_S:
                            raise RouteStop(session.stop_reason or PRESENCE_EXPIRED)
                        tick = time.monotonic()
                        if reconnect_until is not None and tick >= reconnect_until:
                            raise RouteStop(PRESENCE_EXPIRED)
                        if tick >= mission_deadline:
                            raise RouteStop("Tempo massimo della prova raggiunto")
                        last_step = tick - PERIOD_S
                        deadline = math.inf if follower.repeat_loop else tick + follower.run_seconds
                        deadline = min(deadline, mission_deadline)
                        reason = "Tempo massimo della prova raggiunto"
                        if session.allow_presence_recovery and session.presence_unanswered(tick):
                            continue
                    snapshot = self.snapshot()
                    last_snapshot = snapshot
                    if snapshot[0].get("rtk_status") == "FIX":
                        last_fix_at = snapshot[0].get("last_update")
                    if follower.pending_rejoin is not None:
                        command, plan = await asyncio.to_thread(follower.step, *snapshot, tick, tick - last_step)
                        if session.stop_reason or session.socket.closed:
                            raise RouteStop(session.stop_reason or "Connessione chiusa")
                        tick = time.monotonic()
                        if session.allow_presence_recovery and (
                            session.pending_presence_pause or session.presence_unanswered(tick)
                            or tick - session.last_hold > WEB_REPLAY_HOLD_TIMEOUT_S
                        ):
                            self.neutral()
                            follower.previous = last_command = (0, 0)
                            continue
                        if tick - session.last_hold > WEB_REPLAY_HOLD_TIMEOUT_S:
                            raise RouteStop(PRESENCE_EXPIRED)
                    else:
                        command, plan = follower.step(*snapshot, tick, tick - last_step)
                    self.drive(*command)
                    last_command = command
                    if trace_buffer is not None:
                        trace_buffer.append(trace_sample(follower, snapshot, command, plan, trace_count,
                                                         use_compass=self.use_compass))
                        trace_count += 1
                        trace_last_snapshot = snapshot
                        if trace_task is None:
                            trace_task = asyncio.create_task(self.publish_trace(session, trace_buffer))
                    session.drive_alert = (plan.get("alert"), self.motion_alert(
                        follower, plan, snapshot, tick, last_fix_at))
                    last_alert_at = tick
                    incident = (plan.get("recovery"), plan.get("alert"))
                    if any(incident) and incident != last_incident:
                        entry = {"timestamp": snapshot[-1], "recovery": incident[0], "detail": incident[1],
                                 "pwm": command, "attempted_pwm": plan.get("attempted_pwm"),
                                 "progress_m": follower.ordered.progress if follower.ordered is not None else None}
                        failed_checks = {name: check for name, check in (plan.get("checks") or {}).items()
                                         if check["ok"] is False}
                        if failed_checks:
                            entry["failed_checks"] = failed_checks
                        incidents.append(entry)
                        if len(incidents) > 200:
                            incidents.pop(0)
                        if run_log is not None:
                            run_log.sample("incident", **entry)
                    last_incident = incident
                    if view_task is None or view_task.done():
                        view_task = asyncio.create_task(self.publish_guidance(session))
                    gps, imu, rtcm, now = snapshot
                    if run_log is not None:
                        run_log.sample("sample", lat=gps["lat"], lon=gps["lon"], fix_timestamp=gps["last_update"],
                                       heading_deg=(90 - follower.heading_deg(imu)) % 360, pwm=command,
                                       rtk_status=gps.get("rtk_status"),
                                       rtcm_age_s=rtcm.get("age_seconds"), guidance=plan)
                    if plan.get("phase") is not None and follower.ordered is not None:
                        pose = follower._position(gps)
                        heading = follower.heading_deg(imu) % 360
                        session.guidance_input = (follower.ordered, follower.ordered.progress, pose, heading,
                                                  follower.route.path if follower.approaching else None, plan)
                    if (not plan.get("paused") and session.replay_input is not None and follower.ordered is not None
                            and follower.entry_progress is None
                            and not (follower.rejoined_at_m is not None and follower.approaching)
                            and not (follower.join_progress_m is not None and follower.approaching)):
                        # A new join has no completed section until the connector ends.
                        progress = (follower.resume_from_m or 0.0) if follower.approaching else follower.ordered.progress
                        session.resume_progress = progress
                        session.resume_reference = (follower.heading_deg(imu), {
                            "lat": gps["lat"], "lon": gps["lon"],
                            "fix_timestamp": gps["last_update"],
                            "heading_timestamp": imu["last_update"] if self.use_compass else follower.heading_fix["last_update"],
                        })
                    last_step = tick
                await asyncio.sleep(PERIOD_S)
            if last_step is None and validation:
                session.checks["orientation"] = {"ok": False, "detail": "Calibrazione scaduta"}
        except RouteStop as exc:
            if exc.checks:
                session.checks.update(exc.checks)
            reason = str(exc)
            recovery_action = exc.recovery_action
        except ValueError as exc:
            reason = str(exc)
        except (ConnectionError, asyncio.TimeoutError):
            reason = PRESENCE_CONNECTION_LOST
        except Exception as exc:
            reason = "Errore nel controllo della trazione"
            print(f"[REPLAY] {type(exc).__name__}: {exc}")
        finally:
            neutral_at = time.monotonic()
            tasks = [task for task in (presence_task, view_task, trace_task, stationary_task) if task is not None]
            for task in tasks:
                task.cancel()
            self.neutral()
            # Video and presence cleanup can finish after the motors are neutral.
            self.owner = None
            await asyncio.gather(*tasks, return_exceptions=True)
        if session.guidance_input is not None:
            with suppress(ValueError, KeyError, TypeError):
                session.guidance_frame = guidance_view_frame(*session.guidance_input)
        print(f"[REPLAY] Arresto: {reason}", flush=True)
        if reason == "Meta raggiunta":
            session.resume_progress = session.resume_reference = None
        elif last_step is not None and reason not in ("Arresto operatore", "Arresto dalla teleoperazione",
                                                       "Dry-run attivato", "Servizio Rover in arresto"):
            session.interruptions += 1
        if reason == "Servizio Rover in arresto":
            self.resume_cache.pop(session.resume_key, None)
        else:
            now = time.monotonic()
            reconnect = session.allow_presence_recovery and last_step is not None and reason in (
                PRESENCE_CONNECTION_LOST, "Connessione chiusa", "Connessione con l’operatore chiusa")
            reconnect_limit = (presence_pause_at if presence_pause_at is not None else neutral_at) + WEB_REPLAY_RECOVERY_S
            self.park_checkpoint(session, now, reconnect_limit
                                 if reconnect and stop_generation == self.stop_generation else 0.0, deadline)
        details = {}
        alert, timing = session.drive_alert or (None, None)
        if timing and last_alert_at is not None and (alert and alert.rstrip(".") in reason or
                                                   timing.get("kind") == "rtk" and "Ripresa RTK scaduta" in reason):
            elapsed_since_alert = max(0.0, neutral_at - last_alert_at)
            details["timing"] = {key: value + elapsed_since_alert if key in ("elapsed_s", "age_s")
                                 and value is not None else value for key, value in timing.items()}
        if reason in (PRESENCE_EXPIRED, PRESENCE_CONNECTION_LOST, "Connessione chiusa",
                      "Server HP non raggiungibile. Recupero scaduto",
                      "Connessione con l’operatore chiusa"):
            presence = session.presence_diagnostics(time.monotonic())
            print(f"[REPLAY] Diagnostica presenza: {json.dumps(presence, separators=(',', ':'))}", flush=True)
            details["presence"] = presence
        if reason == PRESENCE_EXPIRED:
            session.checks["presence"] = {"ok": False, "detail": reason, "actual": presence["last_valid_age_ms"],
                                          "max": presence["hold_timeout_ms"], "unit": "ms"}
        if recovery_action is not None:
            details["recovery_action"] = recovery_action
        if trace_buffer is not None:
            if last_snapshot is not None and last_snapshot is not trace_last_snapshot:
                trace_buffer.append(trace_sample(follower, last_snapshot, last_command, {}, trace_count,
                                                 use_compass=self.use_compass))
                trace_count += 1
            details["trace_sample_count"] = trace_count
        if run_log is not None:
            gps = last_snapshot[0] if last_snapshot else {}
            run_log.finish(reason=reason, last_pwm=last_command, lat=gps.get("lat"), lon=gps.get("lon"),
                           checks=session.checks, **details)
            await asyncio.wait({run_log.task}, timeout=1.0)
        if not session.socket.closed:
            if trace_buffer:
                with suppress(ConnectionError, asyncio.TimeoutError):
                    await session.status("trace_samples", "", samples=list(trace_buffer))
            with suppress(ConnectionError, asyncio.TimeoutError):
                await session.status("stopped", reason, checks=session.checks,
                                     resume_available=session.resume_progress is not None,
                                     interruptions=session.interruptions, view=session.guidance_frame,
                                     diagnostics={"events": incidents, "last_pwm": last_command,
                                                  "parameters": parameters,
                                                  "log_file": run_log.path.name if run_log else None}
                                      if last_step is not None or run_log is not None else None, **details)

    async def publish_presence(self, session):
        try:
            while not session.stop_reason and not session.socket.closed:
                challenge = session.request_presence(time.monotonic())
                if challenge is not None:
                    age = None if session.last_hold is None else time.monotonic() - session.last_hold
                    await session.status("presence", "", challenge=challenge, last_valid_age_s=age)
                await asyncio.sleep(PERIOD_S)
        except Exception as exc:
            if session.presence_history:
                session.presence_history[-1]["send_error"] = type(exc).__name__
            if self.owner is session:
                self.disconnect(session, PRESENCE_CONNECTION_LOST)
                if session.allow_presence_recovery:
                    await session.socket.close()
            print(f"[REPLAY] Invio presenza interrotto: {type(exc).__name__}", flush=True)

    async def publish_trace(self, session, trace_buffer):
        while not session.socket.closed:
            if trace_buffer:
                batch = list(trace_buffer)
                try:
                    await session.status("trace_samples", "", samples=batch)
                except ConnectionError:
                    return
                except asyncio.TimeoutError:
                    pass
                else:
                    # The producer may append while the send is in progress.
                    while trace_buffer and trace_buffer[0]["sequence"] <= batch[-1]["sequence"]:
                        trace_buffer.popleft()
            await asyncio.sleep(GUIDANCE_VIEW_PERIOD_S)

    @staticmethod
    def motion_alert(follower, plan, snapshot, tick, last_fix_at):
        detail = plan.get("alert")
        if not detail:
            return None
        gps, _, _, now = snapshot
        checks = {name: check for name, check in (plan.get("checks") or {}).items() if check["ok"] is False}
        rtk_since = getattr(follower, "rtk_wait_since", None)
        if rtk_since is not None:
            return {"kind": "rtk", "state": gps.get("rtk_status"), "age_s": sample_age(now, last_fix_at),
                    "elapsed_s": tick - rtk_since, "limit_s": RTK_RECOVERY_TIMEOUT_S, "checks": checks}
        rejoin = getattr(follower, "pending_rejoin", None)
        entry = getattr(follower, "entry_stop", None)
        fault = getattr(follower, "pending_fault", None)
        if rejoin or entry:
            return {"kind": "stationary", "elapsed_s": tick - (rejoin[1] if rejoin else entry[0]),
                    "limit_s": REJOIN_STATIONARY_TIMEOUT_S, "checks": checks}
        if fault:
            return {"kind": "fault", "elapsed_s": tick - fault[1], "checks": checks}
        speed_faults = getattr(follower, "speed_faults", {})
        if speed_faults and plan.get("paused"):
            return {"kind": "fault", "elapsed_s": tick - min(start for start, _ in speed_faults.values()),
                    "checks": checks}
        if plan.get("recovery") in ("traction_boost", "pivot_pwm"):
            started = follower.progress_at if plan["recovery"] == "traction_boost" else follower.pivot_yaw[1]
            return {"kind": "progress", "elapsed_s": tick - started, "checks": checks}
        return {"checks": checks}

    async def publish_guidance(self, session):
        previous = previous_alert = None
        while True:
            alert = session.drive_alert
            if alert != previous_alert:
                previous_alert = alert
                try:
                    detail, timing = alert or ("", None)
                    await session.status("drive_alert", detail or "", timing=timing)
                except (ConnectionError, asyncio.TimeoutError):
                    return
            sample = session.guidance_input
            if sample is not None and sample is not previous:
                previous = sample
                try:
                    frame = guidance_view_frame(*sample)
                    session.guidance_frame = frame
                    await session.status("guidance_view", "", view=frame)
                except (ConnectionError, asyncio.TimeoutError):
                    return
                except (ValueError, KeyError, TypeError) as exc:
                    print(f"[REPLAY] Vista guida: {exc}", flush=True)
                    return
            await asyncio.sleep(GUIDANCE_VIEW_PERIOD_S)

    async def handle(self, request):
        from aiohttp import web

        ws = web.WebSocketResponse(protocols=(PROTOCOL,), max_msg_size=5_200_000, heartbeat=10)
        await ws.prepare(request)
        session = ReplaySession(ws)
        self.sessions.add(session)
        try:
            parameters = None
            if self.use_compass:
                with suppress(AttributeError, KeyError, OSError, TypeError, ValueError):
                    parameters = await asyncio.to_thread(parameter_capability, self.profile_path)
            await session.status("capabilities", "", manual=self.manual_drive is not None,
                                 nearby_join=True, stationary_compass=self.use_compass, resume_key=session.resume_key,
                                 replay_parameters=parameters, trace_recording=True,
                                 presence_recovery_s=WEB_REPLAY_RECOVERY_S)
            async for message in ws:
                if message.type != web.WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(message.data)
                    action = data.get("type")
                    if action == "stop":
                        session.reconnect_until = 0.0
                        if self.owner is session:
                            self.stop("Arresto operatore")
                        elif self.manual_owner is session:
                            self.stop_manual("Arresto operatore")
                    elif action == "enable_presence_recovery":
                        session.allow_presence_recovery = True
                    elif action == "hp_link":
                        if self.owner is session and session.allow_presence_recovery:
                            session.hp_link_available = data.get("available") is True
                            if not session.hp_link_available:
                                session.pending_presence_pause = True
                                self.neutral()
                    elif action == "manual_arm":
                        try:
                            self.arm_manual(session, data.get("direction"))
                        except RouteStop as exc:
                            await session.status("manual_blocked", str(exc))
                    elif action == "manual_hold":
                        if self.manual_owner is session:
                            session.accept_hold(data.get("challenge"), time.monotonic())
                    elif action == "manual_stop":
                        if self.manual_owner is session:
                            self.stop_manual("Comando manuale rilasciato")
                    elif action == "restore_resume":
                        reconnect = data.get("reconnect") is True
                        restored = self.restore_checkpoint(session, data.get("key"), time.monotonic(),
                                                           reconnect=reconnect)
                        await session.status("resume_restored", "", resume_available=restored,
                                             interruptions=session.interruptions, reconnect=reconnect,
                                             resume_key=session.resume_key)
                    elif action == "reconnect_resume":
                        until = session.reconnect_until
                        session.reconnect_until = 0.0
                        if time.monotonic() >= until or self.stop_generation != session.reconnect_generation:
                            raise RouteStop(PRESENCE_EXPIRED)
                        session.checks = {}
                        await self.prepare(session, data, resume=True, stationary_compass=self.use_compass,
                                           reconnect_until=until)
                    elif action == "hold":
                        if self.owner is session:
                            session.accept_hold(data.get("challenge"), time.monotonic(),
                                                reply_timeout=WEB_REPLAY_REPLY_TIMEOUT_S, browser=data.get("browser"))
                    elif self.owner is session:
                        continue
                    elif session.measurement_task is not None and not session.measurement_task.done():
                        continue
                    elif action == "measure":
                        session.reference = None
                        if self.owns_motors:
                            raise RouteStop("Ferma il Rover prima della misura")
                        if not self.motion_state()[2]:
                            raise RouteStop("Verifica che la trazione reale sia disponibile e termina la registrazione")
                        session.samples.clear()
                        session.measurement_failure = None
                        session.started_measurement = time.monotonic()
                        await session.status("measuring", "Guida in avanti in rettilineo")
                    elif action == "measure_finish":
                        start = session.started_measurement
                        session.started_measurement = None
                        if start is None or not MEASURE_SECONDS <= time.monotonic() - start <= 15:
                            if session.measurement_failure:
                                raise RouteStop("Misura interrotta. " + session.measurement_failure)
                            raise RouteStop("Misura incompleta. Verifica FIX, RTCM, IMU e guida in avanti")
                        if self.manual_owner is session:
                            self.stop_manual("Misura terminata. Rover fermo")
                        session.measurement_task = asyncio.create_task(self.finish_measurement(session))
                    elif action in ("prepare", "resume", "join_nearby"):
                        session.checks = {}
                        await self.prepare(session, data, resume=action == "resume", join_nearby=action == "join_nearby",
                                           stationary_compass=data.get("stationary_compass") is True)
                except (RouteStop, AttributeError, KeyError, OSError, TypeError, ValueError, RecursionError) as exc:
                    checks = session.checks if action in ("prepare", "resume", "join_nearby", "reconnect_resume") else {}
                    if isinstance(exc, RouteStop) and exc.checks:
                        checks.update(exc.checks)
                    await session.status("blocked", str(exc), checks=checks,
                                         resume_available=session.resume_progress is not None,
                                         interruptions=session.interruptions,
                                         recovery_action=exc.recovery_action if isinstance(exc, RouteStop) else None)
        finally:
            self.sessions.discard(session)
            if self.manual_owner is session:
                task = self.manual_task
                self.stop_manual("Collegamento manuale chiuso")
                if task is not None:
                    await task
            if session.measurement_task is not None:
                session.measurement_task.cancel()
                await asyncio.gather(session.measurement_task, return_exceptions=True)
            if self.owner is session:
                self.disconnect(session, "Connessione con l’operatore chiusa")
            if session.task is not None:
                await session.task
        return ws
