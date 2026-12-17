"""Confronto posture sul PC per i riquadri già trovati a ogni risoluzione."""
import csv
import json
import subprocess
import cv2
import onnxruntime as ort
from benchmark_pi import BASE, SIZES, sources, verify

def pose(frame,model,width,height):
    pad = (height-width*3//4)//2
    resized = cv2.resize(frame,(width,width*3//4))
    resized = cv2.copyMakeBorder(resized,pad,pad,0,0,cv2.BORDER_CONSTANT,value=(114,114,114))
    rows = model.run(None,{"images":cv2.dnn.blobFromImage(resized,1/255,swapRB=True)})[0][0].T
    rows = rows[rows[:,4]>=0.30]
    boxes = rows[:,:4].copy()
    boxes[:,:2] -= boxes[:,2:]/2
    keep = cv2.dnn.NMSBoxes(boxes.tolist(),rows[:,4].tolist(),0.30,0.7)
    result = []
    scale = 640/width
    for i in keep:
        x,y,w,h = boxes[i]
        bounds = [round(float(v)*scale) for v in (x,y-pad,x+w,y-pad+h)]
        points = [[round(float(a)*scale),round((float(b)-pad)*scale),round(float(c),3)]
                  for a,b,c in rows[i,5:].reshape(-1,3)]
        result.append([bounds,points])
    return result


def main():
    folder = BASE/"risultati/benchmark_pi"
    manifest = json.loads((BASE/"modelli/benchmark.json").read_text())
    clip,src,count = next(sources(BASE/"registrazioni"))
    opt = ort.SessionOptions()
    opt.intra_op_num_threads=2
    for width,height in SIZES.items():
        name="yolo11n-pose" + ("" if width==640 else f"-{width}") + ".onnx"
        model=ort.InferenceSession(str(verify(BASE/"modelli"/name,manifest[name])),opt,providers=["CPUExecutionProvider"])
        frames,poses=[],[]
        v=cv2.VideoCapture(str(src))
        with (folder/f"persone_{width}.csv").open() as file:
            for row in csv.DictReader(file):
                if row["clip"]!=clip:
                    continue
                i=int(row["frame"])
                ok,frame=v.read()
                if not ok:
                    raise ValueError(i)
                if i<=347 or i>=1417:
                    boxes=[[5000,*b,"person"] for b in json.loads(row["boxes"]) if b[3]-b[1]>150]
                    frames.append([i,boxes])
                    poses.append(pose(frame,model,width,height) if boxes else [])
        v.release()
        if len(frames)!=776:
            raise ValueError("Campione incompleto")
        script="""const s=JSON.parse(require('fs').readFileSync(0,'utf8'));
require('./posture').associaPose(s);
const counts={};
for(const [,boxes] of s.frames) {
    const posture = boxes[0]?.[6] || 'Assente';
    counts[posture]=(counts[posture]||0)+1;
}
console.log(JSON.stringify(counts))"""
        report=subprocess.check_output(["node","-e",script],cwd=BASE,input=json.dumps(dict(frames=frames,poses=poses)),text=True)
        print(width,report,flush=True)
        (folder/f"posture_{width}.json").write_text(report,encoding="utf8")

if __name__=="__main__":
    main()
