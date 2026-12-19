"""7.6.1 · Verifica temporale offline di Anello 16:45, senza associazione spaziale."""
import csv
import gzip
import json
from math import ceil
from prepara_guida import OUT, SRC


def packets(path, sensor_id, origin):
    with gzip.open(path, "rt", encoding="utf8") as f:
        if json.loads(next(f))["capture_id"] != sensor_id:
            raise ValueError("Identificativo sensori diverso")
        count = 0
        previous = float("-inf")
        for line in f:
            row = json.loads(line)
            if row["event"] == "stop":
                if row["lost"] or row["packets"] != count:
                    raise ValueError("Pacchetti mancanti")
                return
            for packet in row["lidar"]:
                t = (packet["timestamp"] - origin)*1000
                if t < previous:
                    raise ValueError("Pacchetti fuori ordine")
                previous = t
                count += 1
                yield t, packet["samples"]
        raise ValueError("Registro incompleto")


def align(samples, stream):
    stream = iter(stream)
    packet = next(stream, None)
    last = None
    bins = {}
    for sample in samples:
        t = sample["t"]
        while packet and packet[0] <= t:
            last, points = packet
            for angle, distance, _ in points:
                bins[round(angle*2) % 720] = (last, angle, distance)
            packet = next(stream, None)
        front = [t-stamp for stamp, angle, d in bins.values()
                 if t-stamp <= 150 and d > 80 and abs((angle+180)%360-180) <= 30]
        yield dict(frame=sample["frame"]+1, pts_ms=t, riquadri=len(sample["boxes"]),
                   stato="lidar_non_recente" if last is None or t-last > 150 else
                         "ritorni_prua" if front else "nessun_ritorno_prua",
                   eta_pacchetto_ms=None if last is None else round(t-last, 3),
                   ritorni_prua=len(front),
                   eta_min_prua_ms=round(min(front), 3) if front else None,
                   eta_max_prua_ms=round(max(front), 3) if front else None)
    for _ in stream:  # Controlla anche la chiusura del registro.
        pass


def main():
    mission, = SRC.glob("*.json")
    meta = json.loads(mission.read_bytes())
    full = meta["full_recording"]
    data = json.loads((OUT/"dati.js").read_text("ascii").split("(", 1)[1][:-3])
    samples = json.loads((OUT/"persone.js").read_text("ascii").split("=", 1)[1].strip().rstrip(";"))
    if (meta["capture"]["video"]["time_origin"] != data["origin"] or not samples or
            any(data["times"][r["frame"]] != r["t"] for r in samples) or
            any(a["t"] > b["t"] for a,b in zip(samples, samples[1:]))):
        raise ValueError("Tempi video incoerenti")
    rows = list(align(samples, packets(SRC/full["sensors"], full["sensor_id"], data["origin"])))
    with (OUT/"sincronia_visione.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    for group in (rows, [r for r in rows if r["riquadri"]]):
        print(len(group), "campioni,", sum(r["ritorni_prua"]>0 for r in group), "con ritorni a prua")
        for key in ("eta_pacchetto_ms", "eta_min_prua_ms"):
            values = sorted(r[key] for r in group if r[key] is not None)
            print(key, len(values), [values[ceil(p*len(values))-1] for p in (.5,.95,1)] if values else [])


if __name__ == "__main__":
    main()
