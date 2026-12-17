"""Prova locale sul campione Ultralytics o sul primo frame di un video."""
import argparse
from pathlib import Path

import cv2
from rilevatore import BASE, carica_modello, persone
from ultralytics.utils import ASSETS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", nargs="?", type=Path)
    args = parser.parse_args()
    if args.video:
        if not args.video.is_file():
            parser.error(f"File assente: {args.video}")
        video = cv2.VideoCapture(str(args.video))
        try:
            ok, frame = video.read()
        finally:
            video.release()
        if not ok:
            parser.error("Primo fotogramma illeggibile")
        nome = args.video.stem + "_primo_frame"
    else:
        frame = cv2.imread(str(ASSETS / "bus.jpg"))
        if frame is None:
            parser.error("Campione Ultralytics assente")
        nome = "prova_yolo"
    risultato = persone(carica_modello(), frame)
    output = BASE / "risultati" / (nome + ".jpg")
    output.parent.mkdir(exist_ok=True)
    if not cv2.imwrite(str(output), risultato.plot()):
        raise OSError(output)
    print(f"Persone rilevate: {len(risultato.boxes)}. Immagine: {output}")


if __name__ == "__main__":
    main()
