"""Validated GNSS route preview for the Rover.

This module has no hardware side effects. Motor actuation needs measured
calibration, an obstacle monitor and an independent safety chain.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
import json
import math
from pathlib import Path

from modules.pure_pursuit import EARTH_RADIUS_M, PurePursuitController, latlon_to_local_xy

MAX_FIX_AGE_S = 1.5
MAX_RTCM_AGE_S = 4.0
MAX_IMU_AGE_S = 0.5
WEB_LOOKAHEAD_M = 3.0
WEB_LOOKAHEAD_AT_45_DEG_M = 1.5
WEB_MIN_LOOKAHEAD_M = 0.5


def _finite(value, name):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} non numerico") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} non finito")
    return number


def sample_age(now, timestamp):
    if not timestamp:
        return None
    try:
        return _finite(now, "ora") - _finite(timestamp, "ora campione")
    except ValueError:
        return None


def _freshness(label, age, limit):
    try:
        age = _finite(age, f"età {label}")
    except ValueError:
        return {"ok": False, "detail": f"{label}: età del dato indisponibile",
                "actual": None, "min": 0, "max": limit, "unit": "s"}
    ok = 0 <= age <= limit
    state = "" if ok else " · orario futuro" if age < 0 else " · dato obsoleto"
    detail = f"{label}: {age:.2f} s (limite {limit:g} s){state}"
    return {"ok": ok, "detail": detail, "actual": age, "min": 0, "max": limit, "unit": "s"}


def sensor_checks(rtk_status, fix_age, rtcm_connected, rtcm_age, imu_age, *,
                  fix_max_age_s=MAX_FIX_AGE_S, rtcm_max_age_s=MAX_RTCM_AGE_S):
    rtk = (_freshness("RTK FIX", fix_age, fix_max_age_s) if rtk_status == "FIX"
           else {"ok": False, "detail": f"RTK FIX assente (stato {rtk_status or 'sconosciuto'})",
                 "actual": rtk_status, "expected": "FIX"})
    rtcm = (_freshness("Correzioni RTCM", rtcm_age, rtcm_max_age_s) if rtcm_connected
            else {"ok": False, "detail": "Correzioni RTCM non connesse",
                  "actual": rtcm_connected, "expected": True})
    return {"rtk": rtk, "rtcm": rtcm, "imu": _freshness("IMU", imu_age, MAX_IMU_AGE_S)}

def _distance_to_segment(point, start, end):
    vx, vy = end[0] - start[0], end[1] - start[1]
    length_sq = vx * vx + vy * vy
    if length_sq <= 1e-12:
        return math.dist(point, start)
    t = max(0.0, min(1.0, ((point[0] - start[0]) * vx + (point[1] - start[1]) * vy) / length_sq))
    return math.dist(point, (start[0] + t * vx, start[1] + t * vy))


def _inside(point, polygon):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:]):
        if (ay > y) != (by > y):
            crossing = ax + (y - ay) * (bx - ax) / (by - ay)
            if x < crossing:
                inside = not inside
    return inside


class OrderedRoute:
    """Track progress on the active branch, including across a closed route's seam."""

    def __init__(self, path, *, cyclic=False, curve_lookahead=(WEB_LOOKAHEAD_AT_45_DEG_M, WEB_MIN_LOOKAHEAD_M),
                 accept_averaged_target=None):
        self.path = path
        self.cyclic = cyclic
        self.curve_lookahead = curve_lookahead
        self.accept_averaged_target = accept_averaged_target
        self.distances = [0.0]
        for start, end in zip(path, path[1:]):
            self.distances.append(self.distances[-1] + math.dist(start, end))
        self.progress = 0.0
        self.previous_pose = None

    @property
    def length(self):
        return self.distances[-1]

    def distance_in_lap(self, distance):
        return distance % self.length if self.cyclic else distance

    def remaining(self, progress):
        return self.length - self.distance_in_lap(progress)

    def lap_offsets(self, lower, upper):
        if not self.cyclic:
            return (0.0,)
        return (lap * self.length for lap in range(int(lower // self.length), int(upper // self.length) + 1))

    def target(self, pose, lookahead, *, initial_window_m=0):
        advance = (initial_window_m if self.previous_pose is None
                   else 1.3 * math.dist(pose, self.previous_pose))
        # An unchanged FIX never advances the window to a different branch.
        # A curved segment can be longer than the measured chord.
        upper = self.progress + advance
        if not self.cyclic:
            upper = min(self.length, upper)
        lower = max(0.0, self.progress - 0.25)
        best_distance = math.inf
        best_progress = self.progress
        for offset in self.lap_offsets(lower, upper):
            first = max(0, bisect_left(self.distances, lower - offset) - 1)
            last = min(len(self.path) - 1, bisect_right(self.distances, upper - offset))
            for index in range(first, last):
                start, end = self.path[index:index + 2]
                along, until = self.distances[index:index + 2]
                length = until - along
                along, until = along + offset, until + offset
                dx, dy = end[0] - start[0], end[1] - start[1]
                projection = along + ((pose[0] - start[0]) * dx + (pose[1] - start[1]) * dy) / length
                projection = max(lower, along, min(upper, until, projection))
                fraction = (projection - along) / length
                distance = math.dist(pose, (start[0] + dx * fraction, start[1] + dy * fraction))
                if distance < best_distance:
                    best_distance, best_progress = distance, projection

        self.previous_pose = pose
        self.progress = max(self.progress, best_progress)
        return self.point_ahead(lookahead), best_distance, self.remaining(self.progress)

    def point_ahead(self, distance):
        return self.point_at(self.progress + distance)

    def is_straight_ahead(self, distance, max_turn_deg):
        # Check intermediate headings too, including S-bends and the seam of a loop.
        steps = 8
        start = self.point_ahead(0)
        headings = []
        for i in range(1, steps + 1):
            end = self.point_ahead(distance*i/steps)
            if math.dist(start, end) < .99*distance/steps:
                return False
            yaw = math.degrees(math.atan2(end[1]-start[1], end[0]-start[0]))
            if any(abs((yaw-old+180) % 360-180) > max_turn_deg for old in headings):
                return False
            headings.append(yaw)
            start = end
        return True

    def point_at(self, distance):
        distance = max(0.0, min(self.length, self.distance_in_lap(distance)))
        index = max(0, bisect_left(self.distances, distance) - 1)
        along, until = self.distances[index:index + 2]
        fraction = (distance - along) / (until - along)
        return tuple(a + (b - a) * fraction for a, b in zip(self.path[index], self.path[index + 1]))

    def _pursuit_target(self, distance):
        center = self.point_ahead(distance)
        if self.accept_averaged_target is None:
            return center
        step = 0.15
        if not self.cyclic:
            # Keep the window centered and converge to the endpoint.
            step = min(step, (self.remaining(self.progress) - distance) / 2)
        if step <= 0:
            return center
        points = (self.point_ahead(distance - 2 * step), self.point_ahead(distance - step), center,
                  self.point_ahead(distance + step), self.point_ahead(distance + 2 * step))
        averaged = tuple(sum(value * weight for value, weight in zip(axis, (1, 2, 3, 2, 1))) / 9
                         for axis in zip(*points))
        return averaged if self.accept_averaged_target(averaged) else center

    def adaptive_target(self, pose, yaw, nominal):
        def bearing(target):
            direction = math.atan2(target[1] - pose[1], target[0] - pose[0])
            return (math.degrees(direction - yaw) + 180) % 360 - 180

        nominal_target = self._pursuit_target(nominal)
        nominal_bearing = bearing(nominal_target)
        nominal_error = abs(nominal_bearing)
        middle, minimum = (min(value, nominal) for value in self.curve_lookahead)
        if nominal_error <= 45:
            fraction = max(0.0, (nominal_error - 20) / 25)
            distance = nominal - (nominal - middle) * fraction
        else:
            fraction = min(1.0, (nominal_error - 45) / 25)
            distance = middle - (middle - minimum) * fraction
        # Probe the same ordered branch at shorter distances. Keep its samples intact.
        shorter = [max(minimum, distance - index * 0.10)
                   for index in range(math.ceil((distance - minimum) / 0.10) + 1)]
        longer = [min(nominal, distance + index * 0.10)
                  for index in range(1, math.ceil((nominal - distance) / 0.10) + 1)]
        forward = behind = None
        for probe in shorter + longer:
            target = nominal_target if probe == nominal else self._pursuit_target(probe)
            if math.dist(pose, target) <= 0.01:
                continue
            error = bearing(target)
            candidate = target, probe, error
            if abs(error) < 90:
                if forward is None:
                    forward = candidate
                # When the nominal target is already in a bend, prefer a target
                # that shows the turn over a shorter target still on the straight.
                if not 20 < nominal_error < 90 or error * math.copysign(1, nominal_bearing) >= 12:
                    return candidate
            elif behind is None or probe < behind[1]:
                behind = candidate
        if forward is None and behind is None:
            raise ValueError("Nessun bersaglio distinto dalla posizione del Rover")
        return forward or behind


class RouteReplay:
    """Geometry and fail-closed checks for a single route and geofence."""

    def __init__(self, mission, geofence, lookahead_m=2.2, margin_m=0.75, *, selected_geofence=None):
        points = mission.get("points")
        if not isinstance(points, list) or not 2 <= len(points) <= 10_000:
            raise ValueError("La traccia richiede da 2 a 10000 punti")
        self.origin_lat = _finite(points[0].get("lat"), "latitudine")
        self.origin_lon = _finite(points[0].get("lon"), "longitudine")
        if not (-90 <= self.origin_lat <= 90 and -180 <= self.origin_lon <= 180):
            raise ValueError("Coordinate fuori intervallo")
        self.path = []
        self.recorded_outputs = []
        recordings = []
        previous_time = None
        for index, item in enumerate(points):
            lat = _finite(item.get("lat"), f"latitudine punto {index + 1}")
            lon = _finite(item.get("lon"), f"longitudine punto {index + 1}")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError(f"Coordinate fuori intervallo al punto {index + 1}")
            planned = mission.get("path_kind") == "edited" and item.get("kind") == "waypoint"
            if planned and any(key in item for key in ("rtk_status", "fix_timestamp", "timestamp")):
                raise ValueError(f"Il waypoint {index + 1} contiene dati di acquisizione")
            if not planned and item.get("rtk_status") != "FIX":
                raise ValueError(f"Il punto {index + 1} non ha RTK FIX")
            timestamp = item.get("fix_timestamp", item.get("timestamp"))
            if timestamp is not None:
                timestamp = _finite(timestamp, "timestamp")
                if previous_time is not None and timestamp <= previous_time:
                    raise ValueError("Timestamp della traccia non crescenti")
                previous_time = timestamp
            xy = latlon_to_local_xy(lat, lon, self.origin_lat, self.origin_lon)
            output = self._recorded_output(item) if not planned else None
            speed = item.get("speed_kmh")
            rmc_speed = speed / 3.6 if type(speed) in (int, float) and 0 < speed <= 7.2 else None
            recorded = None if planned or item.get("dry_run") else (timestamp, rmc_speed)
            if self.path:
                gap = math.dist(self.path[-1], xy)
                if gap > 5.0:
                    raise ValueError(f"Salto di {gap:.1f} m fra i punti {index} e {index + 1}")
                if gap < 0.01:
                    if index == len(points) - 1 and xy == self.path[0] and len(self.path) >= 3:
                        self.path[-1] = xy
                    if output is not None and self.recorded_outputs[-1] is None:
                        self.recorded_outputs[-1] = output
                    if recorded is not None:
                        recordings[-1] = recorded
                    continue
            self.path.append(xy)
            self.recorded_outputs.append(output)
            recordings.append(recorded)
        if len(self.path) < 2:
            raise ValueError("La traccia non contiene due posizioni distinte")

        self.polygons = [self._local_polygon(geofence)]
        if selected_geofence is not None:
            self.polygons.append(self._local_polygon(selected_geofence))
        self.polygon = self.polygons[0]
        self.margin_m = _finite(margin_m, "margine")
        if self.margin_m <= 0:
            raise ValueError("Margine geofence non valido")
        self.controller = PurePursuitController(_finite(lookahead_m, "lookahead"))
        for start, end in zip(self.path, self.path[1:]):
            count = max(1, math.ceil(math.dist(start, end) / 0.25))
            for i in range(count + 1):
                t = i / count
                sample = (start[0] + t * (end[0] - start[0]), start[1] + t * (end[1] - start[1]))
                if self.boundary_clearance(sample) < self.margin_m:
                    raise ValueError("La traccia esce dal geofence o passa troppo vicina al bordo")
        self.length_m = sum(math.dist(a, b) for a, b in zip(self.path, self.path[1:]))
        self.recorded_speeds = [
            self._segment_speed(start, end, samples, next_samples)
            for start, end, samples, next_samples in zip(self.path, self.path[1:], recordings, recordings[1:])
        ]

    def latlon_at(self, point):
        east, north = point
        lat = self.origin_lat + math.degrees(north / EARTH_RADIUS_M)
        mean = math.radians((lat + self.origin_lat) / 2)
        lon = self.origin_lon + math.degrees(east / (EARTH_RADIUS_M * math.cos(mean)))
        return lat, lon

    @staticmethod
    def _recorded_output(point):
        if point.get("dry_run"):
            return None
        values = tuple(point.get(f"motor_{side}_output_pct") for side in ("left", "right"))
        if all(type(value) in (int, float) and 0 <= value <= 100 for value in values) and any(values):
            return max(values)
        return None

    def recorded_pwm_near(self, ordered):
        # Obtain the first valid forward command at or just beyond the current route position.
        progress = ordered.progress
        for offset in ordered.lap_offsets(progress, progress + 2.2):
            first = bisect_left(ordered.distances, progress - offset)
            last = bisect_right(ordered.distances, progress + 2.2 - offset)
            for output in self.recorded_outputs[first:last]:
                if output is not None:
                    return output
        return None

    @staticmethod
    def _segment_speed(start, end, first, last):
        if first is None or last is None:
            return None
        start_time, rmc_speed = first
        end_time = last[0]
        if start_time is not None and end_time is not None:
            interval = end_time - start_time
            if 0 < interval <= 3.0:
                measured = math.dist(start, end) / interval
                if measured <= 2.0:
                    return measured
        return rmc_speed

    def recorded_speed_near(self, ordered):
        progress = ordered.distance_in_lap(ordered.progress)
        index = min(len(self.recorded_speeds) - 1, bisect_right(ordered.distances, progress) - 1)
        return self.recorded_speeds[index]

    @staticmethod
    def _polygon(value):
        if not isinstance(value, dict):
            raise ValueError("Geofence GeoJSON mancante")
        if value.get("type") == "FeatureCollection":
            features = value.get("features", [])
            if len(features) != 1:
                raise ValueError("Serve un solo poligono geofence")
            value = features[0]
        if value.get("type") == "Feature":
            value = value.get("geometry")
        if not isinstance(value, dict) or value.get("type") != "Polygon":
            raise ValueError("Serve un Polygon GeoJSON")
        rings = value.get("coordinates")
        if not isinstance(rings, list) or len(rings) != 1 or not 4 <= len(rings[0]) <= 1001:
            raise ValueError("Serve un poligono semplice senza fori")
        polygon = []
        for coordinate in rings[0]:
            if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
                raise ValueError("Vertice geofence non valido")
            lon, lat = _finite(coordinate[0], "longitudine geofence"), _finite(coordinate[1], "latitudine geofence")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Vertice geofence fuori intervallo")
            polygon.append((lon, lat))
        if polygon[0] != polygon[-1]:
            polygon.append(polygon[0])
        if len(set(polygon[:-1])) < 3:
            raise ValueError("Geofence degenerato")
        return polygon

    def _local_polygon(self, geofence):
        return [latlon_to_local_xy(lat, lon, self.origin_lat, self.origin_lon)
                for lon, lat in self._polygon(geofence)]

    def boundary_clearance(self, point):
        clearance = math.inf
        for polygon in self.polygons:
            distance = min(_distance_to_segment(point, a, b) for a, b in zip(polygon, polygon[1:]))
            clearance = min(clearance, distance if _inside(point, polygon) else -distance)
        return clearance

    def preview(self, *, obstacle_clear=False, **pose):
        result = self.guidance(**pose)
        result["obstacle_clear"] = bool(obstacle_clear)
        if result["ready"]:
            result["ready"] = bool(obstacle_clear)
            result["reason"] = ("Geometria e sensori validi; attuazione non abilitata"
                                if obstacle_clear else "Monitor ostacoli non disponibile")
        return result

    def guidance(self, *, lat, lon, rtk_status, fix_timestamp, now, imu_yaw_deg=None,
                imu_age_seconds=None, imu_yaw_sign=None, imu_yaw_offset_deg=None,
                rtcm_age_seconds=None, rtcm_connected=False,
                speed_kmh=None, course_over_ground_deg=None, course_age_seconds=None,
                goal_radius_m=0.5, measured_heading_deg=None, require_compass=False, entry_extension_m=0, ordered=None,
                adaptive=False, cross_limit_m=0.8, allow_pivot=False,
                pivot_target=None, pivot_threshold_deg=90, initial_window_m=0,
                fix_max_age_s=MAX_FIX_AGE_S, rtcm_max_age_s=MAX_RTCM_AGE_S):
        """Check pose and geometry before choosing a target. A None limit reports cross-track error only."""
        result = {"ready": False, "reason": "", "target": None, "curvature_1pm": None,
                  "cross_track_error_m": None, "boundary_clearance_m": None,
                  "goal_distance_m": None, "heading_source": None}
        checks = sensor_checks(rtk_status, sample_age(now, fix_timestamp), rtcm_connected,
                               rtcm_age_seconds, imu_age_seconds, fix_max_age_s=fix_max_age_s,
                               rtcm_max_age_s=rtcm_max_age_s)
        result["sensor_checks"] = checks
        for name in ("rtk", "rtcm"):
            if not checks[name]["ok"]:
                result["reason"] = checks[name]["detail"]
                result["confirmation"] = name
                return result
        try:
            x, y = latlon_to_local_xy(_finite(lat, "lat"), _finite(lon, "lon"), self.origin_lat, self.origin_lon)
        except ValueError as exc:
            result["reason"] = str(exc)
            checks["rtk"] = {"ok": False, "detail": str(exc)}
            result["confirmation"] = "rtk"
            return result
        try:
            if require_compass:
                if measured_heading_deg is None or not checks["imu"]["ok"]:
                    result["reason"] = "Bussola WT9011DCL assente, scaduta o da calibrare"
                    checks["imu"] = {"ok": False, "detail": result["reason"]}
                    return result
                yaw = math.radians(90 - measured_heading_deg)
                result["heading_source"] = "Bussola WT9011DCL"
            elif measured_heading_deg is not None:
                yaw = math.radians(90 - _finite(measured_heading_deg, "orientamento GNSS misurato"))
                result["heading_source"] = "Misura GNSS di calibrazione"
            elif (speed_kmh is not None and _finite(speed_kmh, "velocita GNSS") >= 1.8
                    and course_age_seconds is not None
                    and 0 <= _finite(course_age_seconds, "eta course GNSS") <= MAX_FIX_AGE_S):
                yaw = math.radians(90.0 - _finite(course_over_ground_deg, "course GNSS"))
                result["heading_source"] = "GNSS course over ground"
            elif imu_yaw_sign in (-1, 1) and imu_yaw_offset_deg is not None:
                if not checks["imu"]["ok"]:
                    result["reason"] = checks["imu"]["detail"]
                    return result
                result["heading_source"] = "IMU calibrata"
                yaw = math.radians(_finite(imu_yaw_offset_deg, "offset IMU") + imu_yaw_sign * _finite(imu_yaw_deg, "yaw IMU"))
            else:
                result["reason"] = "Orientamento indisponibile: serve movimento GNSS o IMU calibrata"
                return result
        except ValueError as exc:
            result["reason"] = str(exc)
            if result["heading_source"] == "IMU calibrata":
                checks["imu"] = {"ok": False, "detail": str(exc)}
            return result
        pose = (x, y)
        position, target, remaining = self.position_checks(
            pose, ordered=ordered, cross_limit_m=cross_limit_m, entry_extension_m=entry_extension_m,
            initial_window_m=initial_window_m)
        result.update(position)
        if position["failed_checks"]:
            key, failure = next(iter(position["failed_checks"].items()))
            result.update(reason=failure["detail"], confirmation=key)
            return result
        goal = math.dist(pose, self.path[-1])
        result["goal_distance_m"] = round(goal, 3)
        if (ordered is None or not ordered.cyclic) and goal <= goal_radius_m and (
            remaining is None or remaining <= goal_radius_m
        ):
            result["reason"] = "Meta raggiunta"
            return result
        try:
            if ordered is None:
                target = self.controller.target(self.path, x, y)
            error = 0.0
            if pivot_target is not None or (allow_pivot and ordered is None):
                target = pivot_target if pivot_target is not None else target
                direction = math.atan2(target[1] - y, target[0] - x)
                error = (math.degrees(direction - yaw) + 180) % 360 - 180
            elif adaptive and ordered is not None:
                target, distance, error = ordered.adaptive_target(pose, yaw, self.controller.lookahead_m)
                result["lookahead_m"] = round(distance, 3)
            if adaptive or allow_pivot:
                result["target_heading_error_deg"] = round(error, 2)
            if ordered is not None and abs(error) >= 90 and not allow_pivot:
                raise ValueError("Bersaglio dietro al Rover. Rotazione sul posto indisponibile: "
                                 "servono le curve motore misurate in retromarcia")
            pivot = allow_pivot and (pivot_target is not None or abs(error) >= pivot_threshold_deg)
            curvature = None if pivot else self.controller.curvature(x, y, yaw, target)
            if pivot:
                result["pivot_required"] = True
        except ValueError as exc:
            result["reason"] = str(exc)
            return result
        result["target"] = {"x_east_m": round(target[0], 3), "y_north_m": round(target[1], 3)}
        result["curvature_1pm"] = None if curvature is None else round(curvature, 5)
        result["ready"] = True
        result["reason"] = "Geometria e sensori validi"
        return result

    def position_checks(self, pose, *, ordered, cross_limit_m, entry_extension_m, initial_window_m):
        clearance = self.boundary_clearance(pose)
        failures = {}
        result = {"boundary_clearance_m": round(clearance, 3), "failed_checks": failures}
        if clearance < self.margin_m:
            failures["fence"] = {"ok": False, "detail": "Rover fuori geofence o troppo vicino al bordo",
                                 "actual": clearance, "min": self.margin_m, "unit": "m"}
        target = None
        if ordered is None:
            cross = min(_distance_to_segment(pose, a, b) for a, b in zip(self.path, self.path[1:]))
            remaining = None
        else:
            target, cross, remaining = ordered.target(
                pose, self.controller.lookahead_m, initial_window_m=initial_window_m,
            )
            result["remaining_route_m"] = round(remaining, 3)
            if ordered.cyclic:
                result["repeat_loop"] = True
        start = self.path[0]
        if (entry_extension_m > 0 and math.dist(pose, start) <= entry_extension_m
                and (ordered is None or ordered.progress == 0)):
            ahead = next((point for point in self.path[1:] if math.dist(start, point) >= 0.5), None)
            if ahead is not None:
                length = math.dist(start, ahead)
                behind = tuple(a - (b - a) * entry_extension_m / length for a, b in zip(start, ahead))
                cross = min(cross, _distance_to_segment(pose, behind, start))
        result["cross_track_error_m"] = round(cross, 3)
        if cross_limit_m is not None and cross > cross_limit_m:
            limit = f"{cross_limit_m:g}".replace(".", ",")
            failures["cross_track"] = {"ok": False, "detail": f"Errore laterale oltre {limit} m",
                                       "actual": cross, "max": cross_limit_m, "unit": "m"}
        return result, target, remaining


def load_mission(missions_dir, filename):
    """Read only a JSON file directly inside missions_dir."""
    if not isinstance(filename, str) or not filename.endswith(".json") or Path(filename).name != filename:
        raise ValueError("Nome file missione non valido")
    path = Path(missions_dir) / filename
    if path.resolve().parent != Path(missions_dir).resolve():
        raise ValueError("Missione fuori dalla cartella missions")
    if not path.is_file() or path.stat().st_size > 5_000_000:
        raise ValueError("Missione assente o troppo grande")
    with path.open(encoding="utf-8-sig") as stream:
        mission = json.load(stream)
    if not isinstance(mission, dict):
        raise ValueError("JSON missione non valido")
    return mission


def list_mission_history(missions_dir, limit=200):
    """List recent mission summaries without changing any recording."""
    files = []
    for path in Path(missions_dir).glob("*.json"):
        try:
            if path.is_file():
                files.append((path.stat().st_mtime, path.name))
        except OSError:
            continue
    history = []
    for modified_at, filename in sorted(files, reverse=True)[:limit]:
        try:
            mission = load_mission(missions_dir, filename)
            points = mission.get("points", [])
            if not isinstance(points, list):
                raise ValueError("Campo points non valido")
            history.append({
                "filename": filename,
                "mission": str(mission.get("mission") or filename),
                "timestamp": mission.get("timestamp") or modified_at,
                "points_count": len(points),
                "fix_count": sum(isinstance(point, dict) and point.get("rtk_status") == "FIX" for point in points),
                "motor_samples": sum(isinstance(point, dict) and "motor_left_pct" in point for point in points),
            })
        except (ValueError, OSError, json.JSONDecodeError, TypeError):
            history.append({"filename": filename, "error": "JSON non leggibile"})
    return history


class MotorCalibration:
    """Convert requested differential wheel speeds to measured PWM percentages.

    The curves must come from physical trials. This class does not send commands.
    """

    def __init__(self, *, track_width_m, left_curve, right_curve,
                 max_pct=40, min_pct=0, ramp_pct_per_s=20, left_reverse_curve=None, right_reverse_curve=None,
                 target_min_pct=None, accel_pct_per_s=None):
        self.track_width_m = _finite(track_width_m, "carreggiata")
        self.max_pct = _finite(max_pct, "limite motori")
        self.start_pct = _finite(min_pct, "soglia di avvio calibrata")
        self.min_pct = self.start_pct if target_min_pct is None else _finite(target_min_pct, "soglia di trazione")
        self.ramp_pct_per_s = _finite(ramp_pct_per_s, "rampa")
        self.accel_pct_per_s = (self.ramp_pct_per_s if accel_pct_per_s is None
                                else _finite(accel_pct_per_s, "rampa di accelerazione"))
        if not (0.1 <= self.track_width_m <= 3.0 and 0 < self.max_pct <= 100
                and self.start_pct.is_integer() and self.min_pct.is_integer()
                and 0 <= self.start_pct <= self.min_pct <= self.max_pct
                and 0 < self.accel_pct_per_s <= self.ramp_pct_per_s <= 100):
            raise ValueError("Parametri motore fuori intervallo")
        self.left_curve = self._curve(left_curve)
        self.right_curve = self._curve(right_curve)
        if (left_reverse_curve is None) != (right_reverse_curve is None):
            raise ValueError("Servono entrambe le curve di retromarcia")
        self.reverse_curves = None if left_reverse_curve is None else (
            self._curve(left_reverse_curve), self._curve(right_reverse_curve),
        )
        curves = (self.left_curve, self.right_curve, *(self.reverse_curves or ()))
        if any(curve[-1][1] < self.min_pct for curve in curves):
            raise ValueError("Soglia di trazione oltre la curva misurata")

    @staticmethod
    def _curve(rows):
        if not isinstance(rows, list) or len(rows) < 2:
            raise ValueError("Servono almeno due misure velocita/comando")
        curve = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2:
                raise ValueError("Misura motore non valida")
            speed, pct = _finite(row[0], "velocita"), _finite(row[1], "percentuale")
            if not (0 <= pct <= 100 and speed >= 0):
                raise ValueError("Misura motore fuori intervallo")
            if curve and (speed <= curve[-1][0] or pct <= curve[-1][1]):
                raise ValueError("La curva motore deve crescere strettamente")
            curve.append((speed, pct))
        if curve[0] != (0.0, 0.0):
            raise ValueError("La curva motore deve iniziare da [0, 0]")
        return curve

    @staticmethod
    def _interpolate(curve, speed):
        if speed > curve[-1][0]:
            raise ValueError("Velocita richiesta oltre la curva misurata")
        for (v0, p0), (v1, p1) in zip(curve, curve[1:]):
            if speed <= v1:
                return p0 + (speed - v0) * (p1 - p0) / (v1 - v0)
        return curve[-1][1]

    def commands(self, *, speed_mps, curvature_1pm, elapsed_s,
                 previous_left_pct=0, previous_right_pct=0, fit_curve=False,
                 traction_pct=0, max_center_mps=None, max_wheel_pct=None, straight_target=None):
        speed = _finite(speed_mps, "velocita richiesta")
        curvature = _finite(curvature_1pm, "curvatura")
        elapsed = _finite(elapsed_s, "intervallo controllo")
        if speed < 0 or not (0 < elapsed <= 1.0):
            raise ValueError("Velocita o intervallo controllo non validi")
        half_turn = curvature * self.track_width_m / 2.0
        if self.min_pct and math.isclose(abs(half_turn), 1.0, rel_tol=0, abs_tol=1e-12):
            half_turn = math.copysign(1.0, half_turn)
        if abs(half_turn) > 1.0:
            raise ValueError("Curvatura incompatibile con marcia avanti")
        left_ratio, right_ratio = 1.0 - half_turn, 1.0 + half_turn
        if straight_target is not None:
            # Intersect wheel bands in centre-speed space to preserve steering.
            low = max(self.min_pct, straight_target - 10)
            high = min(self.max_pct, straight_target + 10)
            wheels = [(self.left_curve, left_ratio), (self.right_curve, right_ratio)]
            upper = min(self._speed_at_pwm(c, high)/r for c, r in wheels if r > 0)
            target = min(self._speed_at_pwm(c, straight_target)/r for c, r in wheels if r > 0)
            lower = max(self._speed_at_pwm(c, low)/r for c, r in wheels if r > 0)
            speed = min(upper, max(target, lower))
            traction_pct = 0
        if traction_pct > 0:
            # Convert the PWM floor to a centre speed without changing the speed ratio.
            minimum = min(self._speed_at_pwm(curve, traction_pct) / ratio
                          for curve, ratio in ((self.left_curve, left_ratio), (self.right_curve, right_ratio))
                          if ratio > 0)
            speed = max(speed, minimum)
        if max_center_mps is not None:
            speed = min(speed, max_center_mps)
        if self.min_pct and speed <= 0:
            return (0, 0)
        left_speed = speed * left_ratio
        right_speed = speed * right_ratio
        if fit_curve:
            left_limit = self._speed_limit(self.left_curve)
            right_limit = self._speed_limit(self.right_curve)
            scale = max(1.0, left_speed / left_limit, right_speed / right_limit)
            # Scale both wheels together to preserve the requested turning radius.
            left_speed = min(left_limit, left_speed / scale)
            right_speed = min(right_limit, right_speed / scale)
        left = min(self.max_pct, self._interpolate(self.left_curve, left_speed))
        right = min(self.max_pct, self._interpolate(self.right_curve, right_speed))
        curves = self.left_curve, self.right_curve
        if self.min_pct and 0 < min(left, right) < self.min_pct:
            # Keep the PWM difference where there is room above the traction threshold.
            boost = self.min_pct - min(left, right)
            raised = tuple(min(pct + boost, self.max_pct, curve[-1][1])
                           for pct, curve in zip((left, right), curves))
            if self._within_center_limit(raised, curves, max_center_mps):
                left, right = raised
        if self.min_pct and max_center_mps is not None:
            left, right = (max(self.min_pct, math.floor(pct)) if pct else 0 for pct in (left, right))
        if max_wheel_pct is not None:
            left, right = min(left, max_wheel_pct), min(right, max_wheel_pct)
        if straight_target is not None:
            left, right = min(left, high), min(right, high)
        command = self._ramp(left, right, elapsed, previous_left_pct, previous_right_pct)
        return command if self._within_center_limit(command, curves, max_center_mps) else (0, 0)

    def pivot(self, left_turn, elapsed, previous, max_center_mps=None, traction_pct=0):
        left_reverse, right_reverse = self.reverse_curves
        curves = (left_reverse, self.right_curve) if left_turn else (self.left_curve, right_reverse)
        speed = min(0.10, *(self._speed_limit(curve) for curve in curves))
        left, right = (self._interpolate(curve, speed) for curve in curves)
        if traction_pct:
            left, right = (min(self.max_pct, curve[-1][1], max(pct, traction_pct))
                           for pct, curve in zip((left, right), curves))
        command = self._ramp(-left if left_turn else left, right if left_turn else -right, elapsed, *previous)
        return command if self._within_center_limit(command, curves, max_center_mps) else (0, 0)

    def _within_center_limit(self, command, curves, ceiling):
        if not self.min_pct or ceiling is None:
            return True
        if not any(command):
            return True
        speed = sum(math.copysign(self._speed_at_pwm(curve, abs(pct)), pct)
                    for pct, curve in zip(command, curves)) / 2
        return ceiling > 0 and abs(speed) <= ceiling + 1e-9

    def recovery_curvature(self, curvature, inner_pct, max_center_mps):
        """Widen a stalled turn enough to drive both wheels within the profile."""
        inner, outer = ((self.left_curve, self.right_curve) if curvature > 0
                        else (self.right_curve, self.left_curve))
        minimum = self._speed_at_pwm(inner, inner_pct)
        outside = self._speed_limit(outer)
        if not 0 < minimum < min(max_center_mps, outside):
            return curvature
        ratio = min((outside - minimum) / (outside + minimum), 1 - minimum / max_center_mps)
        return math.copysign(min(abs(curvature), 2 * ratio / self.track_width_m), curvature)

    def _ramp(self, left, right, elapsed, previous_left_pct, previous_right_pct):
        return (
            self._ramp_wheel(left, _finite(previous_left_pct, "comando precedente SX"), elapsed),
            self._ramp_wheel(right, _finite(previous_right_pct, "comando precedente DX"), elapsed),
        )

    def _ramp_wheel(self, target, previous, elapsed):
        if self.min_pct and target:
            if target * previous < 0:
                target = 0
            elif previous == 0 and self.start_pct:
                return int(math.copysign(self.start_pct, target))
            else:
                target = math.copysign(max(abs(target), self.min_pct), target)
        accelerating = abs(target) > abs(previous) and target * previous >= 0
        max_step = (self.accel_pct_per_s if accelerating else self.ramp_pct_per_s) * elapsed
        output = round(max(previous - max_step, min(previous + max_step, target)))
        return output if abs(output) >= self.start_pct else 0

    def _speed_at_pwm(self, curve, pwm):
        limit = min(pwm, self.max_pct, curve[-1][1])
        return self._interpolate([(pct, speed) for speed, pct in curve], limit)

    def _speed_limit(self, curve):
        return self._speed_at_pwm(curve, self.max_pct)
