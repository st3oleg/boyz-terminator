"""Stima laterale in metri, positiva verso destra rispetto al centro LiDAR."""
from collections import deque
import json
from math import isfinite
from statistics import median


class Centering:
    def __init__(self):
        self.samples = deque(maxlen=3)

    def suspend(self, reason):
        self.samples.clear()
        return {"state": reason, "right_m": None}

    def evaluate(self, latest, now, straight):
        if not straight:
            return self.suspend("fuori rettilineo")
        if not latest:
            return self.suspend("attesa LiDAR")
        stamp, row = latest
        age = row.get("eta_lidar_ms")
        lag = row.get("ritardo_scansione_ms")
        offset = row.get("scarto_dx_m")
        angle = row.get("prua_dx_gradi")
        width = row.get("larghezza_m")
        if row.get("supporto") != "buono" or not all(
                type(v) in (float, int) and isfinite(v) for v in (age, lag, offset, angle, width, stamp, now)):
            return self.suspend("corsia incerta")
        if not (0 <= age <= 150 and 0 <= lag <= 150 and 0 <= now-stamp <= .35-max(age, lag)/1000):
            return self.suspend("misura scaduta")
        try:
            memory = json.loads(row.get("memoria_json") or "null")
        except (ValueError, TypeError):
            return self.suspend("memoria non valida")
        if (not isinstance(memory, dict) or memory.get("turning") is not False
                or memory.get("approach") is not False or abs(angle) > 10 or not 2.2 <= width <= 3.8):
            return self.suspend("testata o geometria incerta")
        if abs(offset) > .20:
            return self.suspend("oltre 20 cm")
        scan = stamp-lag/1000
        if self.samples:
            dt = scan-self.samples[-1][0]
            if dt < 0 or dt > .5 or abs(offset-self.samples[-1][1]) > .15:
                self.samples.clear()
        if not self.samples or scan > self.samples[-1][0]:
            self.samples.append((scan, offset))
        if len(self.samples) < 3:
            return {"state": "verifica corsia", "right_m": None}
        error = median(value for _, value in self.samples)
        if abs(error) <= .03:
            return {"state": "centrato", "right_m": 0.0}
        return {"state": "correzione", "right_m": -error}
