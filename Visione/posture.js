"use strict";
const poseIoU = typeof module === "undefined" ? iou : require("./conferme").iou;
const posture = ["In piedi","Seduta","Accovacciata","Distesa","Indeterminata"];
const affidabile = p => p && p[2] >= 0.5;
const distanza = (a,b) => Math.hypot(a[0]-b[0],a[1]-b[1]);

// Regole sperimentali sulla proiezione 2D. I punti seguono l'ordine COCO.
function lato(spalla, anca, ginocchio, piede) {
    if (![spalla,anca,ginocchio,piede].every(affidabile)) return null;
    const busto = distanza(spalla,anca);
    const coscia = distanza(anca,ginocchio);
    const gamba = distanza(ginocchio,piede);
    if (busto < 12 || Math.min(coscia,gamba) < 0.2*busto) return null;
    const verticale = (anca[1]-spalla[1])/busto;
    const dislivello = (piede[1]-anca[1])/busto;
    const apertura = (coscia**2 + gamba**2 - distanza(anca,piede)**2)/(2*coscia*gamba);
    const angolo = Math.acos(Math.max(-1,Math.min(1,apertura)))*180/Math.PI;
    if (Math.abs(verticale) < 0.4 && Math.abs(dislivello) < 0.65 &&
        Math.abs(piede[0]-spalla[0]) > 1.45*busto) return "Distesa";
    if (verticale < 0.55 || dislivello < 0.15) return null;
    if (angolo >= 145 && dislivello >= 0.95 && ginocchio[1] > anca[1]) return "In piedi";
    if (angolo <= 85 && dislivello < 0.68 && ginocchio[1] <= anca[1]+0.18*busto)
        return "Accovacciata";
    if (angolo >= 65 && angolo <= 125 && Math.abs(ginocchio[1]-anca[1]) < 0.38*coscia &&
        piede[1]-ginocchio[1] > 0.6*gamba && dislivello >= 0.68) return "Seduta";
    return null;
}

function classifica(points) {
    if (!points) return "Indeterminata";
    const sides = [0,1].map(i => lato(points[5+i],points[11+i],points[13+i],points[15+i]));
    const votes = new Set(sides.filter(Boolean));
    return votes.size === 1 ? [...votes][0] : "Indeterminata";
}

function associaPose(session) {
    if (!session.poses) return;
    session.frames.forEach(([,boxes],i) => {
        const candidates = [];
        for (const box of boxes) {
            if ((box[5] ?? "person") !== "person") continue;
            box[6] = "Indeterminata";
            for (const [bounds, points] of session.poses[i]) {
                const score = poseIoU(box,[0,...bounds]);
                if (score >= 0.30) candidates.push({box,points,score});
            }
        }
        const used = new Set();
        for (const {box,points} of candidates.sort((a,b) => b.score-a.score)) {
            if (box[7] || used.has(points)) continue;
            used.add(points);
            box[6] = classifica(points);
            box[7] = points;
        }
    });
}

// I campioni sono già alla frequenza richiesta. Non riusare i punti articolari
// quando cambia il fotogramma, né trasferire la stessa posa a due persone.
function campionaPose(samples, threshold, full, selected, counts) {
    let previous = [], remaining = 0;
    return samples.map(([ms, boxes]) => {
        const person = b => (b[5] ?? "person") === "person";
        const people = boxes.filter(b => person(b) && b[0] >= threshold*100);
        const fresh = full || remaining === 0;
        remaining = !people.length ? 0 : fresh ? 2 : remaining-1;
        const current = people.map(b => [...b.slice(0,6),fresh ? b[6] : "Indeterminata",
                                        fresh ? b[7] : null, fresh ? ms : null]);
        if (fresh) {
            for (const label of new Set(current.map(b => b[6])))
                counts.set(label, (counts.get(label) || 0)+1);
        } else {
            const pairs = [];
            for (const box of current) for (const prev of previous) {
                const score = poseIoU(box, prev);
                if (score >= 0.30) pairs.push({box,prev,score});
            }
            const used = new Set();
            for (const {box,prev} of pairs.sort((a,b) => b.score-a.score)) {
                if (used.has(box) || used.has(prev)) continue;
                box[6] = prev[6];
                box[8] = prev[8];
                used.add(box);
                used.add(prev);
            }
        }
        previous = current;
        return [ms, [...boxes.filter(b => !person(b)), ...current.filter(b => selected.has(b[6]))]];
    });
}

const poseScelte = new Set(posture);
function creaPosture(update) {
    for (const name of posture) {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.value = name;
        input.checked = true;
        input.onchange = () => {
            if (input.checked) poseScelte.add(name);
            else poseScelte.delete(name);
            update();
        };
        const label = document.createElement("label");
        label.append(input, name, document.createElement("small"));
        $("postures").append(label);
    }
    $("poseOn").onchange = () => {
        $("poseFull").checked = false;
        update();
    };
    $("poseFull").onchange = update;
}

function aggiornaPosture(session, counts) {
    const active = scelte.has("person") && !!session.poses;
    $("poseOn").disabled = !active;
    $("poseOptions").hidden = !active || !$("poseOn").checked;
    $("poseNote").hidden = active;
    $("poseNote").textContent = !session.poses ? "Pose assenti. Esegui analisi_pose.py e prepara_interfaccia.py." : "Seleziona Persona nel menu delle classi.";
    $("poseCadence").textContent = $("poseFull").checked
        ? "Simulazione con una stima per campione."
        : "Prima presenza e poi ogni 3 campioni. Tra le stime resta la postura precedente con la sua età.";
    for (const input of document.querySelectorAll("#postures input"))
        input.nextElementSibling.textContent = counts.get(input.value) || 0;
}

function disegnaPose(ctx, points) {
    if (!points) return;
    ctx.save();
    ctx.setLineDash([]);
    ctx.strokeStyle = "#59e5ff";
    ctx.lineWidth = 2;
    for (const [a,b] of [[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16]]) {
        if (!affidabile(points[a]) || !affidabile(points[b])) continue;
        ctx.beginPath();
        ctx.moveTo(points[a][0],points[a][1]);
        ctx.lineTo(points[b][0],points[b][1]);
        ctx.stroke();
    }
    ctx.fillStyle = "#fff";
    ctx.strokeStyle = "#0e576a";
    ctx.lineWidth = 1;
    for (const [x,y,c] of points.slice(5)) {
        if (c < 0.5) continue;
        ctx.beginPath();
        ctx.arc(x,y,3,0,Math.PI*2);
        ctx.fill();
        ctx.stroke();
    }
    ctx.restore();
}

if (typeof module !== "undefined") module.exports = {classifica,associaPose,campionaPose};
