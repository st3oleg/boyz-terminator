"""Prepara le anteprime locali per Analisi.html, senza rieseguire YOLO."""
import csv
import json
import subprocess
from pathlib import Path

import cv2
import imageio_ffmpeg
from telemetro import prepara_lidar

BASE = Path(__file__).resolve().parent
FPS = 30


def leggi_csv(path):
    frames = []
    for row in csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines()):
        n = int(row["frame"])
        if n == len(frames) + 1:
            frames.append([int(row["tempo_ms"]), []])
        if n != len(frames) or n < 1:
            raise ValueError(f"{path}: sequenza interrotta al frame {n}")
        if row["confidenza"]:
            coords = [int(row[k]) for k in ("x1", "y1", "x2", "y2")]
            frames[-1][1].append([round(float(row["confidenza"]) * 10000), *coords, row.get("classe", "person")])
    if not frames:
        raise ValueError(f"{path}: nessun fotogramma")
    return frames


def verifica(path, attesi):
    video = cv2.VideoCapture(str(path))
    try:
        n = 0
        while video.grab():
            n += 1
        if n != attesi or abs(video.get(cv2.CAP_PROP_FPS) - FPS) > 0.001:
            raise ValueError(f"{path}: video e CSV non allineati ({n}/{attesi})")
    finally:
        video.release()


def prepara():
    risultati = BASE / "risultati"
    sessioni = []
    for folder in sorted(risultati.iterdir()):
        paths = [folder / name for name in ("classi.csv", "rilevamenti.csv")]
        available = [path for path in paths if path.is_file()]
        if not available:
            continue
        csv_path = max(available, key=lambda p: p.stat().st_mtime_ns)
        nome = folder.name
        sorgenti = list((BASE / "registrazioni" / nome).glob("*-video.mkv"))
        if len(sorgenti) != 1:
            print(f"{nome} esclusa. Serve un solo MKV originale.")
            continue
        src = sorgenti[0]
        if src.stat().st_mtime_ns > csv_path.stat().st_mtime_ns:
            raise ValueError(f"{nome}: MKV più recente dei dati, ripetere l’analisi")
        frames = leggi_csv(csv_path)
        dest = csv_path.with_name("anteprima.mp4")
        # I PTS originali possono ripetersi. Un frame ogni 1/30 s rende univoco il seek.
        if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime:
            tmp = dest.with_suffix(".tmp.mp4")
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y",
                "-r", str(FPS), "-i", str(src), "-map", "0:v:0", "-fps_mode", "passthrough",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                "-g", str(FPS), "-crf", "17", "-movflags", "+faststart", str(tmp)], check=True)
            verifica(tmp, len(frames))
            tmp.replace(dest)
        else:
            verifica(dest, len(frames))
        print(nome, len(frames), flush=True)
        session = dict(nome=nome, fps=FPS, frames=frames, multi=csv_path.name == "classi.csv")
        pose_file = folder / "pose.json"
        if pose_file.exists():
            pose = json.loads(pose_file.read_text(encoding="utf8"))
            if (pose["source"] == src.name and len(pose["frames"]) == len(frames)
                    and pose_file.stat().st_mtime_ns >= src.stat().st_mtime_ns):
                session["poses"] = pose["frames"]
            else:
                print(nome, "Pose obsolete o non allineate, ripetere analisi_pose.py")
        try:
            session["lidar"] = prepara_lidar(src, folder / "telemetro.js", len(frames))
        except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
            print(nome, "Telemetro non disponibile:", exc)
            session["lidar"] = False
        sessioni.append(session)
    sessioni.sort(key=lambda s: s["nome"].rsplit("_", 1)[-1], reverse=True)
    dati = risultati / "sessioni.js"
    dati.write_text("window.sessioni=" + json.dumps(sessioni, separators=(",", ":")) + ";",
                    encoding="utf-8")


if __name__ == "__main__":
    prepara()
