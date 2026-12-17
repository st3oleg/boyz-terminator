"use strict";

// Le coordinate sono [punteggio, sinistra, alto, destra, basso, classe].
function iou(a, b) {
    const w = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    const h = Math.max(0, Math.min(a[4], b[4]) - Math.max(a[2], b[2]));
    const area = r => (r[3]-r[1]) * (r[4]-r[2]);
    const union = area(a) + area(b) - w*h;
    return union > 0 ? w*h / union : 0;
}

function conferme(frames, soglia, minimo) {
    let previous = [];
    return frames.map(([, boxes]) => {
        const current = boxes.filter(box => box[0] >= soglia * 100)
            .map(box => ({box, run: 1}));
        // Ogni riquadro può proseguire una sola sequenza del fotogramma precedente.
        const pairs = [];
        for (const now of current) {
            for (const prev of previous) {
                if (now.box[5] !== prev.box[5]) continue;
                const overlap = iou(now.box, prev.box);
                if (overlap >= 0.30) pairs.push({now, prev, overlap});
            }
        }
        const used = new Set();
        for (const {now, prev} of pairs.sort((a,b) => b.overlap - a.overlap)) {
            if (now.run > 1 || used.has(prev)) continue;
            now.run = prev.run + 1;
            used.add(prev);
        }
        for (const item of current) item.confirmed = item.run >= minimo;
        previous = current;
        return current;
    });
}

if (typeof module !== "undefined") module.exports = {conferme, iou};
