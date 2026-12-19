"use strict";
const $ = id => document.getElementById(id);
const video = $("video"), seek = $("seek"), threshold = $("threshold");
const sessions = window.sessioni || [];
let data, index = 0, hits = [], frameRequest;
const number = n => n.toLocaleString("it-IT");
const percent = score => (score/100).toLocaleString("it-IT",{maximumFractionDigits:2})+"%";
const time = ms => new Date(ms).toISOString().slice(14,22);
let results = [], source = [], tracking = null;

function drawMemory(ctx, ms) {
    const list = $("memoryList");
    list.replaceChildren();
    if (!tracking) return;
    const state = tracking.snapshots[index];
    $("loss").disabled = !(tracking.losses.at(-1) > index);
    for (const t of state.missing) {
        const [,x,y,u,v,key="person"] = t.box;
        const age = ms - t.ms;
        const label = nomi[key] + " #" + t.id + " · Ultima conferma " + age + " ms fa";
        const row = document.createElement("div");
        row.className = "memory";
        row.textContent = label;
        list.append(row);
        if (!$("show").checked) continue;
        ctx.strokeStyle = ctx.fillStyle = "#ffae65";
        ctx.lineWidth = 2;
        ctx.setLineDash([9,5]);
        ctx.strokeRect(x,y,u-x,v-y);
        const w = Math.ceil(ctx.measureText(label).width)+14;
        const left = Math.min(x,ctx.canvas.width-w), top = Math.min(v,ctx.canvas.height-23);
        ctx.fillRect(left,top,w,23);
        ctx.fillStyle = "#10171b";
        ctx.fillText(label,left+7,top+16);
    }
    if (state.expired) {
        const t = state.lastExpired;
        const row = document.createElement("div");
        row.className = "expired";
        row.textContent = "Tracce scadute: " + state.expired + ". Ultima: " +
            nomi[t.box[5] ?? "person"] + " #" + t.id + " · posizione incerta";
        list.append(row);
    }
}
const colors = getComputedStyle(document.documentElement);
const confirmedColor = colors.getPropertyValue("--confirmed").trim();
const provisionalColor = colors.getPropertyValue("--provisional").trim();

function draw(i) {
    index = Math.min(data.frames.length-1, Math.max(0,i));
    telemetro.draw(index);
    const frame = data.frames[index], sampleIndex = source[index];
    const items = results[sampleIndex];
    const boxes = items.filter(item => item.confirmed || $("pending").checked);
    const age = frame[0] - data.frames[sampleIndex][0];
    const held = sampleIndex !== index;
    $("current").textContent = held ? "Ultimo campione" : "Fotogramma attuale";
    $("sample").textContent = held ? "Fotogramma " + number(sampleIndex+1) + " · " + age + " ms fa" : "";
    seek.value = index;
    $("time").textContent = time(frame[0]) + " / " + time(data.frames.at(-1)[0]);
    $("frame").textContent = "Fotogramma " + number(index+1);
    $("count").textContent = boxes.length;
    $("list").replaceChildren();
    if (!boxes.length) $("list").textContent = items.length
        ? "Rilevamenti provvisori nascosti" : "Nessun rilevamento sopra soglia";
    const canvas = $("boxes"), ctx = canvas.getContext("2d");
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.font = "bold 14px Segoe UI";
    drawMemory(ctx, frame[0]);
    boxes.forEach(({box: [score,x,y,right,bottom,key="person",pose,points,poseTime], run, confirmed, id, recovered}) => {
        const showPose = $("poseOn").checked && pose;
        const stale = poseTime != null && poseTime < frame[0] ? " (" + (frame[0]-poseTime) + " ms fa)" : "";
        const name = nomi[key] + (id ? " #" + id : "") + (showPose ? " · " + pose + stale : "");
        const status = recovered ? "Ritrovato" : confirmed ? "Confermato" : "Provvisorio " + run + "/" + $("minimum").value;
        const color = confirmed ? confirmedColor : provisionalColor;
        const row = document.createElement("div");
        row.className = "row";
        row.classList.add(confirmed ? "confirmed" : "provisional");
        const value = document.createElement("b");
        value.textContent = percent(score);
        row.append(name + " · " + status, value);
        $("list").append(row);
        if (!$("show").checked) return;
        if (showPose && $("skeleton").checked) disegnaPose(ctx, points);
        const label = name + " · " + status + "  " + percent(score) + (held ? " · " + age + " ms fa" : "");
        const w = Math.ceil(ctx.measureText(label).width)+14;
        const left = Math.min(x,canvas.width-w), top = Math.max(0,y-23);
        ctx.strokeStyle = ctx.fillStyle = color;
        ctx.setLineDash(confirmed ? [] : [6, 3]);
        ctx.lineWidth = 2;
        ctx.strokeRect(x,y,right-x,bottom-y);
        ctx.fillRect(left,top,w,23);
        ctx.fillStyle="#10171b";
        ctx.fillText(label,left+7,top+16);
    });
    $("back").disabled = !(hits[0] < index);
    $("forward").disabled = !(hits.at(-1) > index);
    $("prev").disabled = index === 0;
    $("next").disabled = index === data.frames.length-1;
}

