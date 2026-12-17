"use strict";
const verificaConferme = typeof module === "undefined" ? conferme : require("./conferme").conferme;

// Prima immagine disponibile a partire da ogni scadenza. Nessun recupero
// delle scadenze perse e nessun riuso di immagini con lo stesso tempo.
function campiona(frames, fps) {
    if (!fps) return frames.map((_, i) => i);
    const indices = [];
    let next = 0;
    for (let i = 0; i < frames.length; i++) {
        const elapsed = (frames[i][0] - frames[0][0]) * fps;
        if (elapsed < next) continue;
        indices.push(i);
        next = (Math.floor(elapsed / 1000) + 1) * 1000;
    }
    return indices;
}

function simula(frames, fps, soglia, minimo, prepare = null) {
    const indices = campiona(frames, fps);
    const raw = indices.map(i => frames[i]);
    const samples = prepare ? prepare(raw) : raw;
    const results = verificaConferme(samples, soglia, minimo);
    let total = 0, pending = 0, first = null;
    results.forEach((items, j) => {
        if (items.some(item => item.confirmed)) {
            total++;
            if (first === null) first = samples[j][0] - samples[0][0];
        } else if (items.length) pending++;
    });
    return {indices, results, total, pending, first};
}

if (typeof module !== "undefined") module.exports = {campiona, simula};
