"""7.3.16.4 · Solo geometria offline, nessun comando o file missione."""
import hashlib
import json

import numpy as np

from mappa_filari import SRC, OUT, latlon_to_local_xy, wgs84


def fade(distance):
    # Tre metri per raccordare la correzione con derivata nulla ai bordi.
    f = np.clip(distance / 3, 0, 1)
    return f*f*(3-2*f)


def recenter(route, layers, basis):
    xy = route @ basis
    ends = np.array([points[0] for kind, _, points in layers if kind == "estremita"]) @ basis
    if len(ends) != 4:
        raise ValueError("Occorrono le due coppie di estremità della prova")
    _, low, high, _ = sorted(ends[:, 1])
    low += 2
    high -= 2
    if high <= low:
        raise ValueError("Testate non separabili")
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(route, axis=0), axis=1))]
    changes = np.zeros(len(route))
    target = np.full(len(route), np.nan)
    for kind, lane, points in layers:
        if kind != "centri" or lane not in (1, 3):
            continue
        x, y = (np.array(points) @ basis).T
        if not np.all(np.diff(y) > 0):
            raise ValueError("Centro corsia non ordinato")
        # Filtro simmetrico separato per ogni tratto, senza colmare i vuoti.
        smooth = np.convolve(np.pad(x, 2, mode="edge"), np.array([1, 2, 3, 2, 1])/9, "valid")
        for i, (cross, along) in enumerate(xy):
            margin = min(along-max(low, y[0]), min(high, y[-1])-along,
                         length[i]-.5, length[-1]-length[i]-.5)
            if margin <= 0:
                continue
            delta = np.interp(along, y, smooth)-cross
            if abs(delta) > .6:
                continue
            if np.isfinite(target[i]):
                raise ValueError("Assegnazione ambigua")
            target[i] = delta
            shift = fade(margin)*delta
            changes[i] = shift if abs(shift) >= .001 else 0
    return route+changes[:, None]*basis[:, 0], changes, target


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    with (SRC/meta["full_recording"]["drive"]).open(encoding="utf8") as f:
        header = json.loads(next(f))
    if header["capture_id"] != meta["capture"]["id"]:
        raise ValueError("Registro di altra prova")
    source = header["reference"]["points"]
    map_bytes = (OUT/"filari.js").read_bytes()
    view = json.loads(map_bytes.split(b"=", 1)[1])
    origin, basis = view["origin"], np.array(view["basis"])
    original = [[p["lon"], p["lat"]] for p in source]
    route = np.array([latlon_to_local_xy(lat, lon, *origin) for lon, lat in original])
    result, changes, target = recenter(route, view["layers"], basis)
    coords = [wgs84(p, origin) if d else original[i] for i,(p,d) in enumerate(zip(result, changes))]
    # Verifica indipendente delle due zone di inversione di AnelloFilari1.
    if len(coords) != 453 or any(coords[a:b] != original[a:b] for a,b in
                                [(0,1), (19,60), (238,281), (452,453)]):
        raise ValueError("Controllo raccordi o chiusura fallito")
    mask = changes != 0
    if not mask.any():
        raise ValueError("Nessuna correzione applicabile")
    digest = hashlib.sha256(map_bytes).hexdigest()
    features = [dict(type="Feature", properties=dict(livello=name, uso="solo analisi", mappa_sha256=digest),
                     geometry=dict(type="LineString", coordinates=points))
                for name,points in [("originale",original), ("ricentrata",coords)]]
    payload = dict(origin=origin, original=route.tolist(), virtual=result.tolist(),
                   changed=int(mask.sum()), max_cm=round(float(abs(changes).max()*100),1))
    for name,obj,prefix in [("tracce.geojson",dict(type="FeatureCollection", features=features),""),
                            ("tracce.js",payload,"window.tracceOffline=")]:
        path = OUT/name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(prefix+json.dumps(obj, allow_nan=False, separators=(",",":")),encoding="ascii")
        tmp.replace(path)
    print("Punti corretti",mask.sum(),"su",len(coords),"massimo cm",payload["max_cm"])
    for delta in (target, target-changes):
        print("Scarto mediano e P95 (cm)", np.percentile(abs(delta[mask])*100,[50,95]))
    print("Variazione massima correzione tra punti (cm)",abs(np.diff(changes)).max()*100)


if __name__ == "__main__":
    main()
