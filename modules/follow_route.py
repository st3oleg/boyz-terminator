"""Follow a forward route on the Raspberry Pi under local supervision."""

from __future__ import annotations

import argparse
import asyncio
from bisect import bisect_right
from copy import copy
from itertools import product
import json
import math
import os
from pathlib import Path
import signal
import sys
import time

from modules.geofence_store import load_geofence
from modules.pure_pursuit import PurePursuitController, latlon_to_local_xy
from modules.route_replay import (
    MAX_FIX_AGE_S, MAX_RTCM_AGE_S, WEB_LOOKAHEAD_AT_45_DEG_M, WEB_LOOKAHEAD_M, WEB_MIN_LOOKAHEAD_M,
    MotorCalibration, OrderedRoute, RouteReplay,
    _finite, load_mission, sample_age, sensor_checks,
)

from modules.witmotion import MAX_AGE_S as COMPASS_MAX_AGE_S, compass_heading


ROOT = Path(__file__).resolve().parents[1]
MISSION = "avantiDritto1_sola_andata_1795443165.json"
GEOFENCE = "GeofenceTOTALEprove.geojson"
PERIOD_S = 0.2
HOLD_TIMEOUT_S = 0.8
MAX_WEB_CONTROL_GAP_S = 1.0
WEB_STEERING_GAIN = 10.0
MAX_MOTOR_RAMP_INTERVAL_S = 0.5
WEB_TRACK_ERROR_M = 1.0
FAULT_CONFIRM_S = 1.0
RTK_SETTLE_S = 5.0
RTK_RECOVERY_TIMEOUT_S = 60.0
WEB_APPROACH_ERROR_M = 1.0
SUPERVISED_LOOKAHEAD_M = 1.0
ANGLED_LOOKAHEAD_FIELDS = ("lookahead_45_m", "lookahead_70_m")
READY_TIMEOUT_S = 120.0
STRAIGHT_ALIGNMENT_DEG = 45
STRAIGHT_TRACTION_MAX_PCT = 70
STRAIGHT_CHECK_M = 2.0
STRAIGHT_MAX_TURN_DEG = 12.0
PIVOT_MAX_DRIFT_M = 0.75
STRAIGHT_ENTRY_RADIUS_M = 3.0
ENTRY_RADII_M = (0.1, 0.2, 0.5, STRAIGHT_ENTRY_RADIUS_M)
SECONDS_PER_DAY = 86400
MAX_FIX_CLOCK_DIFFERENCE_S = 1.5
GNSS_HEADING_MIN_DISPLACEMENT_M = 0.10
COMPASS_GNSS_MIN_DISPLACEMENT_M = 0.25
RESUME_MIN_DISTANCE_M = 1.0
RESUME_MAX_ADVANCE_M = 3.2
RESUME_JOIN_RADIUS_M = 0.5
NEARBY_JOIN_SEARCH_RADIUS_M = 20.0
NEARBY_JOIN_ADVANCE_M = 8.0
NEARBY_JOIN_STEP_M = 0.5
NEARBY_JOIN_MAX_LENGTH_M = 10.0
NEARBY_JOIN_MAX_CURVATURE = 1.0
JOIN_ALIGNMENT_DEG = 20
PIVOT_NO_PROGRESS_MAX_S = 15
PIVOT_PROGRESS_DEG = 5
PIVOT_RECOVERY_STEP_S = 3.0
PIVOT_RECOVERY_STEP_PCT = 10
REJOIN_SETTLE_S = 2.0
REJOIN_STATIONARY_TIMEOUT_S = 5.0
TRACTION_BOOST_AFTER_S = 3.0
TRACTION_BOOST_STEP_S = 3.0
TRACTION_BOOST_STEP_PCT = 10
TRACTION_BOOST_STILL_M = 0.10
TRACTION_BOOST_STILL_MPS = 0.10
TRACTION_BOOST_RESERVE_M = 2.0


def replay_parameter_spec(profile, *, extended=True, supervised=False):
    speed = _finite(profile.get("max_speed_mps"), "velocità massima")
    cruise = _finite(profile.get("cruise_mps"), "velocità di crociera")
    clearance = _finite(profile.get("clearance_m"), "margine di arresto")
    motor = profile.get("motor_calibration", {})
    pwm_min = _finite(motor.get("min_pct", 0), "soglia di trazione")
    pwm_max = _finite(motor.get("max_pct", 40), "limite PWM")
    ramp = _finite(motor.get("ramp_pct_per_s", 20), "rampa PWM")
    if pwm_max > 70 or ramp < 5:
        raise ValueError("La prova richiede limite PWM al massimo 70% e rampa di almeno 5%/s")
    fields = {
        "lookahead_m": (WEB_LOOKAHEAD_M, 0.5, WEB_LOOKAHEAD_M),
        "lookahead_45_m": (WEB_LOOKAHEAD_AT_45_DEG_M, 0.5, WEB_LOOKAHEAD_M),
        "lookahead_70_m": (WEB_MIN_LOOKAHEAD_M, 0.5, WEB_LOOKAHEAD_M),
        "steering_gain": (WEB_STEERING_GAIN, 0.0, 100.0),
        "track_error_m": (WEB_TRACK_ERROR_M, 0.25, WEB_TRACK_ERROR_M),
        "approach_error_m": (WEB_APPROACH_ERROR_M, 0.25, WEB_APPROACH_ERROR_M),
        "speed_scale": (1.0, 0.5, 1.0),
        "max_speed_mps": (speed, min(0.30, speed), speed),
        "cruise_mps": (cruise, min(0.10, cruise), speed),
        "pivot_drift_m": (PIVOT_MAX_DRIFT_M, 0.10, PIVOT_MAX_DRIFT_M),
        "pivot_seconds": (PIVOT_NO_PROGRESS_MAX_S, 3.0, PIVOT_NO_PROGRESS_MAX_S),
    }
    if supervised:
        straight_limit = _finite(profile.get("straight_max_speed_mps", speed), "limite rettilinei")
        if not speed <= straight_limit <= .9:
            raise ValueError("Limite rettilinei fuori profilo")
        fields["max_speed_mps"] = (straight_limit, min(.30, speed), straight_limit)
        fields["lookahead_m"] = (SUPERVISED_LOOKAHEAD_M, WEB_MIN_LOOKAHEAD_M, WEB_LOOKAHEAD_M)
        fields.update(dict.fromkeys(ANGLED_LOOKAHEAD_FIELDS, (SUPERVISED_LOOKAHEAD_M,) * 3))
    if extended:
        if supervised and pwm_min < min(pwm_max, STRAIGHT_TRACTION_MAX_PCT):
            fields["straight_pwm_pct"] = (pwm_min, pwm_min, min(pwm_max, STRAIGHT_TRACTION_MAX_PCT))
            fields["lidar_centering"] = (0, 0, 1)
        fields.update({
            "pwm_min_pct": (pwm_min, pwm_min, pwm_max),
            "pwm_max_pct": (pwm_max, min(pwm_max, max(1, pwm_min)), pwm_max),
            "accel_pct_per_s": (ramp, 5, ramp),
            "clearance_m": (clearance, clearance, max(clearance, 100)),
            "fix_max_age_s": (MAX_FIX_AGE_S, 0.1, MAX_FIX_AGE_S),
            "rtcm_max_age_s": (MAX_RTCM_AGE_S, 0.1, MAX_RTCM_AGE_S),
            "compass_max_age_s": (COMPASS_MAX_AGE_S, 0.1, COMPASS_MAX_AGE_S),
        })
    return {key: {"default": default, "min": minimum, "max": maximum}
            for key, (default, minimum, maximum) in fields.items()}


def replay_parameters(profile, overrides, *, supervised=False):
    spec = replay_parameter_spec(profile, supervised=supervised)
    if not isinstance(overrides, dict) or not overrides.keys() <= spec.keys():
        raise ValueError("Set di prova non valido")
    values = {key: limits["default"] for key, limits in spec.items()}
    for key, value in overrides.items():
        if supervised and key in ANGLED_LOOKAHEAD_FIELDS:
            continue  # Older presets supplied separate look-ahead values for curves.
        limits = spec[key]
        if type(value) not in (int, float) or not limits["min"] <= value <= limits["max"]:
            raise ValueError(f"Parametro {key} fuori dai limiti del Rover")
        values[key] = value
    if "lidar_centering" in values and values["lidar_centering"] not in (0, 1):
        raise ValueError("Parametro lidar_centering non valido")
    if supervised:
        values.update(dict.fromkeys(ANGLED_LOOKAHEAD_FIELDS, values["lookahead_m"]))
    elif not values["lookahead_70_m"] <= values["lookahead_45_m"] <= values["lookahead_m"]:
        raise ValueError("Le tre distanze di look-ahead devono diminuire da 20° a 70°")
    if not values["cruise_mps"] < min(values["max_speed_mps"], profile["max_speed_mps"]):
        raise ValueError("La crociera deve essere inferiore alla velocità massima del set")
    if values["pwm_min_pct"] > values["pwm_max_pct"]:
        raise ValueError("Il PWM minimo di trazione deve essere al massimo pari al PWM massimo")
    if "straight_pwm_pct" in values:
        straight = values["straight_pwm_pct"]
        if "straight_pwm_pct" not in overrides:
            values["straight_pwm_pct"] = values["pwm_min_pct"]
        elif not float(straight).is_integer() or not values["pwm_min_pct"] <= straight <= values["pwm_max_pct"]:
            raise ValueError("Il PWM rettilinei deve essere intero ed entro i limiti del set")
    for key in ("pwm_min_pct", "pwm_max_pct"):
        if values[key] != spec[key]["default"] and not float(values[key]).is_integer():
            raise ValueError(f"Il parametro {key} richiede una percentuale intera")
    return values


class RouteStop(Exception):
    """The active run must end and both motors must return to neutral."""

    def __init__(self, reason, *, checks=None, confirmation=None, recovery_action=None):
        super().__init__(reason)
        self.checks = checks
        self.confirmation = confirmation
        self.recovery_action = recovery_action
        self.confirmed = False


def angle_delta(degrees):
    return (degrees + 180) % 360 - 180


def rotation_angles(yaw, error):
    return {"target_heading_deg": round((90 - yaw - error) % 360, 2) % 360,
            "target_heading_error_deg": round(error, 2)}


