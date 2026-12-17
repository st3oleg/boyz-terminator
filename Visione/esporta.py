"""Esporta il video annotato dai rilevamenti già salvati."""
import csv
from pathlib import Path
import cv2
import imageio_ffmpeg


def esporta(sorgente, out):
    frames = {}
    with (out / "rilevamenti.csv").open(encoding="utf-8") as file:
        for r in csv.DictReader(file):
            ms, boxes = frames.setdefault(int(r["frame"]), (int(r["tempo_ms"]), []))
            if r["confidenza"]:
                boxes.append(r)
    video = cv2.VideoCapture(str(sorgente))
    size = tuple(int(video.get(k)) for k in (3, 4))
    fps = (len(frames)-1)*1000/ms if ms > 0 else 1
    writer = imageio_ffmpeg.write_frames(str(out / "persone.mp4"), size, fps=fps,
        pix_fmt_in="bgr24", codec="libx264", macro_block_size=1,
        output_params=["-crf", "19", "-preset", "veryfast", "-movflags", "+faststart"], quality=None)
    writer.send(None)
    try:
        for i, (tempo, boxes) in frames.items():
            ok, frame = video.read()
            if not ok:
                raise ValueError(f"Fotogramma mancante: {i}")
            for box in boxes:
                x,y,u,v = (int(box[k]) for k in ("x1","y1","x2","y2"))
                cv2.rectangle(frame,(x,y),(u,v),(60,240,100),2)
                label = f"Persona {float(box['confidenza']):.0%}"
                top = max(20,y)
                cv2.rectangle(frame,(x,top-20),(x+128,top),(60,240,100),-1)
                cv2.putText(frame,label,(x+3,top-5),0,.52,(10,20,10),1,cv2.LINE_AA)
            caption = f"#{i:04d}    {tempo/1000:06.2f} s    Rilevamenti: {len(boxes)}"
            cv2.rectangle(frame,(0,0),(370,27),(25,25,25),-1)
            cv2.putText(frame,caption,(7,19),0,.53,(255,255,255),1,cv2.LINE_AA)
            writer.send(frame.tobytes())
    finally:
        video.release()
        writer.close()
    check = cv2.VideoCapture(str(out / "persone.mp4"))
    count = 0
    while check.grab():
        count += 1
    check.release()
    if count != len(frames):
        raise ValueError(f"Esportazione incompleta: {count}")
    print(f"Verificati {count} fotogrammi")
