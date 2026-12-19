"""7.5.1 · Osservazione USB 1 senza accesso ai comandi del Rover."""
import argparse
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import time

from benchmark_pi import BASE, emit, predictor, sample, verify


def snapshot(port=8081):
    http = HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        http.request("GET", "/snapshot")
        response = http.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "image/jpeg":
            raise ValueError(f"USB 1 non disponibile (HTTP {response.status})")
        data = response.read(2_000_001)
        if len(data) > 2_000_000 or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise ValueError("JPEG incompleto o troppo grande")
        return data
    finally:
        http.close()


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = sum((x[2]-x[0]) * (x[3]-x[1]) for x in (a, b))
    return w*h / max(1, area-w*h)


class Tracks:
    def __init__(self):
        self.items = {}
        self.next_id = 1

    def update(self, boxes, now):
        # Dopo una lacuna richiedi due nuove osservazioni anche per un ID noto.
        active = {k: v for k, v in self.items.items()
                  if now-v["last"] <= (1 if v["confirmed"] else 0.4) and
                  (v["confirmed"] or v["seen"])}
        pairs = sorted((iou(v["box"], box), k, j)
                       for k, v in active.items() for j, box in enumerate(boxes))
        matched = {}
        used = set()
        for score, k, j in reversed(pairs):
            if score >= 0.30 and k not in used and j not in matched:
                matched[j] = k
                used.add(k)
        for k, v in active.items():
            if k not in used:
                v["seen"] = False
        for j, box in enumerate(boxes):
            k = matched.get(j)
            if k is None:
                k = self.next_id
                self.next_id += 1
            prev = active.get(k)
            confirmed = bool(prev and prev["seen"] and now-prev["last"] <= 0.4)
            active[k] = dict(box=box, last=now, seen=True,
                             confirmed=confirmed or bool(prev and prev["confirmed"]),
                             current=confirmed)
        self.items = active
        return [dict(id=k, box=v["box"], age_ms=round((now-v["last"])*1000),
                     state=("memoria" if not v["seen"] else
                            "confermata" if v["current"] else "provvisoria"))
                for k, v in active.items() if v["seen"] or v["confirmed"]]


def observe(seconds, predict, read=snapshot):
    import cv2
    import numpy as np
    import psutil

    proc = psutil.Process()
    proc.cpu_percent()
    psutil.cpu_percent()
    total = round(psutil.virtual_memory().total / 1024**2)
    tracks = Tracks()
    def report(elapsed):
        stats = sample(proc, psutil)
        emit("risorse", seconds=round(elapsed, 4), cpu_process_total_pct=100*psutil.cpu_count(),
             cpu_system_total_pct=100, ram_used_mib=total-stats["available_mib"],
             ram_total_mib=total, **stats)

    sample(proc, psutil)
    start = due = time.monotonic()
    check = start + 1
    previous = None
    frames = failures = slow = 0
    while due < start + seconds:
        time.sleep(max(0, due-time.monotonic()))
        t = time.monotonic()
        if t >= start + seconds:
            break
        due = t + 0.2
        if t >= check and start + seconds - t >= 0.1:
            report(t-start)
            check = t + 1
        requested = time.time_ns() // 1_000_000
        try:
            jpeg = read()
            digest = hashlib.sha256(jpeg).digest()
            if digest == previous:
                raise ValueError("JPEG identico al precedente")
            previous = digest
            frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            if frame is None or frame.shape[:2] != (480, 640):
                raise ValueError("Attesa USB 1 a 640×480")
        except (HTTPException, OSError, ValueError, cv2.error) as error:
            failures += 1
            emit("sconosciuto", request_unix_ms=requested, reason=str(error),
                 tracks=tracks.update([], time.monotonic()))
            continue
        before = time.monotonic()
        _, boxes = predict(frame)
        inference = (time.monotonic()-before)*1000
        elapsed = (time.monotonic()-t)*1000
        frames += 1
        slow += elapsed > 200
        emit("immagine", request_unix_ms=requested, seconds=round(time.monotonic()-start, 4),
             inference_ms=round(inference, 2),
             latency_ms=round(elapsed, 1), tracks=tracks.update(boxes, t))
    # Includi anche la frazione finale della finestra di misura.
    time.sleep(max(0, start + seconds - time.monotonic()))
    duration = time.monotonic()-start
    report(duration)
    emit("fine", frames=frames, fps=round(frames/duration, 2), unknown=failures, over_200_ms=slow)
    return frames


if __name__ == "__main__":
    import cv2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--secondi", type=int, default=30)
    args = parser.parse_args()
    if args.secondi <= 0:
        parser.error("Durata positiva richiesta")
    cv2.setNumThreads(1)
    model = BASE / "modelli/yolo11n-320.onnx"
    manifest = json.loads((BASE / "modelli/benchmark.json").read_text())
    detect = predictor([verify(model, manifest[model.name])], 3)
    if not observe(args.secondi, detect):
        raise SystemExit("Nessuna immagine elaborata")
