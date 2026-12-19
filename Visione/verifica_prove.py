"""7.7.7 · Prove indipendenti sui PTS originali. Solo elaborazione locale."""
import json
import subprocess
from fractions import Fraction
import imageio_ffmpeg
from persone_guida import BASE, SRC, YOLO, cv2, torch

OUT = BASE / "risultati" / "verifica_777"


def video_data(src, meta, model, size=320):
    lines = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-copyts",
        "-i", str(src), "-map", "0:v:0", "-c:v", "copy", "-f", "framecrc", "-"], text=True).splitlines()
    tick = Fraction(next(x.split(":")[1].strip() for x in lines if x.startswith("#tb 0:")))
    times = [round(int(x.split(",")[2])*tick*1000) for x in lines if x.startswith("0,")]
    assert len(times) == meta["frames"] and times == sorted(times)
    cap = cv2.VideoCapture(str(src))
    due = times[0]
    samples = []
    try:
        for i,t in enumerate(times):
            if not cap.grab():
                raise ValueError(f"{src} frame {i}")
            if t < due:
                continue
            due += 200
            ok, image = cap.retrieve()
            if not ok or image.shape[:2] != (480,640):
                raise ValueError("Formato video")
            result = model.predict(image, classes=[0], imgsz=size, conf=.5, verbose=False, device="cpu")[0]
            boxes = [dict(box=[round(x) for x in b[:4]], score=round(b[4]*100))
                     for b in result.boxes.data.tolist()]
            samples.append(dict(t=t, frame=i, boxes=boxes))
    finally:
        cap.release()
    return dict(times=times, samples=samples, origin=meta["time_origin"])


def videos():
    OUT.mkdir(exist_ok=True, parents=True)
    model = YOLO(BASE/"modelli/yolo11n.pt")
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    for src in sorted((BASE/"registrazioni").rglob("*.mkv"), key=lambda f:not f.parent.name.startswith("Disteso")):
        if src.parent == SRC:
            continue
        meta = json.loads(next(src.parent.glob("*.json")).read_bytes())["capture"]["video"]
        dest = OUT/(src.parent.name+".json")
        if dest.exists() and dest.stat().st_mtime_ns>src.stat().st_mtime_ns:
            continue
        data = video_data(src, meta, model)
        dest.write_text(json.dumps(data),encoding="utf8")
        print(src.parent.name,len(data["samples"]),sum(bool(s["boxes"]) for s in data["samples"]),flush=True)


if __name__=="__main__":
    videos()