def heading_reference(mission, *, include_reverse=False):
    """Collect FIX courses and IMU yaw samples for an initial heading estimate."""
    points = mission.get("points")
    if not isinstance(points, list) or len(points) < 5 or any(not isinstance(p, dict) for p in points):
        raise ValueError("Traccia di riferimento priva di campioni validi")
    offsets = []
    for a, b, c, d, e in zip(points, points[1:], points[2:], points[3:], points[4:]):
        pwm = c.get("motor_left_output_pct", 0)
        if (pwm < 30 and not (include_reverse and pwm <= -30)):
            continue
        if any(p.get("rtk_status") != "FIX" or p.get("dry_run")
                           or p.get("motor_left_output_pct") != pwm
                           or p.get("motor_right_output_pct") != pwm for p in (a, b, c, d, e)):
            continue
        if not 0 <= _finite(c.get("imu_age_seconds"), "eta IMU registrata") <= 0.5:
            continue
        dx, dy = latlon_to_local_xy(e["lat"], e["lon"], a["lat"], a["lon"])
        if math.hypot(dx, dy) >= 0.6:
            course = math.degrees(math.atan2(dy, dx))
            if pwm < 0:
                course = angle_delta(course + 180)
            offsets.append((course, _finite(c["imu_yaw_deg"], "yaw registrato")))
    last = points[-1]
    if (len(offsets) < 4 or last.get("rtk_status") != "FIX"
            or last.get("motor_left_output_pct") != 0 or last.get("motor_right_output_pct") != 0
            or not 0 <= _finite(last.get("imu_age_seconds"), "eta IMU finale") <= 0.5):
        raise ValueError("La traccia di riferimento richiede marcia rettilinea stabile e un punto finale fermo con FIX")
    return offsets, last


def approach_path(start, yaw, goal, goal_yaw, clearance, margin, *, max_curvature=0.5, min_handle_m=1.25,
                  max_length_m=math.inf, continue_from=None):
    """Find a bounded forward connector with the requested departure and arrival tangents."""
    distance = math.dist(start, goal)
    departure = math.cos(yaw), math.sin(yaw)
    arrival = math.cos(goal_yaw), math.sin(goal_yaw)
    factors = (.3, .45, .6, .8, 1, 1.15, 1.35, 1.6, 2)
    if min_handle_m < 1.25:
        factors = (.1, .2, *factors)
    distances = [max(min_handle_m, distance * factor) for factor in factors]
    best = None
    for lead, tail in product(distances, repeat=2):
        b = tuple(p + lead * h for p, h in zip(start, departure))
        c = tuple(p - tail * h for p, h in zip(goal, arrival))
        segments = math.ceil((lead + distance + tail) / 0.12)
        points = []
        for index in range(segments + 1):
            t = index / segments
            s = 1 - t
            points.append(tuple(s**3 * a + 3*s*s*t * p + 3*s*t*t * q + t**3 * d
                                for a, p, q, d in zip(start, b, c, goal)))
        lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
        length = sum(lengths)
        if length > max_length_m or (best is not None and length >= best[0]) or min(lengths) < 0.01:
            continue
        if continue_from is not None and not continue_from(points):
            continue
        for i, (a, b, c) in enumerate(zip(points, points[1:], points[2:])):
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            chord = math.dist(a, c)
            if chord < 0.01 or 2 * abs(cross) > max_curvature * lengths[i] * lengths[i + 1] * chord:
                break
        else:
            required_clearance = margin + max(lengths) / 2
            if all(clearance(p) >= required_clearance for p in points):
                best = length, points
    if best is None:
        raise RouteStop("Nessun raccordo in avanti compatibile con geofence e curvatura")
    return best


def straight_approach(start, goal, departure_deg, arrival_deg, clearance, margin):
    """Validate a straight connector. A planned pivot permits an unaligned departure."""
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    course = math.degrees(math.atan2(dy, dx))
    if any(abs(angle_delta(heading - course)) > STRAIGHT_ALIGNMENT_DEG
           for heading in (departure_deg, arrival_deg) if heading is not None):
        raise RouteStop("Allinea il Rover con il raccordo e con la direzione iniziale della traccia")
    length = math.hypot(dx, dy)
    segments = min(2048, max(1, math.ceil(length / 0.12)))
    points = [(start[0] + dx * i / segments, start[1] + dy * i / segments)
              for i in range(segments)] + [goal]
    if any(clearance(point) < margin + length / (2 * segments) for point in points):
        raise RouteStop("Il raccordo rettilineo non rispetta il margine del geofence")
    return length, points


def resume_entry(ordered, progress, pose, heading, clearance, margin, *, recovery=False):
    """Find a short, aligned connection on the branch after the saved progress."""
    limit = ordered.length - RESUME_JOIN_RADIUS_M
    if progress < 0 or (not ordered.cyclic and progress >= limit):
        raise RouteStop("Nessun tratto utile dopo il punto di arresto")
    stop = progress + RESUME_MAX_ADVANCE_M
    if not ordered.cyclic:
        stop = min(stop, limit)
    offsets = {0.0, stop - progress}
    for lap in ordered.lap_offsets(progress, stop):
        offsets.update(vertex + lap - progress for vertex in ordered.distances
                       if progress <= vertex + lap <= stop)
    offsets.update(i / 10 for i in range(1, math.floor(10 * (stop - progress)) + 1))
    ordered.progress = progress
    candidates = []
    for advance in offsets:
        goal = ordered.point_ahead(advance)
        distance = math.dist(pose, goal)
        if distance >= RESUME_MIN_DISTANCE_M and (
            not recovery or advance > 0 and distance <= RESUME_MAX_ADVANCE_M
        ):
            candidates.append((distance, advance, goal))
    for _, advance, goal in sorted(candidates):
        ahead = ordered.point_ahead(advance + RESUME_JOIN_RADIUS_M)
        if math.dist(goal, ahead) < 0.01:
            continue
        arrival = math.degrees(math.atan2(ahead[1] - goal[1], ahead[0] - goal[0]))
        try:
            length, path = straight_approach(pose, goal, heading, arrival, clearance, margin)
        except RouteStop:
            continue
        return progress + advance, length, path
    raise RouteStop("Nessun raccordo di ripresa valido in avanti. Riposiziona il Rover",
                    recovery_action="join_nearby")


def route_tangent(ordered, progress):
    progress = ordered.distance_in_lap(progress)
    index = min(len(ordered.path) - 2, bisect_right(ordered.distances, progress) - 1)
    start, end = ordered.path[index:index + 2]
    return math.atan2(end[1] - start[1], end[0] - start[0])


def can_follow_after_join(ordered, progress, pose, yaw, lookahead):
    cursor = copy(ordered)
    cursor.progress = progress
    target, _, error = cursor.adaptive_target(pose, yaw, lookahead)
    if abs(error) >= STRAIGHT_ALIGNMENT_DEG or math.dist(pose, target) < 0.01:
        return False
    return abs(PurePursuitController.curvature(*pose, yaw, target)) <= NEARBY_JOIN_MAX_CURVATURE


def nearby_entry(ordered, pose, heading, clearance, margin, radius, *, fixed_progress=None, after_progress=None,
                 lookahead=WEB_LOOKAHEAD_M, allow_entry_pivot=False, entry_radius=RESUME_JOIN_RADIUS_M,
                 pivot_before_connector=False):
    """Find a short forward connection to the nearby branch of the ordered trace."""
    last_progress = math.inf if ordered.cyclic else ordered.length - RESUME_JOIN_RADIUS_M
    if fixed_progress is None and after_progress is None:
        projections = []
        for index, (start, end) in enumerate(zip(ordered.path, ordered.path[1:])):
            dx, dy = end[0] - start[0], end[1] - start[1]
            fraction = ((pose[0] - start[0]) * dx + (pose[1] - start[1]) * dy) / (dx * dx + dy * dy)
            fraction = max(0.0, min(1.0, fraction))
            point = (start[0] + fraction * dx, start[1] + fraction * dy)
            along = ordered.distances[index] + fraction * math.hypot(dx, dy)
            error = abs(angle_delta(heading - math.degrees(math.atan2(dy, dx))))
            projections.append((math.dist(pose, point), error, along))
        distance, _, along = min(projections)
        if distance > radius:
            detail = f"Nessun punto di aggancio utile entro {radius:g} m dalla posa del Rover"
            raise RouteStop(detail, checks={"join_distance_m": {
                "ok": False, "detail": detail, "actual": distance, "max": radius, "unit": "m",
            }})
    if fixed_progress is None:
        if after_progress is not None:
            along = after_progress
        max_advance = min(NEARBY_JOIN_ADVANCE_M, ordered.length if ordered.cyclic else last_progress - along)
        if max_advance < 0:
            raise RouteStop("Nessun tratto utile dopo il punto più vicino alla fine della traccia")
        first = 1 if after_progress is not None else 0
        offsets = {i * NEARBY_JOIN_STEP_M for i in range(first, math.floor(max_advance / NEARBY_JOIN_STEP_M) + 1)}
        offsets.add(max_advance)
        positions = [along + offset for offset in sorted(offsets) if after_progress is None or offset > 0]
        if after_progress is None:
            positions = [ordered.distance_in_lap(progress) for progress in positions]
    else:
        positions = [fixed_progress]
    candidates = []
    for progress in positions:
        if progress > last_progress:
            continue
        goal = ordered.point_at(progress)
        candidates.append((math.dist(pose, goal), progress, goal))
    yaw = math.radians(heading)
    best = None
    for distance, progress, goal in sorted(candidates):
        length_limit = min(radius, NEARBY_JOIN_MAX_LENGTH_M, best[0] if best else math.inf)
        if distance > length_limit:
            break
        can_pivot_here = allow_entry_pivot and clearance(pose) >= margin + PIVOT_MAX_DRIFT_M
        if distance <= entry_radius and clearance(pose) >= margin and (
            can_pivot_here or can_follow_after_join(ordered, progress, pose, yaw, lookahead)
        ):
            return progress, None
        if distance < 0.01:
            continue
        dx, dy = goal[0] - pose[0], goal[1] - pose[1]
        can_pivot_at_goal = allow_entry_pivot and clearance(goal) >= margin + PIVOT_MAX_DRIFT_M
        if pivot_before_connector:
            course = math.atan2(dy, dx)
            if can_pivot_at_goal or can_follow_after_join(ordered, progress, goal, course, lookahead):
                try:
                    return progress, straight_approach(pose, goal, None, None, clearance, margin)
                except RouteStop:
                    pass
            continue
        if dx * math.cos(yaw) + dy * math.sin(yaw) < -1e-8:
            continue
        tangent = route_tangent(ordered, progress)
        bearing_offset = math.radians(angle_delta(math.degrees(math.atan2(dy, dx) - tangent)))

        def continue_from(path):
            a, b = path[-2:]
            arrival = math.atan2(b[1] - a[1], b[0] - a[0])
            return ((can_pivot_at_goal or can_follow_after_join(ordered, progress, goal, arrival, lookahead))
                    and all((b[0] - a[0]) * dx + (b[1] - a[1]) * dy >= -1e-8 for a, b in zip(path, path[1:])))

        arrivals = dict.fromkeys(tangent + fraction * bearing_offset for fraction in (0, 0.25, 0.5, 0.75, 1))
        for arrival in arrivals:
            if not can_pivot_at_goal and not can_follow_after_join(ordered, progress, goal, arrival, lookahead):
                continue
            try:
                length, path = approach_path(
                    pose, yaw, goal, arrival, clearance, margin,
                    max_curvature=NEARBY_JOIN_MAX_CURVATURE, min_handle_m=0.1,
                    max_length_m=length_limit, continue_from=continue_from,
                )
            except RouteStop:
                continue
            a, b = path[-2:]
            error = abs(angle_delta(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]) - tangent)))
            if best is None or (length, error) < best[:2]:
                best = length, error, progress, path
                length_limit = length
    if best is not None:
        length, _, progress, path = best
        return progress, (length, path)
    raise RouteStop(f"Nessun raccordo in avanti entro {min(radius, NEARBY_JOIN_MAX_LENGTH_M):g} m "
                    "compatibile con geofence, curvatura e prosecuzione sulla traccia")


