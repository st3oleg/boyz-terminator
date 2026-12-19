"""7.3.16.6 · Candidati pali e testate, solo per la mappa offline."""
import json
import numpy as np
from griglia_pali import grid
from pali_testate import detect, turns
from mappa_filari import SRC, OUT, project, sensors, wgs84


def clusters(x, y, times):
    """Picchi longitudinali osservati in più finestre temporali."""
    if len(y) < 30:
        return []
    order = np.argsort(y)
    x, y, times = x[order], y[order], times[order]
    edges = np.arange(y.min()-.5, y.max()+.55, .05)
    counts = np.histogram(y, edges)[0]
    density = np.convolve(counts, [1,2,3,4,3,2,1], "same")
    peaks = []
    for j in np.argsort(-density):
        if density[j] < 60:
            break
        if density[j] < density[max(0,j-5):j+6].max():
            continue
        s = edges[j]+.025
        if any(abs(s-p["y"]) < .55 for p in peaks):
            continue
        a,b = np.searchsorted(y, [s-.20, s+.20])
        if b-a < 30:
            continue
        windows = np.unique(np.floor(times[a:b]*2))
        if len(windows) < 6 or windows[-1]-windows[0] < 8:
            continue
        xx, yy = float(np.median(x[a:b])), float(np.median(y[a:b]))
        tight = np.hypot(x[a:b]-xx, y[a:b]-yy) < .12
        if tight.mean() < .4:
            continue
        score = len(windows)*float(tight.mean())
        peaks.append(dict(x=xx, y=yy, ritorni=int(b-a), finestre=len(windows), score=score))
    return sorted(peaks, key=lambda p:p["y"])


def candidates(peaks):
    # La fase della sequenza va stimata, non coincide necessariamente con la testata.
    if len(peaks) < 3:
        return []
    y = np.array([p["y"] for p in peaks])
    weights = np.array([p["score"] for p in peaks])
    best, picks = 0, []
    for step in np.arange(4.6, 5.01, .02):
        delta = y[:,None]-y
        err = abs(delta-step*np.rint(delta/step))
        scores = np.maximum(0, 1-(err/.38)**2) @ weights
        if scores.max() > best:
            best = scores.max()
            i = scores.argmax()
            slots = {}
            for j in np.where(err[i] < .38)[0]:
                slot = round((y[j]-y[i])/step)
                rank = weights[j]*(1-(err[i,j]/.38)**2)
                if slot not in slots or rank > slots[slot][0]:
                    slots[slot] = rank, j
            picks = sorted(j for _,j in slots.values())
    picks = [j for j in picks if weights[j] >= np.median(weights)*.65]
    result = []
    for j in picks:
        gaps = abs(y[picks]-y[j])
        if not np.any((gaps >= 4.25) & (gaps <= 5.35)):
            continue
        result.append(peaks[j])
    if len(result) < 3:
        return []
    # Una fila di sole viti equidistanti può imitare un palo ogni quattro piante.
    others = [p["score"] for p in peaks if p not in result]
    if others and np.mean([p["score"] for p in result]) < 1.15*np.mean(others):
        return []
    return result


def endpoint(x, y, times, side):
    # Una testata può essere larga. Cerca l'ultimo tratto persistente
    # anche quando la densità non ha un picco stretto da palo.
    if not len(y):
        return None
    sign = 1 if side else -1
    s = y*sign
    for edge in np.arange(s.max(), s.min(), -.1):
        mask = (s <= edge) & (s > edge-.4)
        windows = len(np.unique(np.floor(times[mask]*2)))
        if windows < 30 or mask.sum() < 100:
            continue
        inside = s[(s < edge-.5) & (s >= edge-4)]
        if np.sum(np.histogram(inside, bins=7, range=(edge-4,edge-.5))[0] >= 30) >= 3:
            return dict(x=float(np.median(x[mask])), y=float(np.median(y[mask])),
                        ritorni=int(mask.sum()), finestre=windows)


def analyze(view, hits, times):
    basis = np.array(view["basis"])
    x,y = (hits @ basis).T
    features, layers = [], []

    def save(kind, row, peak, **extra):
        pos = np.array([peak["x"],peak["y"]]) @ basis.T
        layers.append([kind,row,[pos.tolist()]])
        props = dict(tipo=kind, filare=row, ritorni=peak["ritorni"], finestre_500ms=peak["finestre"],
                     stato="ipotesi LiDAR", **extra)
        features.append(dict(type="Feature", properties=props,
                             geometry=dict(type="Point", coordinates=wgs84(pos, view["origin"]))))

    groups = [[], []]
    for row in range(1,5):
        path = np.vstack([line for k,i,line in view["layers"] if k=="filari" and i==row]) @ basis
        u,v = path[path[:,1].argsort()].T
        mask = (y >= v[0]-1) & (y <= v[-1]+1) & (abs(x-np.interp(y,v,u)) <= .32)
        peaks = clusters(x[mask],y[mask],times[mask])
        poles = candidates(peaks[1:-1])
        print(row, len(peaks), "gruppi,", len(poles), "candidati", [round(p["y"],1) for p in poles])
        for p in poles:
            save("pali",row,p)
        for side in range(2):
            p = endpoint(x[mask],y[mask],times[mask],side)
            if p is not None:
                groups[side].append((row,p))
    for side,group in enumerate(groups,1):
        if len(group) < 3:
            continue
        mid = np.median([p["y"] for _,p in group])
        support = [(i,p) for i,p in group if abs(p["y"]-mid) <= 2.5]
        if len(support) < 3:
            continue
        for row,p in support:
            save("testate",row,p, testata=side)
            print("testata",side,row,round(p["x"],2),round(p["y"],2))
    return layers, features


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    view = json.loads((OUT/"filari.js").read_bytes().split(b"=",1)[1])
    full = meta["full_recording"]
    epoch = meta["capture"]["video"]["time_origin"]
    origin, _, _, hits, times, stats, starts = project(*sensors(full,epoch), with_starts=True)
    if list(origin) != view["origin"] or stats != view["stats"]:
        raise ValueError("Rigenerare la mappa dalla stessa prova")
    layers, features = analyze(view,hits,times)
    step, points = grid(view,layers)
    intervals = list(turns(SRC/full["offsets"],epoch))
    for row,pos,details in detect(view,layers,hits,times,starts,intervals):
        layers.append(["irregolari",row,[pos],details])
        props = dict(tipo="irregolari",filare=row,stato="candidato da inversione",**details)
        features.append(dict(type="Feature",properties=props,
                             geometry=dict(type="Point",coordinates=wgs84(pos,origin))))
        print("Inversione",details["inversione"],row,details["terminale"],details["distanza_estremo_m"],details["arco_gradi"])
    for row,col,pos,error in points:
        kind = "previsti" if error is None else "confermati"
        layers.append([kind,row,[pos]])
        props = dict(tipo=kind, filare=row, colonna=col, scarto_m=error, passo_m=step,
                     stato="stima geometrica" if error is None else "riscontro LiDAR sulla stessa prova")
        features.append(dict(type="Feature", properties=props,
                             geometry=dict(type="Point", coordinates=wgs84(pos,origin))))
    print("Passo",step,"posizioni",len(points),"con riscontro",sum(p[-1] is not None for p in points))
    for name,obj,prefix in [("pali.geojson",dict(type="FeatureCollection",features=features),""),
                            ("pali.js",dict(origin=origin,layers=layers,step=step),"window.paliOffline=")]:
        path = OUT/name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(prefix+json.dumps(obj,allow_nan=False),encoding="ascii")
        tmp.replace(path)


if __name__ == "__main__":
    main()
