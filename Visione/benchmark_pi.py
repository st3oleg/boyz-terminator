"""Prova offline dei due MKV originali. Nessun accesso a camere o attuatori."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time

BASE = Path(__file__).resolve().parent
CLIPS = [
    ("gggggggggggggg_1797434350", "2be3dd350e3a4b7f9f3695f54fd00e41", 1845,
     "7380fd6d561d06348f2132b2619bdc623ae7db3c1a24a0aa2e4fb08fcfdc0586"),
    ("Filare_1_1797434167", "54743d854cd34b16895627b7b0b144b3", 2127,
     "4db503c2435e0ff91ef56a81e67c0f3a9cb33ab58a7aff0ba4bec4ad2ae1fae7")
]
WEIGHTS = ("yolo11n.onnx", "yolo11n-pose.onnx")


SIZES = {640:480,416:320,320:256}

def predictor(weights, threads, conditional=False, pose_every=1):
    import cv2
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    models = [ort.InferenceSession(str(w), options, providers=["CPUExecutionProvider"]) for w in weights]

    _,_,height,width = models[0].get_inputs()[0].shape
    if any(m.get_inputs()[0].shape[2:] != [height,width] for m in models):
        raise ValueError("Dimensioni dei modelli diverse")
    pad = (height-width*3//4)//2

    remaining = 0

    def reset():
        nonlocal remaining
        remaining = 0

    def predict(frame):
        nonlocal remaining
        if frame.shape[:2] != (480,640):
            raise ValueError(f"Risoluzione inattesa: {frame.shape}")
        if width != 640:
            frame = cv2.resize(frame, (width,width*3//4), interpolation=cv2.INTER_LINEAR)
            frame = cv2.copyMakeBorder(frame,pad,pad,0,0,cv2.BORDER_CONSTANT,value=(114,114,114))
        blob = cv2.dnn.blobFromImage(frame, 1/255, swapRB=True)
        counts = []
        people = []
        for model in models:
            if counts and conditional:
                if not people:
                    reset()
                    break
                if remaining:
                    remaining -= 1
                    break
                remaining = pose_every - 1
            rows = model.run(None, {"images":blob})[0][0].T
            scores = rows[:,4:5] if rows.shape[1] == 56 else rows[:,4:84]
            best = scores.max(axis=1)
            mask = best >= 0.30
            boxes = rows[mask,:4].copy()
            labels = scores[mask].argmax(axis=1)
            boxes[:,:2] -= boxes[:,2:]/2
            # Separa le classi durante la soppressione dei riquadri sovrapposti.
            boxes[:,:2] += labels[:,None] * 7680
            keep = cv2.dnn.NMSBoxes(boxes.tolist(), best[mask].tolist(), 0.30, 0.7)
            counts.append(len(keep))
            if len(counts) == 1:
                for k in keep:
                    k = int(k)
                    if labels[k] == 0 and best[mask][k] >= 0.50:
                        x,y,w,h = boxes[k]
                        scale = 640/width
                        people.append([round(float(v)*scale) for v in (x,y-pad,x+w,y-pad+h)])
        return counts,people
    predict.reset = reset
    return predict


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 diverso: {path}")
    return path


def sources(media):
    for name, uid, count, digest in CLIPS:
        path = media / uid / "video.mkv"
        if not path.is_file():
            path = media / name / (name + "_" + uid + "-video.mkv")
        yield name, verify(path, digest), count


def temperature():
    zone = Path("/sys/class/thermal/thermal_zone0/temp")
    if zone.exists():
        return int(zone.read_text()) / 1000
    if platform.system() == "Linux":
        raise RuntimeError("Temperatura CPU non disponibile")
    return None


def throttled():
    if not shutil.which("vcgencmd"):
        return None
    proc = subprocess.run(["vcgencmd","get_throttled"], capture_output=True, text=True, timeout=3)
    return proc.stdout.strip() if not proc.returncode else None


def sample(proc, psutil):
    mem = psutil.virtual_memory()
    temp = temperature()
    if temp is not None and temp >= 80:
        raise RuntimeError(f"Prova interrotta per temperatura: {temp} C")
    if mem.available < 200 * 1024**2:
        raise RuntimeError("Prova interrotta: meno di 200 MiB disponibili")
    return dict(cpu_system=psutil.cpu_percent(), cpu_process=proc.cpu_percent(),
                rss_mib=round(proc.memory_info().rss / 1024**2, 1),
                available_mib=round(mem.available / 1024**2), temp_c=temp)


def run_clip(path, name, count, predict, cv2, psutil, proc, limit):
    cap = cv2.VideoCapture(str(path))
    predict.reset()
    target = min(limit or count, count)
    samples, times = [], []
    persons = pose_calls = 0
    try:
        if not cap.isOpened():
            raise ValueError(f"Video non leggibile: {path}")
        before = sample(proc, psutil)
        counter0 = psutil.cpu_times()
        cpu0 = time.process_time()
        start = last = time.perf_counter()
        for i in range(1, target + 1):
            t = time.perf_counter()
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"{name}: manca il frame {i}")
            counts, people = predict(frame)
            persons += bool(people)
            pose_calls += len(counts) == 2
            now = time.perf_counter()
            times.append((now-t)*1000)
            if now-last >= 2 or i == target:
                stats = sample(proc, psutil)
                samples.append(stats)
                emit("sample", clip=name, frame=i, elapsed=round(now-start,2),
                     fps=round(i/(now-start),3), **stats)
                last = now
        duration = now-start
        cpu = (time.process_time()-cpu0)*100/duration
        counter1 = psutil.cpu_times()
        delta = {k:v-getattr(counter0,k) for k,v in counter1._asdict().items()}
        total = sum(v for k,v in delta.items() if k not in ("guest","guest_nice","interrupt","dpc"))
        busy = total - delta["idle"] - delta.get("iowait",0)
        if target == count and cap.grab():
            raise ValueError("Il video contiene più fotogrammi del previsto")
    finally:
        cap.release()
    temps = [s["temp_c"] for s in [before]+samples if s["temp_c"] is not None]
    emit("result", clip=name, person_frames=persons, pose_calls=pose_calls,
         total_mib=round(psutil.virtual_memory().total/1024**2), cores=os.cpu_count(), frames=target, expected=count, seconds=round(duration,2),
         over_200_ms=sum(t > 200 for t in times), max_ms=round(max(times),1),
         fps=round(target/duration,3), p95_ms=round(sorted(times)[math.ceil(.95*target)-1],1),
         cpu_process=round(cpu,1), cpu_system_mean=round(100*busy/total,1) if total else None,
         cpu_system_peak=max(s["cpu_system"] for s in samples),
         rss_peak_sampled_mib=max(s["rss_mib"] for s in samples),
         min_available_mib=min(s["available_mib"] for s in samples),
         temp_start_c=before["temp_c"], temp_max_c=max(temps,default=None),
         temp_end_c=samples[-1]["temp_c"], throttled=throttled())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, default=Path.home()/"Documents/missions/media")
    parser.add_argument("--limit", type=int, default=0, help="Primi N frame di ciascun video, 0 per tutti")
    parser.add_argument("--pose", action="store_true", help="Esegue anche YOLO Pose su ogni immagine")
    parser.add_argument("--conditional", action="store_true", help="Pose solo se una persona raggiunge il 50%")
    parser.add_argument("--width", type=int, choices=SIZES, default=640)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--pose-every", type=int, choices=(1,2,3), default=1)
    parser.add_argument("--pin", action="store_true")
    args = parser.parse_args()
    if args.limit < 0 or args.threads < 1:
        parser.error("Limite o numero di thread non valido")
    if args.pose_every != 1 and not args.conditional:
        parser.error("--pose-every richiede --conditional")
    affinity = None
    if args.pin:
        affinity = sorted(os.sched_getaffinity(0))[-args.threads:]
        if len(affinity) != args.threads:
            parser.error("Core insufficienti")
        os.sched_setaffinity(0, affinity)
        affinity = sorted(os.sched_getaffinity(0))
    os.environ.update(OMP_NUM_THREADS=str(args.threads), OPENBLAS_NUM_THREADS="1")
    import psutil
    proc = psutil.Process()
    clips = list(sources(args.media))
    manifest = json.loads((BASE/"modelli/benchmark.json").read_text())
    names = [n if args.width==640 else n.replace(".onnx",f"-{args.width}.onnx")
             for n in WEIGHTS if args.pose or args.conditional or "pose" not in n]
    weights = [verify(BASE/"modelli"/n,manifest[n]) for n in names]
    sample(proc,psutil)
    time.sleep(2)
    emit("baseline", machine=platform.machine(), system=platform.system(), cores=os.cpu_count(),
         width=args.width, height=SIZES[args.width], conditional=args.conditional, affinity=affinity,
         pose_every=args.pose_every if len(weights)==2 else 0,
         total_mib=round(psutil.virtual_memory().total/1024**2), threads=args.threads, models=[p.name for p in weights], throttled=throttled(), **sample(proc,psutil))
    import cv2
    import onnxruntime
    cv2.setNumThreads(1)
    predict = predictor(weights, args.threads, args.conditional, args.pose_every)
    cap = cv2.VideoCapture(str(clips[0][1]))
    try:
        for _ in range(3):
            ok, frame = cap.read()
            if not ok:
                raise ValueError("Riscaldamento non riuscito")
            counts, _ = predict(frame)
    finally:
        cap.release()
    emit("warmup", onnxruntime=onnxruntime.__version__, opencv=cv2.__version__,
         boxes=counts, **sample(proc,psutil))
    for name,path,count in clips:
        run_clip(path,name,count,predict,cv2,psutil,proc,args.limit)


if __name__ == "__main__":
    main()