class RoverFollower:
    def __init__(self, route, profile, *, approach_reference=None, straight=False, entry_radius=None,
                 allow_loop=False, adaptive=False, resume_from_m=None, gnss_heading_only=False,
                 use_compass=False, join_nearby=False, confirm_faults=False, parameters=None, supervised=False):
        if not isinstance(profile, dict):
            raise ValueError("Profilo di guida non valido")
        if profile.get("wheels_verified") is not True:
            raise ValueError("Trazione non abilitata: ruote e copertoni da verificare")
        if profile.get("physical_estop_verified") is not True:
            raise ValueError("Trazione non abilitata: arresto fisico da verificare")
        self.route = route
        self.mission_route = route
        self.supervised = supervised
        self.parameters = replay_parameters(profile, {} if parameters is None else parameters, supervised=supervised)
        self.sensor_limits = {key: self.parameters[key] for key in ("fix_max_age_s", "rtcm_max_age_s")}
        self.approach_reference = approach_reference
        self.straight = straight
        self.entry_radius = entry_radius if entry_radius is not None else (STRAIGHT_ENTRY_RADIUS_M if straight else 0.5)
        self.resume_from_m = resume_from_m
        self.join_nearby = join_nearby
        self.join_progress_m = None
        self.align_connectors = supervised and use_compass
        self.entry_progress = None
        self.entry_stop = None
        self.entry_retried = False
        self.entry_tolerance = min(RESUME_JOIN_RADIUS_M, self.parameters["track_error_m"])
        self.approach_goal = (RESUME_JOIN_RADIUS_M if join_nearby or resume_from_m is not None
                              else self.entry_radius)
        self.loop = allow_loop and math.dist(route.path[0], route.path[-1]) < 2.0
        self.repeat_loop = self.loop and route.path[0] == route.path[-1]
        self.ordered = None
        self.adaptive = adaptive
        self.confirm_faults = confirm_faults
        self.fault_started = {}
        self.motion_paused_at = None
        self.rtk_wait_since = None
        self.stationary_confirmed = None
        self.pivot_start = None
        self.pivot_target = None
        self.pivot_yaw = None
        self.pivot_peak_yaw = None
        self.pivot_pwm = 0
        self.pivot_pwm_at = None
        self.rejoined_at_m = None
        self.pending_rejoin = None
        self.approaching = False
        self.approach_heading_fix = None
        self.use_compass = use_compass
        self.gnss_heading_only = gnss_heading_only or use_compass
        self.gnss_heading_deg = None
        self.heading_fix = None
        self.fix_direction = None
        self.yaw_sign = None if self.gnss_heading_only else _finite(profile.get("imu_yaw_sign"), "verso IMU")
        if not self.gnss_heading_only and self.yaw_sign not in (-1, 1):
            raise ValueError("imu_yaw_sign deve essere -1 oppure +1")
        self.cruise = _finite(profile.get("cruise_mps"), "velocita di crociera")
        self.max_speed = _finite(profile.get("max_speed_mps"), "velocita massima")
        self.fix_speed_limit = _finite(profile.get("fix_stop_mps", self.max_speed)
                                       if adaptive else self.max_speed, "limite velocita tra FIX")
        slowdown = profile.get("slowdown_start_mps", 0.8 * self.max_speed)
        self.slowdown_speed = _finite(profile.get("fix_slowdown_start_mps", slowdown) if adaptive else slowdown,
                                      "velocita iniziale di riduzione")
        self.rmc_speed_limit = self.max_speed
        self.rmc_slowdown_speed = self.slowdown_speed
        if adaptive:
            self.rmc_speed_limit = _finite(profile.get("rmc_stop_mps", self.max_speed), "limite velocita GNSS RMC")
            self.rmc_slowdown_speed = _finite(profile.get("rmc_slowdown_start_mps", slowdown),
                                             "velocita iniziale di riduzione GNSS RMC")
            if not 0 < self.rmc_slowdown_speed < self.rmc_speed_limit:
                raise ValueError("Soglie velocita GNSS RMC non valide")
        self.clearance = self.parameters["clearance_m"]
        if not (0 < self.cruise < self.max_speed <= 0.7 and self.clearance >= route.margin_m):
            raise ValueError("Velocita o margine di arresto fuori dai limiti della prova")
        if not 0 < self.slowdown_speed < self.fix_speed_limit:
            raise ValueError("La velocita iniziale di riduzione deve essere inferiore al limite")
        self.cruise = self.parameters["cruise_mps"]
        self.max_speed = min(self.max_speed, self.parameters["max_speed_mps"])
        self.run_seconds = max(120.0, 30.0 + 1.25 * route.length_m / self.cruise)

        motor_profile = profile.get("motor_calibration")
        if not isinstance(motor_profile, dict):
            raise ValueError("Manca la calibrazione SX/DX")
        self.motors = MotorCalibration(**{**motor_profile, "max_pct": self.parameters["pwm_max_pct"]},
                                       target_min_pct=self.parameters["pwm_min_pct"],
                                       accel_pct_per_s=self.parameters["accel_pct_per_s"])
        self.allow_pivot = (adaptive and (use_compass or not self.gnss_heading_only)
                            and self.motors.reverse_curves is not None)
        self.yaw_offset = None
        self.previous = (0, 0)
        self.progress_pose = None
        self.progress_at = None
        self.traction_boost_started = None
        self.last_fix = None
        self.fix_speed = None
        self.fix_interval = None

    def _position(self, gps):
        return latlon_to_local_xy(gps["lat"], gps["lon"], self.route.origin_lat, self.route.origin_lon)

    def reference_pose_delta(self, gps, imu):
        _, anchor = self.approach_reference
        drift = math.dist(self._position(gps), self._position(anchor))
        turn = 0 if self.gnss_heading_only else abs(angle_delta(imu["yaw"] - anchor["imu_yaw_deg"]))
        return drift, turn

    def update_gnss_heading(self, gps, now):
        age = sample_age(now, gps.get("last_update"))
        if gps.get("rtk_status") != "FIX" or age is None or not 0 <= age <= MAX_FIX_AGE_S:
            return
        stamp = gps["last_update"]
        if stamp <= self.heading_fix["last_update"]:
            return
        east, north = latlon_to_local_xy(gps["lat"], gps["lon"], self.heading_fix["lat"], self.heading_fix["lon"])
        minimum = COMPASS_GNSS_MIN_DISPLACEMENT_M if self.use_compass else GNSS_HEADING_MIN_DISPLACEMENT_M
        if math.hypot(east, north) < minimum:
            return
        heading = math.degrees(math.atan2(north, east))
        self.fix_direction = (heading, stamp)
        if abs(angle_delta(heading - self.gnss_heading_deg)) >= 90:
            detail = ("Spostamento GNSS opposto alla prua della bussola" if self.use_compass
                      else "Spostamento GNSS opposto all’ultimo orientamento. Ripeti la misura GNSS.")
            raise RouteStop(detail, confirmation="heading_displacement")
        if not self.use_compass:
            self.gnss_heading_deg = heading
        self.heading_fix = gps.copy()
        return True

    def heading_deg(self, imu):
        return self.gnss_heading_deg if self.gnss_heading_only else self.yaw_offset + self.yaw_sign * imu["yaw"]

    def align(self, gps, imu, rtcm, now):
        """Anchor live IMU yaw to the departure direction after manual alignment."""
        self._fix_epoch(gps)
        self.entry_progress = self.entry_stop = None
        self.entry_retried = False
        if self.loop or self.adaptive or self.resume_from_m is not None:
            self.ordered = OrderedRoute(self.mission_route.path, cyclic=self.repeat_loop, curve_lookahead=(
                self.parameters["lookahead_45_m"], self.parameters["lookahead_70_m"],
            ), accept_averaged_target=self._target_within_margin if self.supervised else None)
        start = self.route.path[0]
        pose = self._position(gps)
        distance = math.dist(pose, start)
        ahead = next((point for point in self.route.path[1:] if math.dist(start, point) >= 0.5), None)
        if (ahead is None or self.route.length_m < 2.0
                or not self.loop and math.dist(start, self.route.path[-1]) < 2.0):
            raise RouteStop("La prima prova richiede un percorso aperto in avanti")
        heading = math.degrees(math.atan2(ahead[1] - start[1], ahead[0] - start[0]))
        yaw = 0 if self.gnss_heading_only else _finite(imu.get("yaw"), "yaw iniziale")
        offset = 0 if self.gnss_heading_only else heading - self.yaw_sign * yaw
        if self.approach_reference is not None:
            samples, _ = self.approach_reference
            delta_pose, delta_yaw = self.reference_pose_delta(gps, imu)
            if delta_pose > 0.5 or delta_yaw > 8:
                raise RouteStop("Posa attuale diversa dalla fine della registrazione di riferimento")
            if self.gnss_heading_only:
                self.gnss_heading_deg = actual_heading = _finite(samples, "direzione GNSS")
                self.heading_fix = gps.copy()
                if self.use_compass:
                    actual_heading = self._compass_yaw(imu, now)
                    self.gnss_heading_deg = actual_heading
            else:
                offsets = [math.radians(course - self.yaw_sign * raw_yaw) for course, raw_yaw in samples]
                offset = math.degrees(math.atan2(sum(map(math.sin, offsets)), sum(map(math.cos, offsets))))
                if any(abs(angle_delta(math.degrees(item) - offset)) > 10 for item in offsets):
                    raise RouteStop("Direzione GNSS e yaw incoerenti nella registrazione di riferimento")
                actual_heading = self.yaw_sign * yaw + offset
            can_align_in_place = self.use_compass and self.allow_pivot
            departure_heading = None if can_align_in_place else actual_heading
            if self.join_nearby:
                self.join_progress_m, connector = nearby_entry(
                    self.ordered, pose, actual_heading, self.mission_route.boundary_clearance,
                    self.clearance, NEARBY_JOIN_SEARCH_RADIUS_M, fixed_progress=self.join_progress_m,
                    lookahead=self.mission_route.controller.lookahead_m,
                    allow_entry_pivot=self.align_connectors and self.allow_pivot, entry_radius=self.entry_tolerance,
                )
                self._set_entry(self.join_progress_m)
                if connector is not None:
                    self._set_approach(*connector, fixed_lookahead=True)
            elif self.resume_from_m is not None:
                progress, length, path = resume_entry(
                    self.ordered, self.resume_from_m, pose, departure_heading,
                    self.mission_route.boundary_clearance, self.clearance,
                )
                self._set_entry(progress)
                self._set_approach(length, path)
            elif distance > self.entry_radius:
                if self.straight:
                    length, path = straight_approach(
                        pose, start, departure_heading, heading, self.route.boundary_clearance, self.clearance,
                    )
                else:
                    length, path = approach_path(
                        pose, math.radians(actual_heading), start, math.radians(heading),
                        self.route.boundary_clearance, self.clearance,
                    )
                self._set_approach(length, path)
                if self.align_connectors:
                    self._set_entry(0.0)
            elif not can_align_in_place and abs(angle_delta(actual_heading - heading)) > (
                    STRAIGHT_ALIGNMENT_DEG if self.straight else 35):
                if self.use_compass:
                    raise RouteStop("Per riallineare il Rover sul posto servono le curve motore in retromarcia")
                raise RouteStop("Rover vicino alla partenza ma orientato fuori dalla traccia")
        else:
            if self.resume_from_m is not None or self.join_nearby:
                raise RouteStop("Serve una posa di riferimento valida per l’ingresso in traccia")
            if distance > 0.5:
                raise RouteStop("Posiziona il rover entro 0,5 m dalla partenza")
        # A nearby entry without a connector can already require a stationary turn.
        if self.entry_progress is not None and not self.approaching:
            result = self._entry_guidance(pose, actual_heading)
        else:
            result = self._guidance(gps, imu, rtcm, now, offset)
        self.yaw_offset = offset
        return result

    def _target_within_margin(self, point):
        return self.mission_route.boundary_clearance(point) >= self.clearance

    def _set_approach(self, length, path, *, fixed_lookahead=False):
        self.run_seconds += 20 + 1.25 * length / self.cruise
        self.route = copy(self.mission_route)
        self.route.path = path
        self.route.length_m = length
        if self.supervised or fixed_lookahead:
            self.route.controller = PurePursuitController(SUPERVISED_LOOKAHEAD_M)
        self.approaching = True

    def _set_entry(self, progress):
        self.ordered.progress = progress
        self.ordered.previous_pose = None
        if self.align_connectors:
            self.entry_progress = progress
            self.entry_stop = None
            self.run_seconds += self.parameters["pivot_seconds"] + 2 * REJOIN_STATIONARY_TIMEOUT_S

    def _entry_guidance(self, pose, yaw):
        clearance = self.mission_route.boundary_clearance(pose)
        if clearance < self.clearance:
            detail = "Margine di arresto dal geofence insufficiente all’ingresso"
            raise RouteStop(detail, checks={"fence": {
                "ok": False, "detail": detail, "actual": clearance, "min": self.clearance, "unit": "m",
            }})
        tangent = route_tangent(self.ordered, self.entry_progress)
        goal = self.ordered.point_at(self.entry_progress)
        return {"ready": True, "phase": "allineamento", "lookahead_m": SUPERVISED_LOOKAHEAD_M,
                "heading_source": "Bussola WT9011DCL",
                "goal_distance_m": math.dist(pose, goal), "boundary_clearance_m": clearance,
                "target_heading_error_deg": angle_delta(math.degrees(tangent) - yaw),
                "target": {"x_east_m": pose[0] + math.cos(tangent), "y_north_m": pose[1] + math.sin(tangent)}}

    def _reached_connector_end(self, pose):
        start, goal = self.route.path[-2:]
        dx, dy = pose[0] - goal[0], pose[1] - goal[1]
        distance = math.hypot(dx, dy)
        return distance <= self.entry_tolerance or (
            distance <= SUPERVISED_LOOKAHEAD_M and dx * (goal[0] - start[0]) + dy * (goal[1] - start[1]) >= 0
        )

    def _align_at_entry(self, gps, imu, now, tick, elapsed, speeds):
        pose = self._position(gps)
        yaw = self.gnss_heading_deg = self._compass_yaw(imu, now)
        result = self._entry_guidance(pose, yaw)
        result["paused"] = True  # Hold the checkpoint on the selected branch during alignment.
        stamp = gps["last_update"]
        self.heading_fix, self.fix_direction = gps.copy(), None
        error = result["target_heading_error_deg"]
        if self.pivot_start is not None:
            speed_ceiling, _ = self._speed_limits(speeds)
            command, result = self._pivot_step(result, error, pose, yaw, tick, elapsed, speed_ceiling)
            if self.pivot_start is None:
                self.entry_stop = tick, stamp
            return command, result

        self.previous = (0, 0)
        if self.entry_stop is None:
            self.entry_stop = tick, stamp
        started, first_fix = self.entry_stop
        if tick - started >= REJOIN_STATIONARY_TIMEOUT_S and self.stationary_confirmed != ("Ingresso in traccia", started):
            raise RouteStop("Ingresso in traccia: posa ferma non confermata", recovery_action="join_nearby")
        ground_speed, fix_speed = speeds
        if stamp <= first_fix or fix_speed is None or fix_speed > TRACTION_BOOST_STILL_MPS or (
            ground_speed is not None and ground_speed > TRACTION_BOOST_STILL_MPS
        ):
            return self.previous, {**result, "alert": "Ingresso in traccia: attesa della posa ferma."}
        distance = result["goal_distance_m"]
        if distance > self.entry_tolerance:
            if self._begin_rejoin(gps, tick, self.entry_progress, missed_entry=True):
                return self.previous, {**result, "alert": "Ingresso superato. Ricerca di un nuovo raccordo in avanti.",
                                       "recovery": "forward_rejoin_wait"}
            detail = f"Posa fuori dalla zona d’ingresso ({distance:.2f} m, limite {self.entry_tolerance:g} m)"
            raise RouteStop(detail, recovery_action="join_nearby", checks={"entry_distance_m": {
                "ok": False, "detail": detail, "actual": distance, "max": self.entry_tolerance, "unit": "m",
            }})
        if abs(error) <= JOIN_ALIGNMENT_DEG:
            self.entry_progress = self.entry_stop = None
            self.entry_retried = False
            self.progress_pose, self.progress_at = pose, tick
            return self.previous, {**result, "alert": "Ingresso allineato e verificato."}
        if not self.allow_pivot:
            raise RouteStop("Per riallineare il Rover sul posto servono le curve motore in retromarcia")
        if result["boundary_clearance_m"] < self.clearance + PIVOT_MAX_DRIFT_M:
            raise RouteStop("Margine dal geofence insufficiente per la rotazione all’ingresso")
        speed_ceiling, _ = self._speed_limits(speeds)
        return self._pivot_step(result, error, pose, yaw, tick, elapsed, speed_ceiling)

    def _compass_yaw(self, imu, now):
        max_age = self.parameters["compass_max_age_s"]
        heading = compass_heading(imu, now, max_age_s=max_age)
        if heading is None:
            detail = "Bussola WT9011DCL assente, scaduta o da calibrare"
            age = sample_age(now, imu.get("last_update"))
            check = {"ok": False, "detail": detail}
            if age is not None and (age < 0 or age > max_age):
                check.update(actual=age, min=0, max=max_age, unit="s")
            raise RouteStop(detail, checks={"orientation": check}, confirmation="imu")
        return 90 - heading

    def _guidance(self, gps, imu, rtcm, now, offset):
        if self.use_compass:
            self.gnss_heading_deg = self._compass_yaw(imu, now)
        cross_limit = 0.8
        if self.adaptive:
            cross_limit = self.parameters["approach_error_m" if self.approaching else "track_error_m"]
        goal_radius = 0.5
        if self.approaching:
            goal_radius = self.entry_tolerance if self.entry_progress is not None else self.approach_goal
        result = self.route.guidance(
            lat=gps["lat"], lon=gps["lon"], rtk_status=gps["rtk_status"],
            fix_timestamp=gps["last_update"], now=now,
            measured_heading_deg=90 - self.gnss_heading_deg if self.gnss_heading_only else None,
            require_compass=self.use_compass,
            imu_yaw_deg=imu.get("yaw"), imu_age_seconds=sample_age(now, imu.get("last_update")),
            imu_yaw_offset_deg=offset, imu_yaw_sign=self.yaw_sign,
            rtcm_age_seconds=rtcm["age_seconds"], rtcm_connected=rtcm["connected"],
            goal_radius_m=goal_radius,
            entry_extension_m=self.entry_radius if self.straight and not self.approaching else 0,
            ordered=None if self.approaching else self.ordered,
            adaptive=self.adaptive, cross_limit_m=cross_limit,
            allow_pivot=self.allow_pivot, pivot_target=self.pivot_target,
            pivot_threshold_deg=STRAIGHT_ALIGNMENT_DEG if self.use_compass else 90,
            initial_window_m=self.entry_radius if (
                self.use_compass and self.allow_pivot and self.resume_from_m is None and not self.join_nearby
            ) else 0,
            **self.sensor_limits,
        )
        if self.gnss_heading_only:
            if not self.use_compass:
                result["sensor_checks"].pop("imu", None)
                if result["heading_source"] is not None:
                    result["heading_source"] = "Orientamento dai FIX GNSS"
                if abs(result.get("target_heading_error_deg", 0)) >= 90:
                    result["reason"] = "Bersaglio dietro al Rover. Riallinea il Rover e ripeti la misura GNSS."
        if not result["ready"]:
            failed_checks = result.get("failed_checks", {}).copy()
            if "cross_track" in failed_checks:
                key = "approach_error_m" if self.approaching else "track_error_m"
                failed_checks[key] = failed_checks.pop("cross_track")
            raise RouteStop(result["reason"], checks={**result["sensor_checks"], **failed_checks},
                            confirmation=result.get("confirmation"))
        if result["boundary_clearance_m"] < self.clearance:
            detail = "Margine di arresto dal geofence insufficiente"
            raise RouteStop(detail, confirmation="fence", checks={"fence": {
                "ok": False, "detail": detail, "actual": result["boundary_clearance_m"],
                "min": self.clearance, "unit": "m",
            }})
        if result.get("pivot_required") and self.pivot_start is None:
            fault = self._pivot_clearance_fault(self._position(gps))
            if fault is not None:
                raise fault
        if self.approaching:
            result["lookahead_m"] = self.route.controller.lookahead_m
        self.fault_started.pop("fence", None)
        self.fault_started.pop("pivot_fence", None)
        self.fault_started.pop("cross_track", None)
        return result

    def _pivot_clearance_fault(self, pose):
        minimum = self.clearance + PIVOT_MAX_DRIFT_M
        clearance = self.route.boundary_clearance(pose)
        if clearance < minimum:
            detail = "Margine dal geofence insufficiente per la rotazione"
            return RouteStop(detail, confirmation="pivot_fence", checks={"pivot_fence": {
                "ok": False, "detail": detail, "actual": clearance, "min": minimum, "unit": "m",
            }})

    def step(self, gps, imu, rtcm, now, tick, elapsed):
        self._advance_paused_motion_clock(tick)
        ordered = self.ordered
        progress = (ordered.progress, ordered.previous_pose) if ordered is not None else None
        try:
            command, plan = self._step(gps, imu, rtcm, now, tick, elapsed)
        except RouteStop as exc:
            if not self.confirm_faults or not exc.confirmation:
                raise
            if progress is not None:
                ordered.progress, ordered.previous_pose = progress
            if self.entry_progress is not None and exc.confirmation == "rotation_rejoin":
                raise
            route_progress = progress[0] if progress is not None else None
            if exc.confirmed:
                return self._confirmed_fault(exc, gps, tick, route_progress)
            if exc.confirmation == "rotation_rejoin" and self._begin_rejoin(gps, tick, route_progress):
                return self.previous, {"alert": f"{exc}. Attesa prima del riaggancio automatico.",
                                       "paused": True, "recovery": "forward_rejoin_wait", "checks": exc.checks}
            if exc.confirmation in ("fence", "pivot_fence", "cross_track"):
                observations = self._position_faults(gps)
                observations[exc.confirmation] = exc
            elif exc.confirmation == "observed":
                self.pause_motion(tick)
                return self.previous, {"alert": str(exc), "paused": True, "checks": exc.checks}
            else:
                observations = {exc.confirmation: exc}
            try:
                pending = self._observe_faults(observations, gps, tick)
            except RouteStop as confirmed:
                return self._confirmed_fault(confirmed, gps, tick, route_progress)
            self.pause_motion(tick)
            return self.previous, {"alert": str(pending), "paused": True, "checks": pending.checks}
        if not any(command) and plan.get("paused"):
            self.pause_motion(tick)
        else:
            self.motion_paused_at = None
        return command, plan

    def _confirmed_fault(self, fault, gps, tick, progress):
        missed_entry = fault.confirmation == "rotation_overshoot" and self.entry_progress is not None
        can_rejoin = ((fault.confirmation == "cross_track" and not self.approaching)
                      or fault.confirmation in ("rotation_rejoin", "rotation_overshoot"))
        if can_rejoin and self._begin_rejoin(gps, tick, self.entry_progress if missed_entry else progress,
                                            missed_entry=missed_entry):
            self.pause_motion(tick)
            return self.previous, {"alert": f"{fault}. Attesa prima del riaggancio automatico.",
                                   "paused": True, "recovery": "forward_rejoin_wait", "checks": fault.checks}
        raise fault

    def _observe_faults(self, observations, gps, tick):
        pending = []
        confirmed = []
        for key, fault in observations.items():
            if fault is None:
                self.fault_started.pop(key, None)
                continue
            stamp = None
            if key in ("cross_track", "fence", "pivot_fence", "heading", "heading_displacement", "fix_speed"):
                stamp = gps.get("last_update")
            elif key == "rmc_speed":
                stamp = gps.get("speed_update", gps.get("course_update", 0.0))
            started, first_stamp = self.fault_started.setdefault(key, (tick, stamp))
            if tick - started > FAULT_CONFIRM_S and (first_stamp is None or (stamp is not None and stamp > first_stamp)):
                confirmed.append((started, fault))
            pending.append(fault)
        if confirmed:
            fault = min(confirmed, key=lambda item: item[0])[1]
            fault.confirmed = True
            raise fault
        if pending:
            checks = {name: check for fault in pending for name, check in (fault.checks or {}).items()}
            return RouteStop(str(pending[0]), checks=checks, confirmation="observed")

    def pause_motion(self, tick):
        self._advance_paused_motion_clock(tick)
        self.motion_paused_at = tick
        self.previous = (0, 0)

    def _advance_paused_motion_clock(self, tick):
        if self.motion_paused_at is None:
            return
        elapsed = tick - self.motion_paused_at
        for name in ("progress_at", "traction_boost_started", "pivot_pwm_at"):
            started = getattr(self, name)
            if started is not None:
                setattr(self, name, started + elapsed)
        if self.pivot_yaw is not None:
            yaw, started = self.pivot_yaw
            self.pivot_yaw = (yaw, started + elapsed)
        self.motion_paused_at = tick

    def _position_faults(self, gps):
        pose = self._position(gps)
        if self.pending_rejoin is not None or (
            self.entry_progress is not None and (not self.approaching or self._reached_connector_end(pose))
        ):
            clearance = self.mission_route.boundary_clearance(pose)
            if clearance >= self.clearance:
                return {"fence": None}
            detail = "Margine di arresto dal geofence insufficiente"
            checks = {"fence": {"ok": False, "detail": detail, "actual": clearance,
                                "min": self.clearance, "unit": "m"}}
            if self.pending_rejoin is None:
                raise RouteStop("Margine di arresto dal geofence insufficiente all’ingresso", checks=checks)
            return {"fence": RouteStop(detail, checks=checks, confirmation="fence")}
        ordered = None if self.approaching else self.ordered
        progress = (ordered.progress, ordered.previous_pose) if ordered is not None else None
        limit_key = "approach_error_m" if self.approaching else "track_error_m"
        try:
            result, _, _ = self.route.position_checks(
                pose, ordered=ordered, cross_limit_m=self.parameters[limit_key] if self.adaptive else 0.8,
                entry_extension_m=self.entry_radius if self.straight and not self.approaching else 0,
                initial_window_m=self.entry_radius if (
                    self.use_compass and self.allow_pivot and self.resume_from_m is None and not self.join_nearby
                ) else 0)
        finally:
            if progress is not None:
                ordered.progress, ordered.previous_pose = progress
        failed = result["failed_checks"]
        if "fence" not in failed and result["boundary_clearance_m"] < self.clearance:
            failed["fence"] = {"ok": False, "detail": "Margine di arresto dal geofence insufficiente",
                               "actual": result["boundary_clearance_m"], "min": self.clearance, "unit": "m"}
        return {key: RouteStop(failed[key]["detail"], checks={check: failed[key]}, confirmation=key)
                if key in failed else None for key, check in (("fence", "fence"), ("cross_track", limit_key))}

    def monitor_safety(self, gps, imu, rtcm, now, tick, *, paused=False):
        checks = sensor_checks(gps.get("rtk_status"), sample_age(now, gps.get("last_update")),
                               rtcm.get("connected"), rtcm.get("age_seconds"), None, **self.sensor_limits)
        checks.pop("imu")
        self.observe_rtk_recovery(checks, tick)
        observations = {"rtcm": None}
        if not checks["rtcm"]["ok"]:
            observations["rtcm"] = RouteStop(checks["rtcm"]["detail"], checks=checks, confirmation="rtcm")
        compass_ok = not self.use_compass
        if self.use_compass:
            try:
                self.gnss_heading_deg = self._compass_yaw(imu, now)
                compass_ok = True
                observations["imu"] = None
            except RouteStop as exc:
                observations["imu"] = exc
        pose = None
        if checks["rtk"]["ok"]:
            observations["rtk"] = None
            if all(type(gps.get(key)) in (float, int) and abs(gps[key]) <= bound
                   for key, bound in (("lat", 90), ("lon", 180))):
                pose = self._position(gps)
            else:
                observations["rtk"] = RouteStop("Posizione GNSS non valida", confirmation="rtk")
        speeds = self._check_speed(gps, pose, now, observations=observations)
        masked = paused or any(observations.values()) or self.rtk_wait_since is not None
        if masked and self.pivot_start is not None:
            yaw = self.heading_deg(imu) if self.use_compass and compass_ok else None
            observations.update(self._pivot_checks(pose, yaw))
        if masked and pose is not None:
            observations.update(self._position_faults(gps))
            if "pivot_fence" in self.fault_started:
                observations["pivot_fence"] = self._pivot_clearance_fault(pose)
            if compass_ok and self.use_compass and self.pivot_start is None and self.heading_fix is not None:
                try:
                    if self.update_gnss_heading(gps, now):
                        observations["heading_displacement"] = None
                except RouteStop as exc:
                    observations[exc.confirmation] = exc
                try:
                    if self._check_heading(gps, imu, now, speeds[0]):
                        observations["heading"] = None
                except RouteStop as exc:
                    observations[exc.confirmation] = exc
        pending = self._observe_faults(observations, gps, tick)
        self._observe_stationary_wait(gps, tick, speeds, pose)
        if self.rtk_wait_since is not None and pose is not None and self._gps_stationary(speeds):
            if tick - self.rtk_wait_since >= RTK_SETTLE_S:
                self.rtk_wait_since = None
        return checks, speeds, pending

    @staticmethod
    def _gps_stationary(speeds):
        ground_speed, fix_speed = speeds
        return (fix_speed is not None and fix_speed <= TRACTION_BOOST_STILL_MPS
                and (ground_speed is None or ground_speed <= TRACTION_BOOST_STILL_MPS))

    def _observe_stationary_wait(self, gps, tick, speeds, pose):
        if self.pending_rejoin is not None:
            _, started, first_fix = self.pending_rejoin
            phase = "Riaggancio automatico"
        elif self.entry_stop is not None and self.pivot_start is None:
            started, first_fix = self.entry_stop
            phase = "Ingresso in traccia"
        else:
            self.stationary_confirmed = None
            return
        token = (phase, started)
        observed = pose is not None and gps["last_update"] > first_fix and speeds[1] is not None
        stationary = observed and self._gps_stationary(speeds)
        if self.stationary_confirmed == token and observed and not stationary:
            if self.pending_rejoin is not None:
                self.pending_rejoin = (self.pending_rejoin[0], tick, gps["last_update"])
            else:
                self.entry_stop = (tick, gps["last_update"])
            self.stationary_confirmed = None
            return
        if tick - started >= REJOIN_STATIONARY_TIMEOUT_S:
            if self.stationary_confirmed != token:
                raise RouteStop(f"{phase}: posa ferma non confermata",
                                recovery_action="join_nearby" if self.pending_rejoin is None else None)
        elif stationary:
            self.stationary_confirmed = token

    def _begin_rejoin(self, gps, tick, progress, *, missed_entry=False):
        if (not self.adaptive or not self.use_compass or progress is None or self.pending_rejoin is not None
                or (self.entry_progress is not None and (not missed_entry or self.entry_retried))
                or (not missed_entry and self.rejoined_at_m is not None and progress < self.rejoined_at_m + RESUME_MAX_ADVANCE_M)):
            return False
        self.entry_retried = missed_entry
        self.pending_rejoin = (progress, tick, gps["last_update"])
        self.fault_started.pop("cross_track", None)
        self.fault_started.pop("rotation_rejoin", None)
        self.fault_started.pop("rotation_overshoot", None)
        self.previous = (0, 0)
        self.traction_boost_started = None
        self.pivot_start = self.pivot_target = self.pivot_yaw = None
        self.entry_progress = self.entry_stop = None
        self.approach_heading_fix = None
        return True

    def _plan_rejoin(self, gps, imu, now, tick, speeds):
        progress, started, first_fix = self.pending_rejoin
        pose = self._position(gps)
        clearance = self.mission_route.boundary_clearance
        actual_clearance = clearance(pose)
        if actual_clearance < self.clearance:
            detail = "Margine di arresto dal geofence insufficiente"
            raise RouteStop(detail, confirmation="fence", checks={"fence": {
                "ok": False, "detail": detail, "actual": actual_clearance, "min": self.clearance, "unit": "m",
            }})
        ground_speed, fix_speed = speeds
        stationary = (gps["last_update"] > first_fix and fix_speed is not None
                      and fix_speed <= TRACTION_BOOST_STILL_MPS
                      and (ground_speed is None or ground_speed <= TRACTION_BOOST_STILL_MPS))
        if tick - started >= REJOIN_STATIONARY_TIMEOUT_S and self.stationary_confirmed != ("Riaggancio automatico", started):
            raise RouteStop("Riaggancio automatico: posa ferma non confermata")
        if tick - started < REJOIN_SETTLE_S or not stationary:
            return (0, 0), {"alert": "Riaggancio automatico: attesa della posa ferma.",
                            "paused": True, "recovery": "forward_rejoin_wait"}
        heading = self._compass_yaw(imu, now)
        can_pivot = self.align_connectors and self.allow_pivot
        options = {"after_progress": progress, "lookahead": self.mission_route.controller.lookahead_m,
                   "allow_entry_pivot": can_pivot, "entry_radius": self.entry_tolerance}
        try:
            try:
                target, connector = nearby_entry(self.ordered, pose, heading, clearance, self.clearance,
                                                 NEARBY_JOIN_SEARCH_RADIUS_M, **options)
            except RouteStop:
                if not (self.entry_retried and can_pivot and actual_clearance >= self.clearance + PIVOT_MAX_DRIFT_M):
                    raise
                target, connector = nearby_entry(self.ordered, pose, heading, clearance, self.clearance,
                                                 NEARBY_JOIN_SEARCH_RADIUS_M, pivot_before_connector=True, **options)
        except RouteStop as exc:
            raise RouteStop(f"Riaggancio automatico non riuscito: {exc}", checks=exc.checks,
                            recovery_action="join_nearby") from exc
        self.pending_rejoin = None
        self.rejoined_at_m = target
        self._set_entry(target)
        self.approach_goal = RESUME_JOIN_RADIUS_M
        self.route = self.mission_route
        self.approaching = False
        if connector is not None:
            self._set_approach(*connector, fixed_lookahead=True)
        self.progress_pose, self.progress_at = pose, tick
        self.heading_fix = gps.copy()
        self.fix_direction = None
        return (0, 0), {"alert": "Raccordo automatico in avanti verificato.",
                        "paused": True, "recovery": "forward_rejoin"}

    def _step(self, gps, imu, rtcm, now, tick, elapsed):
        if self.yaw_offset is None:
            raise RouteStop("Orientamento iniziale non acquisito")
        max_gap = MAX_WEB_CONTROL_GAP_S if self.adaptive else MAX_MOTOR_RAMP_INTERVAL_S
        if not (0 < elapsed <= max_gap):
            detail = "Ritardo nel ciclo di controllo"
            raise RouteStop(detail, checks={"control_interval_s": {
                "ok": False, "detail": detail, "actual": elapsed, "max": max_gap, "unit": "s",
            }})
        # A longer gap must not increase the maximum change in a single motor command.
        elapsed = min(elapsed, MAX_MOTOR_RAMP_INTERVAL_S)
        speeds = None
        if self.confirm_faults:
            checks, speeds, pending = self.monitor_safety(gps, imu, rtcm, now, tick)
            if pending is not None:
                raise pending
            if self.rtk_wait_since is not None:
                detail = ("RTK FIX tornato. Attesa della posa ferma" if checks["rtk"]["ok"]
                          else checks["rtk"]["detail"])
                return self._hold_for_rtk(detail, checks)
        elif self.align_connectors:
            checks = sensor_checks(gps.get("rtk_status"), sample_age(now, gps.get("last_update")),
                                   rtcm.get("connected"), rtcm.get("age_seconds"), None, **self.sensor_limits)
            checks.pop("imu")
            for key in ("rtk", "rtcm"):
                if not checks[key]["ok"]:
                    raise RouteStop(checks[key]["detail"], checks=checks, confirmation=key)
            if not all(type(value) in (float, int) and abs(value) <= bound
                       for value, bound in ((gps.get("lat"), 90), (gps.get("lon"), 180))):
                raise RouteStop("Posizione GNSS non valida", confirmation="rtk")
            if self.use_compass:
                self._compass_yaw(imu, now)
            speeds = self._check_speed(gps, self._position(gps), now)
        if self.pending_rejoin is not None:
            return self._plan_rejoin(gps, imu, now, tick, speeds)
        if self.entry_progress is not None and (not self.approaching or self._reached_connector_end(self._position(gps))):
            if self.approaching:
                self.route, self.approaching = self.mission_route, False
                self.pivot_start = self.pivot_target = self.pivot_yaw = None
            return self._align_at_entry(gps, imu, now, tick, elapsed, speeds)
        if self.gnss_heading_only and not self.use_compass:
            if self.update_gnss_heading(gps, now):
                self.fault_started.pop("heading_displacement", None)
        try:
            result = self._guidance(gps, imu, rtcm, now, self.yaw_offset)
        except RouteStop as exc:
            if not self.approaching or str(exc) != "Meta raggiunta":
                raise
            if self.entry_progress is not None:
                self.route, self.approaching = self.mission_route, False
                self.pivot_start = self.pivot_target = self.pivot_yaw = None
                return self._align_at_entry(gps, imu, now, tick, elapsed, speeds)
            if self.straight:
                a, b = self.route.path[-2:]
                course = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                yaw = self.heading_deg(imu)
                if abs(angle_delta(yaw - course)) > STRAIGHT_ALIGNMENT_DEG:
                    raise RouteStop("Rover non allineato all'ingresso in traccia")
            self.route = self.mission_route
            self.approaching = False
            result = self._guidance(gps, imu, rtcm, now, self.yaw_offset)
        turning_in_place = self.pivot_start is not None or result.get("pivot_required", False)
        if self.use_compass:
            if turning_in_place:
                # The antenna may sweep a short arc during a pivot.
                self.heading_fix = gps.copy()
                self.fix_direction = None
            else:
                if self.update_gnss_heading(gps, now):
                    self.fault_started.pop("heading_displacement", None)
        result["phase"] = "raccordo" if self.approaching else "traccia"

        pose = self._position(gps)
        ground_speed, fix_speed = speeds if speeds is not None else self._check_speed(gps, pose, now)
        if not turning_in_place and self._check_heading(gps, imu, now, ground_speed):
            self.fault_started.pop("heading", None)

        if self.approaching and not self.gnss_heading_only:
            yaw = self.yaw_offset + self.yaw_sign * imu["yaw"]
            if self.approach_heading_fix is None:
                self.approach_heading_fix = (*pose, yaw)
            elif math.dist(pose, self.approach_heading_fix[:2]) >= 0.6:
                x, y, old_yaw = self.approach_heading_fix
                direction = math.degrees(math.atan2(pose[1] - y, pose[0] - x))
                mean_yaw = old_yaw + 0.5 * angle_delta(yaw - old_yaw)
                if abs(angle_delta(direction - mean_yaw)) > 45:
                    raise RouteStop("Spostamento GNSS incoerente con il muso nel raccordo")
                self.approach_heading_fix = (*pose, yaw)
        speed_ceiling, alerts = self._speed_limits((ground_speed, fix_speed))
        if alerts:
            result["alert"] = "Rallentamento: " + " / ".join(alerts)
        bearing_error = result.get("target_heading_error_deg", 0)
        if turning_in_place:
            self.traction_boost_started = None
            yaw = self.heading_deg(imu)
            return self._pivot_step(result, bearing_error, pose, yaw, tick, elapsed, speed_ceiling)
        if self.progress_pose is None or math.dist(pose, self.progress_pose) >= 0.2:
            self.progress_pose, self.progress_at = pose, tick
        traction_boost = (
            self.adaptive and self.use_compass and self.confirm_faults and self.motors.start_pct >= 40
            and self.motors.min_pct < self.motors.max_pct
            and tick - self.progress_at >= TRACTION_BOOST_AFTER_S
            and speed_ceiling == self.max_speed
            and ground_speed is not None and fix_speed is not None
            and max(ground_speed, fix_speed) <= TRACTION_BOOST_STILL_MPS
            and math.dist(pose, self.progress_pose) < TRACTION_BOOST_STILL_M
            and abs(bearing_error) <= STRAIGHT_ALIGNMENT_DEG
            and ((self.repeat_loop and not self.approaching) or result["goal_distance_m"] >= TRACTION_BOOST_RESERVE_M)
            and self.route.boundary_clearance(pose) >= self.clearance + TRACTION_BOOST_RESERVE_M
        )
        if self.traction_boost_started is not None and not traction_boost and (
            math.dist(pose, self.progress_pose) >= TRACTION_BOOST_STILL_M
            or any(value is not None and value > TRACTION_BOOST_STILL_MPS for value in (ground_speed, fix_speed))
        ):
            self.progress_pose, self.progress_at = pose, tick
        traction_stage = None
        if traction_boost:
            if self.traction_boost_started is None:
                self.traction_boost_started = tick
            step = int((tick - self.traction_boost_started) / TRACTION_BOOST_STEP_S)
            traction_stage = min(self.motors.max_pct, self.motors.min_pct + (step + 1) * TRACTION_BOOST_STEP_PCT)
            timed_out = self.motors.min_pct + step * TRACTION_BOOST_STEP_PCT >= self.motors.max_pct
        else:
            self.traction_boost_started = None
            timed_out = tick - self.progress_at > (6 if self.adaptive else 4)
        stalled_for = tick - self.progress_at
        if timed_out:
            detail = (f" dopo il recupero trazione (SX {self.previous[0]}%, DX {self.previous[1]}%)"
                      if self.adaptive else "")
            raise RouteStop("Rover fermo nonostante il comando di trazione" + detail)

        remaining = max(result["goal_distance_m"], result.get("remaining_route_m", 0))
        recorded_speed = (self.route.recorded_speed_near(self.ordered)
                          if self.adaptive and not self.approaching else None)
        speed = self.cruise if recorded_speed is None else recorded_speed * self.parameters["speed_scale"]
        near_entry = self.approaching and self.entry_progress is not None and remaining <= SUPERVISED_LOOKAHEAD_M
        if near_entry:
            speed *= max(0.5, remaining / SUPERVISED_LOOKAHEAD_M)
        if not self.approaching and not self.repeat_loop:
            speed *= min(1.0, remaining / 1.5)
        curvature = result["curvature_1pm"]
        if self.adaptive and not self.approaching:
            maximum = math.nextafter(2.0 / self.motors.track_width_m, 0.0)
            if self.gnss_heading_only:
                curvature *= self.parameters["steering_gain"]
            curvature = max(-maximum, min(maximum, curvature))
            if recorded_speed is None:
                speed *= max(0.4, result["lookahead_m"] / self.route.controller.lookahead_m)
        traction_pct = 0
        straight_target = None
        if self.adaptive and not near_entry:
            recorded_pwm = 0 if self.approaching else (self.route.recorded_pwm_near(self.ordered) or 0)
            if recorded_speed is None and remaining > 1.5 and abs(bearing_error) <= 20:
                traction_pct = recorded_pwm
            straight_pwm = self.parameters.get("straight_pwm_pct", 0)
            if (self.supervised and straight_pwm >= self.motors.min_pct > 0
                    and not self.approaching and abs(bearing_error) <= STRAIGHT_MAX_TURN_DEG
                    and not alerts and not traction_boost and abs(curvature) * self.motors.track_width_m <= .25
                    and (self.repeat_loop or remaining > STRAIGHT_CHECK_M)
                    and self.ordered.is_straight_ahead(STRAIGHT_CHECK_M, STRAIGHT_MAX_TURN_DEG)):
                speed_ceiling = self.parameters["max_speed_mps"]
                # Leave room to ramp back down before the 2 m straight window ends.
                preview = STRAIGHT_CHECK_M + 1.5
                braking = (max(self.previous) > 50 or straight_pwm > 50) and (
                    (not self.repeat_loop and remaining <= preview)
                    or not self.ordered.is_straight_ahead(preview, STRAIGHT_MAX_TURN_DEG))
                straight_target = min(50, straight_pwm) if braking else straight_pwm
            if stalled_for >= 1.5:
                traction_pct = max(traction_pct, recorded_pwm, 40)
            if stalled_for >= TRACTION_BOOST_AFTER_S:
                traction_pct = self.motors.max_pct if traction_stage is None else traction_stage
        if self.adaptive:
            result.update(gnss_speed_mps=ground_speed, fix_speed_mps=fix_speed, speed_ceiling_mps=speed_ceiling,
                          recorded_speed_mps=recorded_speed)
            if stalled_for >= TRACTION_BOOST_AFTER_S and not self.approaching and curvature:
                curvature = self.motors.recovery_curvature(curvature, max(20, self.motors.min_pct), speed_ceiling)
                result["traction_recovery"] = True
        command = self.motors.commands(
            speed_mps=speed if traction_stage is None else 0, curvature_1pm=curvature, elapsed_s=elapsed,
            previous_left_pct=self.previous[0], previous_right_pct=self.previous[1],
            fit_curve=self.loop or self.adaptive, traction_pct=traction_pct,
            # At verified standstill the rolling calibration overestimates speed.
            max_center_mps=None if traction_boost else speed_ceiling,
            max_wheel_pct=traction_stage, straight_target=straight_target,
        )
        if traction_stage is not None:
            detail = (f"Recupero trazione al {traction_stage:g}% PWM" if max(command) >= traction_stage
                      else f"Recupero trazione verso il {traction_stage:g}% PWM")
            result.update(alert=detail, recovery="traction_boost", attempted_pwm=traction_stage)
        result["command_curvature_1pm"] = curvature
        if self.supervised:
            result["straight_target_pct"] = straight_target
            result["slowdown"] = bool(alerts)
            result["straight_braking"] = straight_target is not None and straight_target < straight_pwm
        self.previous = command
        return command, result

    def _check_heading(self, gps, imu, now, ground_speed):
        course_time = gps.get("course_update", 0.0)
        if ((self.use_compass or not self.gnss_heading_only)
                and ground_speed is not None and ground_speed >= 0.5 and 0 <= now - course_time <= 1.5):
            gps_yaw = 90 - _finite(gps.get("heading"), "direzione GNSS")
            imu_yaw = self.heading_deg(imu)
            disagreement = abs((gps_yaw - imu_yaw + 180) % 360 - 180)
            agrees_with_fixes = not self.use_compass or (
                self.fix_direction is not None and now - self.fix_direction[1] <= MAX_FIX_AGE_S
                and abs(angle_delta(self.fix_direction[0] - imu_yaw)) > 45
            )
            if disagreement > 45 and agrees_with_fixes:
                raise RouteStop("Direzione GNSS e IMU incoerenti", confirmation="heading")
            return True


    def _speed_limits(self, speeds):
        ceiling = self.max_speed if self.adaptive or self.motors.min_pct else None
        alerts = []
        if self.adaptive:
            ground_speed, fix_speed = speeds
            for name, measured, slowdown, limit in (
                    ("RMC", ground_speed, self.rmc_slowdown_speed, self.rmc_speed_limit),
                    ("tra FIX", fix_speed, self.slowdown_speed, self.fix_speed_limit)):
                if measured is not None and measured > slowdown:
                    ratio = (limit - measured) / (limit - slowdown)
                    ceiling = min(ceiling, self.max_speed * max(0.0, ratio))
                    alerts.append(f"Velocita {name} {measured:.2f} m/s")
        return ceiling, alerts

    def observe_rtk_recovery(self, checks, tick):
        rtk = checks["rtk"]
        if self.rtk_wait_since is not None and tick - self.rtk_wait_since >= RTK_RECOVERY_TIMEOUT_S:
            detail = rtk["detail"] if not rtk["ok"] else "Posa ferma non confermata"
            raise RouteStop(f"{detail}. Ripresa RTK scaduta dopo {RTK_RECOVERY_TIMEOUT_S:g} s", checks=checks)
        if not rtk["ok"]:
            if self.rtk_wait_since is None:
                self.rtk_wait_since = tick
            # Measure stationarity with fixes acquired after the outage.
            self.last_fix = self.fix_speed = self.fix_interval = None

    def _hold_for_rtk(self, detail, checks):
        return (0, 0), {"alert": detail, "paused": True, "checks": checks}

    def _read_ground_speed(self, gps, now):
        ground_speed = None
        stamp = gps.get("speed_update", gps.get("course_update", 0.0))
        if stamp and 0 <= now - stamp <= 1.5:
            try:
                ground_speed = _finite(gps.get("speed_kmh"), "velocita GNSS") / 3.6
            except ValueError as exc:
                raise RouteStop(str(exc), confirmation="rmc") from exc
            if ground_speed < 0:
                raise RouteStop("Velocita GNSS negativa", confirmation="rmc")
        return ground_speed, stamp

    def _read_fix_speed(self, gps, pose, supervised):
        fix_time = gps["last_update"]
        utc = self._fix_epoch(gps)
        if self.last_fix is None:
            self.last_fix = (fix_time, utc, pose)
        elif fix_time != self.last_fix[0]:
            previous_time, previous_utc, previous_pose = self.last_fix
            receive_interval = fix_time - previous_time
            interval = receive_interval
            if utc is not None and previous_utc is not None:
                # Wrap midnight to the shortest signed interval, preserving backward epochs.
                half_day = SECONDS_PER_DAY / 2
                interval = (utc - previous_utc + half_day) % SECONDS_PER_DAY - half_day
            if interval <= 0 or receive_interval <= 0:
                raise RouteStop("Spostamento GNSS incompatibile: timestamp FIX non crescente", confirmation="fix_clock")
            if abs(interval - receive_interval) > MAX_FIX_CLOCK_DIFFERENCE_S:
                raise RouteStop(f"Intervallo FIX incoerente (GNSS {interval:.3f} s, "
                                f"ricezione {receive_interval:.3f} s)", confirmation="fix_clock")
            self.fix_interval = interval
            self.fix_speed = math.dist(pose, previous_pose) / interval
            # A single displaced FIX must not become the origin of a second speed spike.
            if not supervised or self.fix_speed <= self.fix_speed_limit:
                self.last_fix = (fix_time, utc, pose)
        return self.fix_speed, fix_time

    def _check_speed(self, gps, pose, now, *, observations=None):
        supervised = observations is not None
        values = {}
        for key, read in (
                ("rmc", lambda: self._read_ground_speed(gps, now)),
                ("fix_clock", lambda: self._read_fix_speed(gps, pose, supervised) if pose is not None else (None, None))):
            try:
                values[key], sample = read()
            except RouteStop as exc:
                if not supervised:
                    raise
                observations[key] = exc
                values[key] = None
                continue
            if sample and supervised:
                observations[key] = None
        ground_speed, fix_speed = values["rmc"], values["fix_clock"]
        for source, value, limit, reason in (
                ("rmc", ground_speed, self.rmc_speed_limit, "Velocita GNSS oltre il limite"),
                ("fix", fix_speed, self.fix_speed_limit, "Spostamento GNSS incompatibile con il limite di velocita")):
            if value is None:
                continue
            fault = None
            if value > limit:
                rmc = "assente" if ground_speed is None else f"{ground_speed:.3f} m/s"
                fixes = "assente" if fix_speed is None else f"{fix_speed:.3f} m/s"
                interval = "assente" if self.fix_interval is None else f"{self.fix_interval:.3f} s"
                detail = (f"{reason} (limite {limit:.3f} m/s, RMC {rmc}, "
                          f"tra FIX {fixes}, PWM SX/DX {self.previous[0]}/{self.previous[1]}%, "
                          f"intervallo FIX {interval})")
                fault = RouteStop(detail, checks={f"{source}_speed_mps": {
                    "ok": False, "detail": detail, "actual": value, "max": limit, "unit": "m/s",
                }}, confirmation=f"{source}_speed" if supervised else None)
                if not supervised:
                    raise fault
            if supervised:
                observations[f"{source}_speed"] = fault
        return ground_speed, fix_speed

    @staticmethod
    def _fix_epoch(gps):
        if "fix_utc_sod" not in gps:
            return None
        epoch = gps["fix_utc_sod"]
        if not isinstance(epoch, (int, float)) or not 0 <= epoch < SECONDS_PER_DAY:
            raise RouteStop("Ora GNSS del FIX assente o non valida", confirmation="fix_clock")
        return epoch

    def _pivot_checks(self, pose, yaw, error=None):
        start_pose, left_turn = self.pivot_start
        checks = {}
        if error is None and pose is not None and yaw is not None:
            target = self.pivot_target
            if target is not None:
                error = round(angle_delta(math.degrees(math.atan2(target[1] - pose[1], target[0] - pose[0])) - yaw), 2)
        angles = rotation_angles(yaw, error) if yaw is not None and error is not None else {}
        if yaw is not None:
            direction = 1 if left_turn else -1
            backwards = direction * angle_delta(yaw - self.pivot_peak_yaw) <= -PIVOT_PROGRESS_DEG
            detail = "Rotazione IMU opposta al comando"
            checks["rotation_reverse"] = RouteStop(detail, checks={"rotation_reverse": {
                "ok": False, "detail": detail, **angles,
            }}, confirmation="rotation_reverse") if backwards else None
        if pose is not None:
            drift_limit = self.parameters["pivot_drift_m"]
            drift = math.dist(pose, start_pose)
            checks["rotation_rejoin"] = None
            if drift > drift_limit:
                detail = f"Rotazione oltre il limite di spostamento ({drift:.2f}/{drift_limit:.2f} m)"
                checks["rotation_rejoin"] = RouteStop(detail, checks={"pivot_drift_m": {
                    "ok": False, "detail": detail, "actual": drift, "max": drift_limit, "unit": "m", **angles,
                }}, confirmation="rotation_rejoin")
        if error is not None:
            overshot = abs(error) > JOIN_ALIGNMENT_DEG and (error > 0) != left_turn
            detail = "Rotazione oltre il bersaglio, inversione non consentita"
            checks["rotation_overshoot"] = RouteStop(detail, checks={"rotation_overshoot": {
                "ok": False, "detail": detail, "actual": abs(error), "max": JOIN_ALIGNMENT_DEG, "unit": "°", **angles,
            }}, confirmation="rotation_overshoot") if overshot else None
        return checks

    def _pivot_step(self, result, error, pose, yaw, tick, elapsed, speed_ceiling=None):
        result["phase"] = "rotazione"
        angles = rotation_angles(yaw, error)
        result.update(angles)
        if self.pivot_start is None:
            # Keep the same target and turn direction across the wrap at 180 degrees.
            self.pivot_target = (result["target"]["x_east_m"], result["target"]["y_north_m"])
            self.pivot_start = (pose, error > 0)
            self.pivot_yaw = (yaw, tick)
            self.pivot_peak_yaw = yaw
            self.pivot_pwm = self.motors.min_pct
            self.pivot_pwm_at = tick
            self.previous = (0, 0)
            return self.previous, result
        _, left_turn = self.pivot_start
        direction = 1 if left_turn else -1
        last_yaw, last_turn = self.pivot_yaw
        checks = self._pivot_checks(pose, yaw, error)
        if self.confirm_faults and not (self.entry_progress is not None and checks["rotation_rejoin"] is not None):
            pending = self._observe_faults(checks, {}, tick)
            if pending is not None:
                # Preserve the immediate forward rejoin on excessive pivot drift.
                if checks["rotation_rejoin"] is not None:
                    raise checks["rotation_rejoin"]
                raise pending
        else:
            for fault in checks.values():
                if fault is not None:
                    raise fault
        from_peak = direction * angle_delta(yaw - self.pivot_peak_yaw)
        if from_peak > 0:
            self.pivot_peak_yaw = yaw
        if abs(error) <= JOIN_ALIGNMENT_DEG:
            self.pivot_start = None
            self.pivot_target = None
            self.progress_pose, self.progress_at = pose, tick
            self.previous = (0, 0)
            return self.previous, result
        if direction * angle_delta(yaw - last_yaw) >= PIVOT_PROGRESS_DEG:
            last_turn = tick
            self.pivot_yaw = (yaw, tick)
        stalled_for = tick - last_turn
        stall_limit = self.parameters["pivot_seconds"]
        if stalled_for >= stall_limit:
            detail = f"Rotazione senza progresso ({stalled_for:.1f}/{stall_limit:g} s)"
            raise RouteStop(detail, checks={"pivot_seconds": {
                "ok": False, "detail": detail, "actual": stalled_for, "max": stall_limit, "unit": "s", **angles,
            }})
        if (self.adaptive and self.motors.start_pct >= 40 and self.pivot_pwm < self.motors.max_pct
                and tick - max(last_turn, self.pivot_pwm_at) >= PIVOT_RECOVERY_STEP_S):
            if not any(self.previous):
                detail = "Soglia di trazione incompatibile con il limite di velocità"
                raise RouteStop(detail, checks={"rotation": {"ok": False, "detail": detail, **angles}},
                                confirmation="rotation")
            self.pivot_pwm = min(self.motors.max_pct, self.pivot_pwm + PIVOT_RECOVERY_STEP_PCT)
            self.pivot_pwm_at = tick
            result.update(alert=f"Rotazione lenta. Tentativo al {self.pivot_pwm:g}% PWM.",
                          recovery="pivot_pwm", attempted_pwm=self.pivot_pwm)
        self.previous = self.motors.pivot(left_turn, elapsed, self.previous, max_center_mps=speed_ceiling,
                                         traction_pct=self.pivot_pwm)
        self.fault_started.pop("rotation", None)
        return self.previous, result


