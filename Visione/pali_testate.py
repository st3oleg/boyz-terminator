"""7.3.16.6.2 · Ipotesi di pali osservati dalle inversioni, alla quota LiDAR."""
import csv
from datetime import datetime
import json

import numpy as np


def turns(path, epoch):
    """Intervalli lunghi di svolta nel CSV, escludendo gli avvisi brevi."""
    start = None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            memory = json.loads(row["memoria_json"] or "{}")
            t = datetime.fromisoformat(row["campione_utc"]).timestamp()-epoch
            if memory.get("turning"):
                if start is None:
                    start = t
                end = t
            elif start is not None:
                if end-start >= 5:
                    yield start, end
                start = None
    if start is not None and end-start >= 5:
        yield start, end


def objects(points, starts, times):
    """Densità lungo il filare e ripetibilità da direzioni distinte."""
    if len(points) < 40:
        return []
    y = points[:,1]
    edges = np.arange(y.min()-.4, y.max()+.45, .05)
    counts = np.histogram(y,edges)[0]
    density = np.convolve(counts,[1,2,3,4,3,2,1],"same")
    found = []
    for j in np.argsort(-density):
        if density[j] < 80:
            break
        if density[j] < density[max(0,j-5):j+6].max():
            continue
        band = abs(y-edges[j]-.025) <= .24
        center = np.median(points[band],axis=0)
        distances = np.linalg.norm(points-center,axis=1)
        core = distances <= .16
        if core.sum() < 40 or core.sum() < .5*band.sum():
            continue
        windows = np.floor(times[core]*2).astype(int)
        unique = np.unique(windows)
        if len(unique) < 12:
            continue
        # Un voto per mezzo secondo, indipendente dal numero di raggi.
        medians = np.array([np.median(points[core][windows==w],axis=0) for w in unique])
        center = np.median(medians,axis=0)
        delta = starts[core]-center
        bearings = np.unwrap(np.arctan2(delta[:,0],delta[:,1]))
        votes = [np.median(bearings[windows==w]) for w in unique]
        spread = float(np.degrees(np.ptp(np.percentile(votes,[5,95]))))
        if spread < 15:
            continue
        radius = float(np.percentile(np.linalg.norm(medians-center,axis=1),90))
        if radius > .14:
            continue
        score = len(unique)*min(spread,45)/(1+radius/.1)
        found.append((score,center,dict(ritorni=int(core.sum()), finestre_500ms=len(unique),
                                       arco_gradi=round(spread,1), dispersione_cm=round(radius*100,1))))
    return sorted(found,key=lambda item:-item[0])


def detect(view, layers, hits, times, starts, intervals):
    basis = np.array(view["basis"])
    tips = [(row,np.array(line[0])@basis) for k,row,line in layers if k=="testate"]
    for number,(begin,end) in enumerate(intervals,1):
        mask = (times>=begin) & (times<=end)
        if not mask.any():
            continue
        pts, obs, t = hits[mask]@basis, starts[mask]@basis, times[mask]
        for row,tip in tips:
            if abs(np.median(obs[:,1])-tip[1]) > 15:
                continue
            other = [p for i,p in tips if i==row and p[1]!=tip[1]]
            if len(other)!=1:
                continue
            inward = (pts[:,1]-tip[1])*np.sign(other[0][1]-tip[1])
            region = (abs(pts[:,0]-tip[0])<=.45) & (inward>=-1.5) & (inward<7)
            choices = objects(pts[region],obs[region],t[region])
            if not choices:
                continue
            kept = []
            for score,point,details in choices:
                terminal = abs(point[1]-tip[1]) <= 1.5
                if any(np.linalg.norm(p-point)<.75 or (terminal and term) for p,term in kept):
                    continue
                if not terminal and score < .55*choices[0][0]:
                    continue
                kept.append((point,terminal))
                yield row, (point@basis.T).tolist(), dict(inversione=number, terminale=bool(terminal),
                    distanza_estremo_m=round(float(np.linalg.norm(point-tip)),2), **details)