const fractionText = value => value.toLocaleString("it-IT", {style:"percent", maximumFractionDigits:2});

function compareRates() {
    const simulate = (session, fps) => simulaSessione(session, Number(fps), threshold.valueAsNumber, Number($("minimum").value));
    if (!$("rates").open) return simulate(data, $("fps").value);

    const head = $("head"), body = $("comparison");
    head.replaceChildren();
    body.replaceChildren();
    const header = head.insertRow();
    for (const caption of ["FPS", ...sessions.map(s => s.nome.replace(/_\d{10}$/, ""))]) {
        const th = document.createElement("th");
        th.textContent = caption;
        header.append(th);
    }
    let selected;
    for (const option of $("fps").options) {
        const row = body.insertRow();
        row.classList.toggle("selected", option.selected);
        const button = document.createElement("button");
        button.textContent = option.text;
        button.setAttribute("aria-pressed", String(option.selected));
        button.onclick = () => {
            $("fps").value = option.value;
            filter();
            $("comparison").querySelector(".selected button").focus({preventScroll:true});
        };
        row.insertCell().append(button);
        for (const session of sessions) {
            const run = simulate(session, option.value);
            if (option.selected && session === data) selected = run;
            const cell = row.insertCell();
            const size = run.indices.length;
            cell.textContent = number(run.total) + " / " + number(size);
            const share = document.createElement("span");
            share.textContent = fractionText(run.total / size);
            cell.append(share);
            const first = document.createElement("small");
            first.textContent = run.first === null ? "—" : number(run.first) + " ms";
            cell.append(first);
        }
    }
    return selected;
}

function filter() {
    const canvas = $("events"), ctx = canvas.getContext("2d");
    ctx.clearRect(0,0,canvas.width,canvas.height);
    aggiornaClassi(data, threshold.valueAsNumber);

    $("rateLabel").textContent = $("fps").value === "0" ? "Tutti" : $("fps").value + " FPS";
    const run = compareRates();
    aggiornaPosture(data, run.poseCounts);
    const {indices, total, pending} = run;
    const hold = $("hold").valueAsNumber;
    $("holdValue").textContent = hold.toLocaleString("it-IT", {minimumFractionDigits:1}) + " s";
    $("trackOptions").disabled = !$("tracking").checked;
    tracking = $("tracking").checked ? traccia(data.frames, run, Math.round(hold*1000)) : null;
    $("loss").hidden = !tracking;
    results = [];
    source = [];
    hits = [];
    indices.forEach((i,j) => {
        const items = tracking ? tracking.snapshots[i].observed : run.results[j];
        results[i] = items;
        for (let k=i; k < (indices[j+1] ?? data.frames.length); k++) source[k] = i;
        if (!items.length) return;
        const confirmed = items.some(item => item.confirmed);
        if (!confirmed && !$("pending").checked) return;
        hits.push(i);
        ctx.fillStyle = confirmed ? confirmedColor : provisionalColor;
        ctx.fillRect(i*(canvas.width-4)/Math.max(1,data.frames.length-1),confirmed ? 17 : 0,4,16);
    });
    $("pendingTotal").textContent = number(pending);
    $("percent").textContent = threshold.value+"%";
    for (const b of document.querySelectorAll(".presets button"))
        b.classList.toggle("active", b.textContent === $("percent").textContent);
    $("total").textContent = number(total);
    $("of").textContent = "su " + number(indices.length);
    const fraction = total / indices.length;
    $("ratio").textContent = fractionText(fraction);
    $("fill").style.width = fraction*100+"%";
    draw(index);
    profili.aggiorna();
}