async def supervise(follower, driver, snapshot, read_operator, *, log, ready=None, clock=time.monotonic):
    """One run per invocation. A lost hold or any failed check ends the run."""
    last_hold = None
    last_step = None
    last_status = None
    deadline = clock() + READY_TIMEOUT_S
    try:
        while clock() < deadline:
            tick = clock()
            keys = read_operator()
            if keys is None or b"q" in keys.lower():
                raise RouteStop("Stop operatore")
            if b" " in keys:
                last_hold = tick

            if last_step is None and ready is not None:
                state = snapshot()
                status = (state[0]["rtk_status"], state[2]["connected"],
                          0 <= state[-1] - state[1]["last_update"] <= 0.5)
                if status != last_status:
                    ready(*status)
                    last_status = status

            if last_step is None and last_hold is not None:
                follower.align(*snapshot())
                tick = clock()
                if tick - last_hold > HOLD_TIMEOUT_S:
                    raise RouteStop("Comando di presenza scaduto durante il calcolo del raccordo")
                last_step = tick - PERIOD_S
                deadline = math.inf if follower.repeat_loop else tick + follower.run_seconds

            if last_step is not None:
                if tick - last_hold > HOLD_TIMEOUT_S:
                    raise RouteStop("Comando di presenza operatore scaduto")
                state = snapshot()
                command, plan = follower.step(*state, tick, tick - last_step)
                driver.set_motors(*command)
                last_step = tick
                log({"timestamp": state[-1], "left_pct": command[0], "right_pct": command[1], **plan})
            await asyncio.sleep(PERIOD_S)
        reason = ("Tempo massimo della prova raggiunto" if last_step is not None
                  else "Attesa avvio scaduta")
        raise RouteStop(reason)
    finally:
        driver.stop()


