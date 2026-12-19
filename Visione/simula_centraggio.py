"""Fasi 7.4.1 e 7.4.2. Modelli laterali relativi, solo su export offline."""
import csv
import json
from collections import deque
from itertools import product
from datetime import datetime
from math import degrees, exp, isfinite, radians, sin
from statistics import median

import numpy as np

from prepara_guida import SRC, OUT

ARM = .43
LIMIT = .25


def timestamp(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def number(row, field):
    try:
        value = float(row[field])
        return value if isfinite(value) else None
    except (ValueError, TypeError, KeyError):
        return None


def clip(value, limit):
    return max(-limit, min(limit, value))


def measurement(row, now):
    if row["stato"] != "rettilineo" or row["pre_curva_o_fine"] != "false" or row["rallentamento"] != "false":
        return None, "fuori rettilineo"
    if row["avviso"] or row["rtk"] != "FIX" or row["fix_valido"] != "true" or number(row,"prua_gradi") is None:
        return None, "posa o avviso"
    if row["supporto"] != "buono" or not row["campione_utc"]:
        return None, "corsia incerta"
    age = number(row,"eta_lidar_ms")
    lag = now-timestamp(row["campione_utc"])
    if age is None or not 0 <= age <= 150 or lag < 0 or lag+age/1000 > .35:
        return None, "tempo non valido"
    width = number(row,"larghezza_m")
    angle = number(row,"prua_dx_gradi")
    offset = number(row,"scarto_dx_m")
    if (width is None or not 2.2 <= width <= 3.8 or angle is None or abs(angle)>10
            or offset is None or abs(offset)>.50):
        return None, "geometria incerta"
    return offset, "conferma"


class Simulation:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = self.yaw = self.speed = self.goal = 0.
        self.last = self.scan = None
        self.history = deque(maxlen=6)
        self.samples = deque(maxlen=3)

    def correction(self, error, row, dt):
        return clip(self.x-error, LIMIT), "centraggio"

    def update(self, row):
        now = timestamp(row["utc"])
        dt = 0 if self.last is None else now-self.last
        if dt < 0:
            raise ValueError("Tempi guida fuori ordine")
        if dt > .5:
            self.reset()
            dt = 0
        # Integratore causale. Il comando calcolato ora agisce dal prossimo passo.
        ds = self.speed*dt
        desired = clip((self.goal-self.x)/1.2, radians(8))
        previous = self.yaw
        if ds > 0:
            self.yaw += clip(desired-self.yaw, radians(8)*dt)
        self.x += ds*sin((previous+self.yaw)/2)
        self.last = now
        self.history.append((now, self.x+ARM*sin(self.yaw)))
        v = number(row,"velocita_gps_m_s")
        self.speed = v if v is not None and 0 <= v <= 1.5 else 0
        offset, state = measurement(row, now)
        if self.speed < .05:
            offset, state = None, "fermo o velocità assente"
        simulated = None
        if offset is not None:
            stamp = timestamp(row["campione_utc"])
            # Riporta lo spostamento del LiDAR all'istante della scansione.
            shift = float(np.interp(stamp,*zip(*self.history)))
            simulated = offset+shift
            if self.scan is not None and stamp <= self.scan:
                offset, simulated, state = None, None, "campione ripetuto"
            else:
                self.scan = stamp
                if self.samples and abs(simulated-self.samples[-1])>.15:
                    self.samples.clear()
                self.samples.append(simulated)
        if offset is None:
            self.samples.clear()
        if len(self.samples)==3:
            error = median(self.samples)
            self.goal, state = self.correction(error, row, dt)
        else:
            self.goal = 0.
        return dict(t=now, scan=self.scan if offset is not None else None,
                    state=state, recorded=offset, simulated=simulated,
                    shift=self.x, yaw=degrees(self.yaw), target=self.goal)


def headland_weight(progress, distance_m=7):
    # Solo AnelloFilari1. Progressive dei raccordi inclusi i margini di 7.3.16.4.
    if progress is None or progress < 0:
        return 0.
    s = progress % 216.63
    distance = min(max(5.41-s, s-22.50, 0), max(112.93-s, s-131.80, 0), 216.63-s+5.41)
    f = min(distance/distance_m, 1.)
    return f*f*(3-2*f)


class Adaptive(Simulation):
    def __init__(self, dead_cm=3, damping_s=.35, transition_m=7):
        super().__init__()
        self.dead = dead_cm/100
        self.damping = damping_s
        self.transition = transition_m

    def correction(self, error, row, dt):
        weight = headland_weight(number(row,"progressiva_m"), self.transition)
        if not weight:
            return 0., "testata o progressiva assente"
        # Rilascia l'offset se anche la traiettoria di riferimento è già centrata.
        if abs(error-self.x) <= self.dead:
            return 0., "rilascio"
        if abs(error) <= self.dead:
            return self.x*weight, "zona morta"
        # Meno autorità a velocità maggiore. Attenua le variazioni di obiettivo.
        gain = 1.2/(1+self.speed)
        target = clip(self.x-gain*error, LIMIT)
        alpha = 1-exp(-dt/self.damping)
        return self.goal+alpha*(weight*target-self.goal), "centraggio"


def summarize(rows):
    pairs = [(r["recorded"],r["simulated"]) for r in rows if r["simulated"] is not None]
    if not pairs:
        return dict(samples=0)
    a,b = np.abs(np.array(pairs).T)*100
    yaw = np.array([r["yaw"] for r in rows])
    return dict(samples=len(a), active=sum(r["state"]=="centraggio" for r in rows),
                yaw_step_rms_deg=float(np.sqrt(np.mean(np.diff(yaw)**2))) if len(yaw)>1 else None,
                recorded_cm=np.percentile(a,[50,95]).tolist(), simulated_cm=np.percentile(b,[50,95]).tolist(),
                worse_cm1=int(np.sum(b-a>1)), better_cm1=int(np.sum(a-b>1)),
                max_shift_cm=max(abs(r["shift"]) for r in rows)*100)


def evaluate(rows, reference, config):
    model = Adaptive(*config)
    alternative = [model.update(r) for r in rows]
    if len(reference)!=len(alternative) or any(
            (a["recorded"],a["t"]) != (b["recorded"],b["t"]) for a,b in zip(reference,alternative)):
        raise ValueError("Campioni non confrontabili")
    return alternative


def optimize(training):
    # Uguale peso per segmento e per mediana e P95, normalizzati rispetto a 7.4.2.
    ranking = []
    for config in product((1,2,3),(.20,.35,.50),(3,5,7)):
        metrics = {}
        ratios = []
        extra = 0
        stable = True
        for label,(rows,reference,report) in training.items():
            trial = summarize(evaluate(rows,reference,config))
            metrics[label] = trial
            old = report["adaptive"]
            ratios.extend(np.array(trial["simulated_cm"])/old["simulated_cm"])
            extra += trial["worse_cm1"]-old["worse_cm1"]
            stable &= trial["yaw_step_rms_deg"] <= report["base"]["yaw_step_rms_deg"]
        ranking.append(dict(config=config, score=float(np.mean(ratios)), eligible=stable and extra<=0,
                            extra=extra, metrics=metrics))
    eligible = [r for r in ranking if r["eligible"]]
    if not eligible:
        raise ValueError("Nessuna configurazione soddisfa i limiti")
    return min(eligible,key=lambda r:r["score"])["config"],ranking


def main():
    mission, = SRC.glob("*.json")
    origin = json.loads(mission.read_bytes())["capture"]["video"]["time_origin"]
    reports = {}
    segments_data = {}
    for prefix,segments in [("B_Guida",("1","2")), ("Guida_",("1","2","3","4"))]:
        path, = SRC.parent.rglob(prefix+"*PWMvariabile.csv")
        with path.open(encoding="utf-8-sig") as file:
            data = list(csv.DictReader(file))
        for seg in segments:
            rows = [r for r in data if r["segmento"]==seg]
            if not rows or any(int(r["campioni_mancanti_segmento"]) for r in rows):
                raise ValueError("Guida incompleta")
            model = Simulation()
            results = [model.update(r) for r in rows]
            alternative = evaluate(rows,results,(3,.35,7))
            label = rows[0]["utc"]+" PWM "+rows[0]["pwm_slider_pct"]
            reports[label] = dict(base=summarize(results), adaptive=summarize(alternative))
            segments_data[label] = rows,results,reports[label]
            if prefix=="Guida_" and seg=="3":
                holdout = label
                replay, adaptive_replay = results, alternative
    training = {k:v for k,v in segments_data.items() if k!=holdout and v[2]["base"]["samples"]>=100}
    config,ranking = optimize(training)
    print("Configurazione scelta",config)
    for label,(rows,reference,report) in segments_data.items():
        optimized = evaluate(rows,reference,config)
        report["optimized"] = summarize(optimized)
        print(label,report["optimized"])
        if label==holdout:
            optimized_replay = optimized
    for r in replay+adaptive_replay+optimized_replay:
        r["t"] = round((r["t"]-origin)*1000)
        if r["scan"] is not None:
            r["scan"] = round((r["scan"]-origin)*1000)
    if not replay or abs(replay[0]["t"])>1000:
        raise ValueError("Registro non allineato al video")
    payload = dict(origin=origin, rows=replay, summary=summarize(replay),
                   adaptive=dict(rows=adaptive_replay,summary=summarize(adaptive_replay)),
                   optimized=dict(rows=optimized_replay,summary=summarize(optimized_replay)),config=config)
    comparison = dict(selected=config,holdout=holdout,ranking=ranking)
    (OUT/"ottimizzazione.json").write_text(json.dumps(comparison,indent=2,allow_nan=False),encoding="ascii")
    (OUT/"centraggio.js").write_text("window.centraggioOffline="+json.dumps(payload,allow_nan=False),encoding="ascii")
    (OUT/"centraggio.json").write_text(json.dumps(reports,indent=2,allow_nan=False),encoding="ascii")


if __name__=="__main__":
    main()