function jump(i) {
    video.pause();
    if (i === undefined || i < 0 || i >= data.frames.length) return;
    video.currentTime = (i + 0.25)/data.fps;
    draw(i);
}
function tick(_, metadata) {
    if (video.paused) return;
    if (!video.seeking) draw(Math.round(metadata.mediaTime*data.fps));
    frameRequest = video.requestVideoFrameCallback(tick);
}
function toggle() {
    if (!video.paused) return video.pause();
    if (index === data.frames.length-1) jump(0);
    video.play().catch(e => { if (e.name !== "AbortError") error("Riproduzione non disponibile."); });
}
function error(msg) {
    $("errore").textContent = msg;
    $("errore").hidden = false;
}
function setSpeed() {
    // Allinea la durata di riproduzione all'intervallo temporale del CSV.
    const ms = data.frames.at(-1)[0] - data.frames[0][0];
    const factor = ms > 0 ? (data.frames.length-1)*1000/(data.fps*ms) : 1;
    video.playbackRate = Number($("speed").value) * factor;
}
function load() {
    video.pause();
    data = sessions[$("sessione").selectedIndex];
    index = 0;
    telemetro.load(data);
    $("errore").hidden = true;
    seek.max = data.frames.length-1;
    video.src = "risultati/"+encodeURIComponent(data.nome)+"/anteprima.mp4";
    filter();
}
function init() {
    if (!sessions.length || !video.requestVideoFrameCallback) {
        document.querySelector(".intro label").style.display = "none";
        document.querySelector(".grid").style.display = "none";
        return error(!sessions.length ? "Anteprime assenti. Esegui prepara_interfaccia.py nella cartella Visione." : "Apri questa pagina in Chrome o Edge aggiornato.");
    }
    sessions.forEach(s => $("sessione").add(new Option(s.nome)));
    $("sessione").onchange = load;
    video.onerror = () => error("Anteprima non leggibile. Esegui di nuovo prepara_interfaccia.py.");
    video.onloadedmetadata = () => {
        $("boxes").width = video.videoWidth;
        $("boxes").height = video.videoHeight;
        video.parentElement.style.aspectRatio = video.videoWidth+"/"+video.videoHeight;
        setSpeed();
        draw(index);
    };
    video.onplay = () => {
        $("play").textContent = "Ⅱ";
        $("play").setAttribute("aria-label","Pausa");
        frameRequest = video.requestVideoFrameCallback(tick);
    };
    video.onpause = () => {
        video.cancelVideoFrameCallback(frameRequest);
        $("play").textContent = "▶";
        $("play").setAttribute("aria-label","Riproduci");
    };
    video.onended = () => draw(data.frames.length-1);
    $("play").onclick = video.onclick = toggle;
    $("speed").onchange = setSpeed;
    $("prev").onclick = () => jump(index-1);
    $("next").onclick = () => jump(index+1);
    $("back").onclick = () => jump(hits.findLast(i => i<index));
    $("forward").onclick = () => jump(hits.find(i => i>index));
    $("show").onchange = () => draw(index);
    seek.oninput = () => jump(seek.valueAsNumber);
    threshold.oninput = filter;
    $("minimum").onchange = filter;
    creaClassi(filter);
    $("tracking").onchange = filter;
    $("hold").oninput = filter;
    $("skeleton").onchange = () => draw(index);
    sessions.forEach(associaPose);
    creaPosture(filter);
    $("loss").onclick = () => jump(tracking.losses.find(i => i > index));
    $("rates").ontoggle = filter;
    $("fps").onchange = filter;
    $("pending").onchange = filter;
    document.querySelectorAll(".presets button").forEach(b => b.onclick = () => {
        threshold.value = parseInt(b.textContent,10);
        filter();
    });
    document.onkeydown = e => {
        if (e.code === 'Space' && e.repeat) return;
        if (e.target.matches("input,select,summary,button") || e.altKey || e.ctrlKey || e.metaKey) return;
        if (e.code === "Space") toggle();
        else if (e.key==="ArrowLeft") jump(index-1);
        else if (e.key==="ArrowRight") jump(index+1);
        else return;
        e.preventDefault();
    };
    profili.init();
    load();
}
init();
