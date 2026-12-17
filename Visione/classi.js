"use strict";

// Le chiavi corrispondono ai nomi di classe dei pesi YOLO11n.
const gruppi = {
    Persone: {person:"Persona"},
    Animali: {dog:"Cane", cat:"Gatto", bird:"Uccello", sheep:"Pecora"},
    Veicoli: {car:"Auto", bicycle:"Bicicletta", motorcycle:"Moto", truck:"Camion", bus:"Autobus"}
};
const nomi = Object.assign({}, ...Object.values(gruppi));
const scelte = new Set(["person"]);
const classe = box => box[5] ?? "person";

function creaClassi(update) {
    for (const [title, options] of Object.entries(gruppi)) {
        const panel = document.createElement("details");
        panel.open = title === "Persone" || title === "Animali";
        const summary = document.createElement("summary");
        summary.textContent = title;
        const grid = document.createElement("div");
        grid.className = "options";
        for (const [key, name] of Object.entries(options)) {
            const label = document.createElement("label");
            const input = document.createElement("input");
            input.type = "checkbox";
            input.value = key;
            input.checked = scelte.has(key);
            input.onchange = () => {
                if (input.checked) scelte.add(key);
                else scelte.delete(key);
                update();
            };
            label.append(input, name, document.createElement("small"));
            grid.append(label);
        }
        panel.append(summary, grid);
        if (options.person) panel.append(document.getElementById("posePanel"));
        document.getElementById("classes").append(panel);
    }
    document.getElementById("resetClasses").onclick = () => {
        scelte.clear();
        scelte.add("person");
        update();
    };
}

function aggiornaClassi(session, soglia) {
    const counts = new Map();
    for (const [,boxes] of session.frames) {
        const seen = new Set(boxes.filter(b => b[0] >= soglia*100).map(classe));
        for (const key of seen) counts.set(key, (counts.get(key) || 0)+1);
    }
    for (const input of document.querySelectorAll("#classes details > .options input")) {
        const key = input.value;
        const reason = !session.multi && key !== "person" ? "Dati assenti" : "";
        input.disabled = Boolean(reason);
        input.checked = scelte.has(key) && !input.disabled;
        input.nextElementSibling.textContent = reason || String(counts.get(key) || 0);
    }
    document.getElementById("selection").textContent = [...scelte]
        .filter(key => session.multi || key === "person")
        .map(key => nomi[key]).join(" · ") || "Nessuna classe selezionata";
}

function simulaSessione(session, fps, threshold, minimum, classes = scelte, poses = poseScelte,
                        enabled = $("poseOn").checked, full = $("poseFull").checked) {
    const active = enabled && session.poses && classes.has("person");
    const counts = new Map();
    const frames = session.frames.map(([ms, boxes]) => [ms, boxes.filter(b => classes.has(classe(b)))]);
    const prepare = samples => campionaPose(samples, threshold, full, poses, counts);
    const run = simula(frames, fps, threshold, minimum, active ? prepare : null);
    run.poseCounts = counts;
    return run;
}