async def run_on_pi(follower, log):
    import select
    import termios
    import tty

    from modules.gps import GPSReader
    from modules.imu import IMUReader
    from modules.motor import MotorDriver
    from modules.rtcm_client import RTCMClient

    host = os.environ.get("BASE_TAILSCALE_HOST", "").strip()
    if not host:
        raise ValueError("BASE_TAILSCALE_HOST mancante")
    if not sys.stdin.isatty():
        raise ValueError("Serve un terminale supervisionato")
    gps, imu = GPSReader(), IMUReader()
    rtcm = RTCMClient(host, os.environ.get("BASE_RTCM_PORT", "5000"), gps.write_rtcm)
    fd = sys.stdin.fileno()
    original_tty = termios.tcgetattr(fd)
    loop = asyncio.get_running_loop()
    controller_task = asyncio.current_task()
    for sig in (signal.SIGHUP, signal.SIGTERM):
        loop.add_signal_handler(sig, controller_task.cancel)

    def read_operator():
        if not select.select([fd], [], [], 0)[0]:
            return b""
        return os.read(fd, 256) or None

    def snapshot():
        gnss_data = gps.get_data()
        imu_data = imu.get_data()
        corrections = rtcm.snapshot()
        return gnss_data, imu_data, corrections, time.time()

    def ready(fix, corrections, imu_fresh):
        print(f"Sensori: GNSS {fix}, RTCM {'connesso' if corrections else 'assente'}, "
              f"IMU {'attiva' if imu_fresh else 'in attesa'}", flush=True)

    with MotorDriver() as driver:
        gps.start()
        imu.start()
        correction_task = asyncio.create_task(rtcm.run())
        try:
            tty.setcbreak(fd)
            print("Dopo RTK FIX, tieni premuto Spazio per partire. Rilascia o premi Q per terminare.", flush=True)
            await supervise(follower, driver, snapshot, read_operator, log=log, ready=ready)
        finally:
            correction_task.cancel()
            gps.stop()
            imu.stop()
            termios.tcsetattr(fd, termios.TCSADRAIN, original_tty)
            await asyncio.gather(correction_task, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mission", default=MISSION, help="Nome del JSON nella cartella missions.")
    parser.add_argument("--until-sample", type=int, help="Termina il percorso al sample_index indicato.")
    parser.add_argument("--approach-reference", help="Traccia FIX con marcia avanti e posa finale ancora attuale.")
    parser.add_argument("--reference-includes-reverse", action="store_true",
                        help="Usa anche la marcia indietro per stimare il muso dalla traccia FIX.")
    parser.add_argument("--straight-approach", action="store_true", help="Usa solo un raccordo in linea retta.")
    parser.add_argument("--entry-radius", type=float, choices=ENTRY_RADII_M,
                        help="Raggio di ingresso in traccia in metri.")
    parser.add_argument("--profile", type=Path, help="Profilo locale misurato. Senza profilo verifica soltanto la geometria.")
    parser.add_argument("--log", type=Path, default=Path("replay_run.jsonl"))
    args = parser.parse_args()
    try:
        mission = load_mission(ROOT / "missions", args.mission)
        if args.until_sample is not None:
            points = mission.get("points")
            if not isinstance(points, list):
                raise ValueError("La missione non contiene una lista di punti")
            matching = [i for i, point in enumerate(points)
                        if isinstance(point, dict) and point.get("sample_index") == args.until_sample]
            if len(matching) != 1 or matching[0] < 1:
                raise ValueError("Punto di arrivo non valido o ambiguo")
            mission["points"] = points[:matching[0] + 1]
        fence = load_geofence(ROOT / "Geofencing", GEOFENCE)
        route = RouteReplay(mission, fence)
        print(f"{args.mission}: {len(route.path)} punti, {route.length_m:.2f} m nel geofence")
        reference = None
        if args.straight_approach and not args.approach_reference:
            raise ValueError("Il raccordo rettilineo richiede --approach-reference")
        if args.approach_reference:
            reference = heading_reference(
                load_mission(ROOT / "missions", args.approach_reference),
                include_reverse=args.reference_includes_reverse,
            )
        if args.profile is None:
            return 0
        profile = json.loads(args.profile.read_text(encoding="utf-8-sig"))
        follower = RoverFollower(route, profile, approach_reference=reference,
                                 straight=args.straight_approach, entry_radius=args.entry_radius)
        # Keep the browser server and this process from sharing serial/GPIO ownership.
        # Stop the server first. GPIO claim failure also aborts before issuing motion.
        with args.log.open("x", encoding="utf-8", buffering=1) as stream:
            def log(event):
                print(json.dumps(event, ensure_ascii=False), file=stream)

            try:
                asyncio.run(run_on_pi(follower, log))
            except (RouteStop, KeyboardInterrupt, asyncio.CancelledError) as exc:
                reason = str(exc) or "Interrotto"
                log({"stop": reason})
                print(f"STOP: {reason}")
                return 0 if reason == "Meta raggiunta" else 1
            except Exception as exc:
                log({"stop": str(exc)})
                raise
    except (OSError, ValueError, TypeError, ImportError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
