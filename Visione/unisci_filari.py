"""7.3.16.7 · Fusione offline dei registri sincronizzati del 17 dicembre."""
import gzip
import json
from collections import defaultdict

import numpy as np

from mappa_filari import SRC, OUT, project, sensors, latlon_to_local_xy, runs, wgs84
from pali_guida import clusters, candidates
from pali_testate import detect, turns


def read_js(name):
    return json.loads((OUT/name).read_bytes().split(b"=", 1)[1])


def observations(view, poles, path, start):
    capture = start["capture_id"]
    streams = sensors(dict(sensors=path.resolve(), sensor_id=capture), start["timestamp"])
    origin, track, gt, hits, t, stats, starts = project(*streams, with_starts=True)
    shift = latlon_to_local_xy(*origin, *view["origin"])
    track += shift
    hits += shift
    starts += shift
    basis = np.array(view["basis"])
    xy = track @ basis
    length = float(np.linalg.norm(xy.max(axis=0)-xy.min(axis=0)))
    item = dict(id=capture, file=path.name, begin=start["timestamp"], end=start["timestamp"]+float(gt[-1]),
                span=round(length,2), returns=stats["projected"], sections=[], poles=[], turns=[],
                track=xy.round(2).tolist())
    if length < 3 or not len(t):
        return item
    x,y = (hits @ basis).T
    for row in range(1,5):
        line = np.vstack([pts for k,i,pts in view["layers"] if k=="filari" and i==row]) @ basis
        u,v = line[line[:,1].argsort()].T
        mask = (y >= v[0]-1) & (y <= v[-1]+1) & (abs(x-np.interp(y,v,u)) <= .32)
        a,b,ts = x[mask],y[mask],t[mask]
        peaks = clusters(a,b,ts)
        for p in candidates(peaks[1:-1]):
            item["poles"].append([row,p["x"],p["y"]])
        order = np.argsort(b)
        a,b,ts = a[order],b[order],ts[order]
        for s in range(round(v[0]), round(v[-1])+1):
            lo,hi = np.searchsorted(b,[s-.75,s+.75])
            if hi-lo < 30:
                continue
            med = np.median(a[lo:hi])
            close = abs(a[lo:hi]-med) < .22
            if close.sum() >= 30 and len(np.unique(np.floor(ts[lo:hi][close]*2))) >= 5:
                item["sections"].append([row,s,float(np.median(a[lo:hi][close]))])
    csv_path = path.with_name(path.name.replace(".sensori.jsonl.gz",".csv"))
    with csv_path.open(encoding="utf-8-sig") as f:
        logged = "memoria_json" in f.readline()
    intervals = list(turns(csv_path,start["timestamp"])) if logged else []
    if not logged:
        for sign in (-1,1):
            tips = (np.array([a[2][0] for a in poles])@basis)[:,1]*sign
            at_end = np.where(xy[:,1]*sign >= np.median(tips[tips>0])-1)[0]
            for part in np.split(at_end,np.where(np.diff(at_end)>1)[0]+1):
                if len(part)>=6 and np.ptp(xy[part,0])>3:
                    intervals.append((gt[part[0]],gt[part[-1]]))
    for row,point,details in detect(view, poles, hits, t, starts, intervals):
        item["turns"].append([row,*(np.array(point)@basis).tolist(),details["terminale"]])
    return item


def collect(view, poles):
    seen = set()
    items = []
    for path in sorted(SRC.parent.glob("Anello_2026-12-17_*/*.sensori.jsonl.gz")):
        with gzip.open(path) as f:
            start = json.loads(next(f))
        if start["capture_id"] in seen:
            continue
        seen.add(start["capture_id"])
        item = observations(view,poles,path,start)
        print(path.name[24:32],item["span"],item["track"][0],item["track"][-1],
              len(item["sections"]),len(item["poles"]),len(item["turns"]),flush=True)
        items.append(item)
    return items



def passages(items, point, observations):
    """Una pausa non vale come ritorno sullo stesso punto."""
    groups = []
    previous = None
    tracks = np.vstack([i["track"] for i in items])
    offsets = np.cumsum([0]+[len(i["track"]) for i in items])
    for index, value in observations:
        track = tracks[offsets[index]:offsets[index+1]]
        nearest = offsets[index]+np.linalg.norm(track-point, axis=1).argmin()
        if previous is None or np.linalg.norm(tracks[previous:nearest+1]-point, axis=1).max() >= 20:
            groups.append([])
        groups[-1].append(value)
        previous = nearest
    return np.array([np.median(group, axis=0) for group in groups])


