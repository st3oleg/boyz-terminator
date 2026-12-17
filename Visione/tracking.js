"use strict";
const overlapTrack = typeof module === "undefined" ? iou : require("./conferme").iou;

// Ricostruzione cronologica per rendere identici riproduzione, pausa e salti.
function traccia(frames, run, holdMs) {
    const snapshots = [], losses = [];
    let active = [], nextId = 1, expired = 0, lastExpired = null;
    let j = 0;
    for (let i = 0; i < frames.length; i++) {
        const ms = frames[i][0];
        const sampled = run.indices[j] === i;
        const items = sampled ? run.results[j++] : [];
        const pairs = [];
        for (const track of active) {
            // Le immagini saltate dalla simulazione non sono mancate osservazioni.
            if (track.lost && ms - track.ms > holdMs) continue;
            for (const item of items) {
                if (!item.confirmed || track.box[5] !== item.box[5]) continue;
                const score = overlapTrack(track.box, item.box);
                if (score >= 0.30) pairs.push({track, item, score});
            }
        }
        // Priorità alle tracce continue e poi alle corrispondenze più forti.
        pairs.sort((a,b) => Number(a.track.lost) - Number(b.track.lost) || b.score - a.score);
        const matches = new Map(), assigned = new Set();
        for (const {track,item} of pairs) {
            if (matches.has(item) || assigned.has(track)) continue;
            matches.set(item,track);
            assigned.add(track);
        }

        const next = [], seen = new Set(), observed = [];
        for (const item of items) {
            if (!item.confirmed) {
                observed.push(item);
                continue;
            }
            const prior = matches.get(item);
            const id = prior?.id ?? nextId++;
            const track = {id, box:item.box, ms, frame:i, lost:false};
            next.push(track);
            seen.add(id);
            observed.push({...item, id, recovered:!!prior?.lost});
        }
        for (const track of active) {
            if (seen.has(track.id)) continue;
            if (!sampled && !track.lost) {
                next.push(track);
                continue;
            }
            if (!track.lost && losses.at(-1) !== i) losses.push(i);
            if (holdMs > 0 && ms - track.ms <= holdMs) {
                next.push(track.lost ? track : {...track,lost:true});
            } else {
                expired++;
                lastExpired = track;
            }
        }
        active = next;
        snapshots.push({observed:sampled ? observed : null,
            missing:active.filter(t => t.lost), expired, lastExpired});
    }
    return {snapshots, losses};
}
if (typeof module !== "undefined") module.exports = {traccia};
