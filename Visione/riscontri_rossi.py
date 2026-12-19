"""7.7.5 · Riscontri offline per i nove rossi senza ID del giro delle 16:45."""
import csv
import json
import math

from sincronia_visione import OUT, SRC, packets
from validita_lidar import position_reader, world, flags

# Fotogramma di conferma (da 1), distanza in mm e angolo indicativo del
# raggio più vicino nel gruppo rosso. Fascia 1 m, memoria 1 s, soglia 200 ms.
CASES = [(4378, 1886.75, -15.2), (4658, 2408.5, -9.8), (6687, 2085, -7.4),
         (7603, 1821.25, 5.4), (7611, 2525.5, 9.7), (7616, 2657.5, 3.0),
         (7689, 1699.25, -9.0), (7773, 584.5, 4.7), (7806, 438.5, 38.5)]


def row_segments(lat, lon):
    def local(b, a):
        return complex((b-lon)*111320*math.cos(math.radians(lat)), (a-lat)*111132)

    for feature in json.loads((OUT/"vigneto.geojson").read_bytes())["features"]:
        if feature["properties"]["tipo"] == "filari":
            line = [local(*p) for p in feature["geometry"]["coordinates"]]
            yield from ((a, b-a) for a, b in zip(line, line[1:]) if b != a)


def review():
    data = json.loads((OUT/"dati.js").read_text("ascii").split("(", 1)[1][:-3])
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    if data["origin"] != meta["capture"]["video"]["time_origin"]:
        raise ValueError("Origine temporale diversa")
    full = meta["full_recording"]
    pose = position_reader(data)
    segments = list(row_segments(*data["fixes"][0]["xy"]))
    times = [data["times"][i-1] for i, _, _ in CASES]
    stream = packets(SRC/full["sensors"], full["sensor_id"], data["origin"])
    samples = [(t, p) for t, p in stream if any(abs(t-c) < 2200 for c in times)]
    for (frame, distance, angle), c in zip(CASES, times):
        matches = [(t, points, a, q) for t, points in samples if 0 <= c-round(t) <= 150
                   for a, d, q in points if d == distance and abs((a-angle+180)%360-180) < .1
                   and [a, d] in data["scans"][frame-1]]
        if len(matches) != 1:
            raise ValueError(f"Raggio assente o ambiguo al fotogramma {frame}")
        t, points, a, quality = matches[0]
        z = complex(*world(pose(t), a, distance))
        gap = min(abs(z-start-vector*max(0, min(1, ((z-start)/vector).real)))
                  for start, vector in segments)
        offsets = []
        for u, rays in samples:
            if abs(u-t) <= 2000:
                ref = pose(u)
                if ref is None:
                    raise ValueError(f"Posa assente a {u} ms")
                if any(d > 80 and abs(complex(*world(ref, b, d))-z) <= .2 for b, d, _ in rays):
                    offsets.append(round(u-t, 2))
        yield [frame, c, round(t, 2), distance, quality, round(flags(points)[0], 3),
               round(gap, 3), len(offsets), json.dumps(offsets)]


if __name__ == "__main__":
    rows = list(review())
    with (OUT/"riscontri_rossi.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["frame", "conferma_pts_ms", "pacchetto_pts_ms", "distanza_mm",
                         "qualita", "passo_gradi", "distanza_filare_m", "pacchetti", "delta_ms"])
        writer.writerows(rows)
    print(len(rows), "episodi senza ID verificati")
