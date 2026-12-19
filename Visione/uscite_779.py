"""7.7.9 · Stessi PTS, modello e soglia del confronto sul disteso."""
import json
from verifica_prove import BASE, OUT, YOLO, cv2, torch, video_data

DEST = BASE/"risultati/disteso_778"
# Primo campione a 5 Hz con la persona completamente fuori dal campo visivo.
CASES = [("Attraversamento",14600),("Diagonale",37400),("Accovacciato",36840)]


def main():
    model = YOLO(BASE/"modelli/yolo11n.pt")
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    results = {}
    for key, end in CASES:
        src, = (BASE/"registrazioni").glob(key+"*/*.mkv")
        meta = json.loads(next(src.parent.glob("*.json")).read_bytes())["capture"]["video"]
        cached = json.loads((OUT/(src.parent.name+".json")).read_bytes())
        if cached["origin"] != meta["time_origin"] or len(cached["times"]) != meta["frames"]:
            raise ValueError("Cache 320 non allineata")
        runs = {}
        for size in (320,416,640):
            data = cached if size==320 else video_data(src,meta,model,size)
            if data["times"] != cached["times"]:
                raise ValueError("Tempi diversi")
            samples = data["samples"]
            for row in samples:
                row["t"] -= data["times"][0]
            runs[size] = samples
        results[key] = dict(exit=end, runs=runs)
        print(key,flush=True)
    (DEST/"uscite.json").write_text(json.dumps(results),encoding="ascii")


if __name__=="__main__":
    main()