def merge(view, poles, items, ref):
    basis = np.array(view["basis"])
    features, layers = [], []

    def save(kind, row, coords, **props):
        pts = np.array(coords) @ basis.T
        layers.append([kind,row,pts.round(3).tolist(),props])
        path = [wgs84(p, view["origin"]) for p in pts]
        geometry = dict(type="Point",coordinates=path[0]) if len(path)==1 else dict(type="LineString",coordinates=path)
        features.append(dict(type="Feature",geometry=geometry,properties=dict(tipo=kind,filare=row,**props)))

    sections = defaultdict(list)
    for i,item in enumerate(items):
        for row,s,x in item["sections"]:
            sections[row,s].append((i,x))
    rows = {}
    for (row,s),obs in sections.items():
        anchor = np.median([x for _,x in obs])
        xs = passages(items,np.array([anchor,s]),obs)
        xs = xs[abs(xs-np.median(xs)) <= .20]
        if len(xs) >= 2:
            rows[row,s] = float(np.median(xs))
    stations = range(min(s for _,s in sections),max(s for _,s in sections)+1)
    for row in range(1,5):
        for line in runs([(rows[row,s],s) if (row,s) in rows else None for s in stations]):
            save("filari",row,line)
        center = [((rows[row,s]+rows[row+1,s])/2,s) if (row,s) in rows and (row+1,s) in rows
                  and 2.2 <= rows[row+1,s]-rows[row,s] <= 3.8 else None for s in stations]
        for line in runs(center):
            save("centri",row,line)

    # La prova di riferimento ha già prodotto i candidati originali.
    base = next(i for i,item in enumerate(items) if item["id"]==ref)
    for kind,row,pts,*extra in poles:
        if kind not in ("previsti","confermati","irregolari","testate"):
            continue
        point = np.array(pts[0]) @ basis
        grid = kind in ("previsti","confermati")
        terminal = kind=="testate" or (not grid and extra[0]["terminale"])
        if kind=="testate" and any(a[0]=="irregolari" and a[1]==row and a[3]["terminale"]
                                   and np.linalg.norm(np.array(a[2][0])-pts[0])<2 for a in poles):
            continue
        obs = []
        for i,item in enumerate(items):
            if i==base:
                if kind=="irregolari":
                    obs.append((i,point))
                elif kind=="confermati":
                    matches = [np.array(a[2][0])@basis for a in poles if a[0]=="pali" and a[1]==row]
                    obs.append((i,min(matches,key=lambda p:np.linalg.norm(p-point))))
                continue
            candidates_here = [np.array([x,y]) for r,x,y,*flag in item["poles" if grid else "turns"]
                               if r==row and (grid or flag[0]==terminal)]
            if candidates_here:
                nearest = min(candidates_here,key=lambda p:np.linalg.norm(p-point))
                if np.linalg.norm(nearest-point) <= (1.5 if kind=="testate" else .4):
                    obs.append((i,nearest))
        votes = passages(items,point,obs)
        position = np.median(votes,axis=0) if len(votes) else point
        repeated = len(votes)>=2 and np.max(np.linalg.norm(votes-position,axis=1)) <= .4
        props = dict(origine=kind,terminale=terminal,passaggi=len(votes),ripetuto=bool(repeated),
                     registri=[items[i]["id"] for i,_ in obs],riferimento=wgs84(pts[0],view["origin"]))
        save("griglia" if grid else "testata",row,[position],**props)
    return layers, features


def main():
    view = read_js("filari.js")
    poles = read_js("pali.js")["layers"]
    ref = json.loads(next(SRC.glob("*.json")).read_bytes())["full_recording"]["sensor_id"]
    items = collect(view,[a for a in poles if a[0]=="testate"])
    items.sort(key=lambda i:i["begin"])
    if any(a["end"]>b["begin"] for a,b in zip(items,items[1:])):
        raise ValueError("Registri sovrapposti")
    layers, features = merge(view,poles,items,ref)
    for key in ("previsti","confermati","irregolari","testate"):
        group = [a[3] for a in layers if a[3].get("origine")==key]
        print(key,len(group),sum(bool(g["passaggi"]) for g in group),sum(g["ripetuto"] for g in group))
    sources = [{k:item[k] for k in ("id","file","span","returns")} for item in items]
    data = dict(origin=view["origin"],layers=layers,sources=sources)
    geo = dict(type="FeatureCollection",features=features,sources=sources)
    for name,obj,prefix in [("vigneto.geojson",geo,""),("vigneto.js",data,"window.mappaUnita="),
                            ("rilievi.json",items,"")]:
        path = OUT/name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(prefix+json.dumps(obj,allow_nan=False,separators=(",",":")),encoding="ascii")
        tmp.replace(path)


if __name__=="__main__":
    main()
