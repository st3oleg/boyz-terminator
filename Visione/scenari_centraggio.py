"""7.4.4 · Prove di sensibilità offline. Nessuna interfaccia verso il Rover."""
import csv
import json
from datetime import datetime, timedelta
from math import sin, cos, radians
import sys

import numpy as np

from simula_centraggio import Adaptive, OUT, SRC, measurement, timestamp
from prepara_guida import BASE
sys.path.insert(0,str(BASE.parent))
from modules.lidar_lane import estimate_lane

CONFIG = (3,.35,3)
EVENT = 12.
DURATION = 3.
CASES = ("controllo","lidar","fix","solo_sx","solo_dx","attraversamento","falsa_testata")


def source():
    path, = SRC.parent.rglob("Guida_*PWMvariabile.csv")
    with path.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["segmento"]=="3" and 136<=float(r["progressiva_m"])<210]
    if not rows or any(r["pwm_slider_pct"]!="60" or int(r["campioni_mancanti_segmento"]) for r in rows):
        raise ValueError("Verificare il registro delle 16:45")
    return rows


def synthetic_lane(offset, case, fraction):
    # Due file a 3 m. L'ostacolo circolare intercetta anche i raggi diretti ai filari.
    points = []
    crossing = case=="attraversamento"
    cx,cy,radius = -1.5+3*fraction, 1.5, .25
    for degree in range(360):
        dx,dy = sin(radians(degree)),cos(radians(degree))
        distance = 99.
        if abs(dx)>1e-8 and not (case=="solo_sx" and dx>0 or case=="solo_dx" and dx<0):
            distance = ((1.5 if dx>0 else -1.5)-offset)/dx
        if crossing:
            along = cx*dx+cy*dy
            disc = radius**2-(cx*dy-cy*dx)**2
            if along>0 and disc>=0:
                distance = min(distance,along-disc**.5)
        if distance<=6:
            points.append((degree,distance*1000,100,5))
    return estimate_lane(dict(points=points,age_ms=5,rays=360))


def controlled(row, offset, case, t):
    kind = case if EVENT<=t<EVENT+DURATION else "controllo"
    lane = synthetic_lane(offset,kind,(t-EVENT)/DURATION)
    stamp = datetime.fromisoformat(row["utc"].replace("Z","+00:00"))-timedelta(seconds=.2)
    return dict(row, stato="rettilineo",avviso="",pre_curva_o_fine="true" if kind=="falsa_testata" else "false",
                rallentamento="false", rtk="FLOAT" if kind=="fix" else "FIX",
                fix_valido="false" if kind=="fix" else "true",campione_utc=stamp.isoformat(),
                eta_lidar_ms=5,supporto="" if kind=="lidar" else lane.get("quality",""),
                scarto_dx_m=lane.get("offset"),larghezza_m=lane.get("width"),prua_dx_gradi=lane.get("angle"))


def run(rows, cm, case="controllo", replay=False):
    model = Adaptive(*CONFIG)
    start = timestamp(rows[0]["utc"])
    log = []
    for original in rows:
        t = timestamp(original["utc"])-start
        if not replay and t>=30:
            break
        if replay:
            raw,_ = measurement(original,timestamp(original["utc"]))
            if raw is not None:
                raw += cm/100
                row = dict(original,scarto_dx_m=raw)
            else:
                row = original
        else:
            raw = cm/100
            row = controlled(original,raw,case,t)
        result = model.update(row)
        # Riferimento esterno al filtro: conserva anche gli scarti rifiutati.
        shift = float(np.interp(timestamp(row["campione_utc"]),*zip(*model.history))) if raw is not None else 0
        residual = None if raw is None else 100*(raw+shift)
        log.append(dict(t=round(t,4),state=result["state"],goal_cm=result["target"]*100,
                        measured_cm=None if result["recorded"] is None else 100*result["recorded"],
                        input_cm=None if raw is None else 100*raw, residual_cm=residual,
                        accepted=result["simulated"] is not None))
    return log


def stats(log):
    valid = [r for r in log if r["input_cm"] is not None]
    errors = np.abs([r["residual_cm"] for r in valid])
    return dict(samples=len(valid),accepted=sum(r["accepted"] for r in valid),
                input_cm=float(np.median(np.abs([r["input_cm"] for r in valid]))),
                median_cm=float(np.median(errors)),p95_cm=float(np.percentile(errors,95)),
                last_cm=valid[-1]["residual_cm"],within3=int(sum(errors<=3)),
                rejected50=sum(abs(r["input_cm"])>50 for r in valid))


def main():
    rows = source()
    report = dict(controlled={},replay={},events={})
    logs = {}
    for cm in (-60,-40,-20,0,20,40,60):
        for mode in ("controlled","replay"):
            log = run(rows,cm,replay=mode=="replay")
            report[mode][cm] = stats(log)
            logs[f"{mode}_{cm}"] = log
    for case in CASES:
        log = run(rows,20,case)
        during = [r for r in log if EVENT<=r["t"]<EVENT+DURATION]
        after = [r for r in log if r["t"]>=EVENT+DURATION]
        report["events"][case] = dict(samples=len(during),accepted=sum(r["accepted"] for r in during),
            peak_cm=max(abs(r["residual_cm"]) for r in during),
            resume_s=next((round(r["t"]-EVENT-DURATION,3) for r in after if r["state"]=="centraggio"),None),
            last_cm=log[-1]["residual_cm"])
        logs[case] = log
    (OUT/"scenari.js").write_text("window.scenariOffline="+json.dumps(report,allow_nan=False),encoding="ascii")
    for key,value in report.items():
        print(key)
        for label,metrics in value.items():
            print(label,*(round(x,3) if isinstance(x,float) else x for x in metrics.values()))
    for name,value in [("scenari.json",report),("scenari_campioni.json",logs)]:
        (OUT/name).write_text(json.dumps(value,allow_nan=False,indent=2),encoding="ascii")


if __name__=="__main__":
    main()
