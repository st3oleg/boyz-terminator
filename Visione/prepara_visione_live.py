"""Prepara i video, i rilevamenti e le misure di elaborazione offline."""
import json
import subprocess
import sys
import time
import psutil

import cv2
import imageio_ffmpeg
from benchmark_pi import BASE, predictor, verify, sample
from visione_live import Tracks

OUT = BASE / "risultati" / "visione_live"
FPS = 25
CLIPS = [
    ("persona", "Persona · prima prova", "gggggggggggggg_1797434350"),
    ("filare", "Filare 1", "Filare_1_1797434167"),
    ("disteso", "Manichino disteso · 09:37", "Disteso_Lontano_2026-12-17_09-37-18"),
    ("anello", "Anello · 16:45 · PWM 60%", "Anello_2026-12-17_16-45-12_PWM60"),
]


def prepare(key, name, folder, predict):
    source, = (BASE / "registrazioni" / folder).glob("*-video.mkv")
    video = OUT / (key + ".mp4")
    if not video.exists() or video.stat().st_mtime_ns < source.stat().st_mtime_ns:
        tmp = video.with_suffix(".tmp.mp4")
        # Conserva la durata dei PTS variabili e crea una base comune per i salti.
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y",
                        "-i", str(source), "-an", "-vf", f"setpts=PTS-STARTPTS,fps={FPS}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                        "-g", str(FPS), "-crf", "17", "-movflags", "+faststart", str(tmp)],
                       check=True)
        tmp.replace(video)
    cap = cv2.VideoCapture(str(video))
    tracks = Tracks()
    samples = []
    stats = []
    proc = psutil.Process()
    total = round(psutil.virtual_memory().total / 1024**2)
    try:
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if count <= 0 or cap.get(cv2.CAP_PROP_FPS) != FPS:
            raise ValueError(f"Video non valido {video}")
        sample(proc, psutil)
        start = last = time.perf_counter()
        latencies = []
        for i in range(count):
            if not cap.grab():
                raise ValueError(f"Frame {i} assente in {video}")
            if i % (FPS // 5):
                continue
            ok, frame = cap.retrieve()
            if not ok:
                raise ValueError(f"Frame {i} illeggibile")
            before = time.perf_counter()
            _, boxes = predict(frame)
            latencies.append((time.perf_counter()-before)*1000)
            samples.append(tracks.update(boxes, i/FPS))
            if len(latencies) == 10 or i + FPS//5 >= count:
                now = time.perf_counter()
                row = sample(proc, psutil)
                row.update(end=len(samples), seconds=round(now-start, 4),
                           fps=round(len(latencies)/(now-last), 2),
                           latency_ms=round(sum(latencies)/len(latencies), 2),
                           ram_total_mib=total, ram_used_mib=total-row["available_mib"],
                           cpu_process_total_pct=psutil.cpu_count()*100)
                stats.append(row)
                last = now
                latencies.clear()
    finally:
        cap.release()
    print(key, count, len(samples), sum(any(t["state"] == "confermata" for t in s)
                                        for s in samples), flush=True)
    return dict(key=key, name=name, source=source.name, frames=count, fps=FPS,
                samples=samples, stats=stats)


if __name__ == "__main__":
    cache = BASE / ".cache/onnx_tools"
    if cache.is_dir():
        sys.path.append(str(cache))
    cv2.setNumThreads(1)
    model = BASE / "modelli/yolo11n-320.onnx"
    manifest = json.loads((model.parent / "benchmark.json").read_text())
    detect = predictor([verify(model, manifest[model.name])], 3)
    OUT.mkdir(exist_ok=True, parents=True)
    clips = [prepare(*clip, detect) for clip in CLIPS]
    temp = OUT / "indice.tmp"
    temp.write_text("window.proveVisione=" + json.dumps(clips, separators=(",", ":")) + ";\n",
                    encoding="ascii")
    temp.replace(OUT / "indice.js")
