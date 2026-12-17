"use strict";

const profili = (() => {
    const key = "terminator.visione.profili.v1";
    const flags = ["pending","tracking","poseOn","poseFull","skeleton","show"];
    const numeric = ["threshold","minimum","fps","hold"];
    const saved = new Map();
    const defaults = "Predefinita", current = "Filtri attuali";
    let initial, writable = true;

    function read() {
        const p = {classes:[...scelte], poses:[...poseScelte]};
        for (const id of flags) p[id] = $(id).checked;
        for (const id of numeric) p[id] = Number($(id).value);
        return p;
    }

    function valid(name,p) {
        const list = (a,allowed) => Array.isArray(a) && new Set(a).size === a.length &&
            a.every(v => allowed.includes(v));
        return typeof name === "string" && name.trim() === name && name.length > 0 &&
            name.length <= 60 && ![defaults,current].includes(name) && p &&
            flags.every(id => typeof p[id] === "boolean") &&
            list(p.classes,Object.keys(nomi)) && list(p.poses,posture) &&
            Number.isInteger(p.threshold) && p.threshold >= 30 && p.threshold <= 100 &&
            Number.isInteger(p.minimum) && p.minimum >= 1 && p.minimum <= 10 &&
            Number.isFinite(p.hold) && p.hold >= 0 && p.hold <= 5 && Number.isInteger(p.hold*10) &&
            [0,1,2,5,10,15,30].includes(p.fps);
    }

    function parse(json) {
        const obj = JSON.parse(json);
        if (obj.version !== 1 || !Array.isArray(obj.profiles)) throw Error();
        const entries = new Map();
        for (const entry of obj.profiles) {
            // I profili precedenti usavano Pose su ogni immagine.
            if (entry?.[1] && typeof entry[1] === "object" && !("poseFull" in entry[1]))
                entry[1].poseFull = entry[1].poseOn === true;
            if (!Array.isArray(entry) || !valid(...entry) || entries.has(entry[0])) throw Error();
            entries.set(entry[0],entry[1]);
        }
        return entries;
    }

    const serialize = () => JSON.stringify({version:1,profiles:[...saved]},null,2);
    function message(text) {
        $("profileMessage").textContent = text + (writable ? "" :
            " Salvataggio locale indisponibile. Esporta i profili prima di chiudere.");
    }

    function options(selected) {
        const names = [defaults,...saved.keys()];
        for (const id of ["savedProfile","profileA","profileB"]) {
            const menu = $(id), old = menu.value;
            const choices = id === "savedProfile" ? names : [current,...names];
            menu.replaceChildren(...choices.map(name => new Option(name,name)));
            menu.value = choices.includes(old) ? old : choices[0];
        }
        $("savedProfile").value = selected;
        $("deleteProfile").disabled = selected === defaults;
        $("exportProfiles").disabled = !saved.size;
        $("profileCount").textContent = saved.size + (saved.size === 1 ? " salvata" : " salvate");
    }

    function persist(selected,text) {
        if (writable) {
            try { localStorage.setItem(key,serialize()); }
            catch { writable = false; }
        }
        options(selected);
        $("profileB").value = selected;
        message(text);
        aggiorna();
    }

    function resolve(name) {
        if (name === current) return read();
        return name === defaults ? initial : saved.get(name);
    }

    function loadProfile() {
        const name = $("savedProfile").value, p = resolve(name);
        for (const id of flags) $(id).checked = p[id];
        for (const id of numeric) $(id).value = p[id];
        scelte.clear();
        p.classes.forEach(k => scelte.add(k));
        poseScelte.clear();
        p.poses.forEach(k => poseScelte.add(k));
        for (const box of document.querySelectorAll("#postures input"))
            box.checked = poseScelte.has(box.value);
        filter();
        message("Caricata “" + name + "”.");
    }

    function save() {
        const name = $("profileName").value.trim();
        const p = read();
        if (!valid(name,p)) return message("Scegli un nome diverso da Predefinita e Filtri attuali.");
        if (saved.has(name) && !confirm("Sostituire la configurazione “"+name+"”?")) return;
        saved.set(name,p);
        persist(name,"Salvata “"+name+"”.");
        $("profileName").value = "";
    }

    function exportFile() {
        const url = URL.createObjectURL(new Blob([serialize()],{type:"application/json"}));
        const link = document.createElement("a");
        link.href = url;
        link.download = "Terminator-filtri.json";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url),2000);
    }

    async function importFile() {
        const input = $("profileFile"), file = input.files[0];
        if (!file) return;
        input.value = "";
        try {
            if (file.size > 2000000) throw Error();
            const profiles = parse(await file.text());
            let selected, count = 0;
            for (const [name,p] of profiles) {
                if (saved.has(name)) continue;
                saved.set(name,p);
                selected = name;
                count++;
            }
            if (!count) return message("Nessuna nuova configurazione da importare.");
            persist(selected,"Profili importati: "+count+". I nomi già presenti sono stati ignorati.");
        } catch { message("File non valido. Scegli un JSON esportato da Visione (massimo 2 MB)."); }
    }

    function stats(p) {
        const run = simulaSessione(data,p.fps,p.threshold,p.minimum,new Set(p.classes),
                                   new Set(p.poses),p.poseOn,p.poseFull);
        const tracks = p.tracking ? traccia(data.frames,run,Math.round(p.hold*1000)) : null;
        const recovered = tracks?.snapshots.reduce((n,s) =>
            n + (s.observed?.filter(item => item.recovered).length ?? 0),0);
        const yn = flag => flag ? "Sì" : "No";
        return {
            "Campioni con conferma": number(run.total)+" / "+number(run.indices.length),
            "Quota confermata": fractionText(run.total/run.indices.length),
            "Solo provvisori": number(run.pending),
            "Prima conferma": run.first === null ? "—" : number(run.first)+" ms",
            "Campioni con perdita": tracks ? number(tracks.losses.length) : "—",
            "ID recuperati (eventi)": tracks ? number(recovered) : "—",
            "Confidenza minima": p.threshold+"%",
            "Campioni consecutivi": p.minimum,
            "FPS": p.fps || "Tutti",
            "Tracking e memoria": p.tracking ? p.hold.toLocaleString("it-IT")+" s" : "Disattivato",
            "Classi": p.classes.map(k=>nomi[k]).join(", ") || "Nessuna",
            "YOLO Pose": !p.poseOn ? "Spento" : p.poseFull ? "Ogni campione" : "Ogni 3 campioni",
            "Posture": !p.poseOn ? "Disattivate" : p.poses.join(", ") || "Nessuna",
            "Articolazioni": yn(p.skeleton),
            "Riquadri": yn(p.show),
            "Mostra provvisori": yn(p.pending)
        };
    }

    function aggiorna() {
        if (!$("profiles").open || !$("compareProfiles").open || !data) return;
        const a = stats(resolve($("profileA").value)), b = stats(resolve($("profileB").value));
        $("compareNote").textContent = "Registrazione · "+data.nome+
            (!data.poses ? " · Dati postura assenti" : "") + (!data.multi ? " · Solo persone" : "");
        const table = $("profileRows");
        table.replaceChildren();
        for (const title of Object.keys(a)) {
            const row = table.insertRow();
            if (a[title] !== b[title]) row.className = "difference";
            const th = document.createElement("th");
            th.scope = "row";
            th.textContent = title;
            row.append(th);
            row.insertCell().textContent = a[title];
            row.insertCell().textContent = b[title];
        }
    }

    function init() {
        initial = read();
        try {
            const json = localStorage.getItem(key);
            if (json) for (const [name,p] of parse(json)) saved.set(name,p);
        } catch { writable = false; }
        options(defaults);
        $("profileB").value = defaults;
        message("I profili restano in questo browser. Esporta il JSON per conservarne una copia.");
        $("saveProfile").onclick = save;
        $("profileName").onkeydown = e => { if (e.key === "Enter") save(); };
        $("loadProfile").onclick = loadProfile;
        $("savedProfile").onchange = e => $("deleteProfile").disabled = e.target.value === defaults;
        $("deleteProfile").onclick = () => {
            const name = $("savedProfile").value;
            if (!saved.has(name) || !confirm("Eliminare “"+name+"”?")) return;
            saved.delete(name);
            persist(defaults,"Configurazione eliminata.");
        };
        $("exportProfiles").onclick = exportFile;
        $("importProfiles").onclick = () => $("profileFile").click();
        $("profileFile").onchange = importFile;
        $("profileA").onchange = $("profileB").onchange = aggiorna;
        $("profiles").ontoggle = $("compareProfiles").ontoggle = aggiorna;
    }
    return {init,aggiorna};
})();
