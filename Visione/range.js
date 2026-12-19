"use strict";
const telemetro = (() => {
    const el = id => document.getElementById(id);
    const panel = el("rangePanel"), canvas = el("rangeMap"), ctx = canvas.getContext("2d");
    const scale = el("rangeScale"), next = el("rangeNext"), status = el("rangeStatus");
    const value = el("rangeValue");
    let samples, frame = 0, points = [], selected, generation = 0, following = -1;
    const fmt = n => n.toFixed(2).replace(".", ",");
    const limit = 125; // ms prima del PTS, nessuna misura futura
    function load(session) {
        const version = ++generation;
        samples = selected = null;
        points = [];
        frame = 0;
        next.disabled = true;
        ctx.clearRect(0,0,800,410);
        value.textContent = "";
        status.textContent = session.lidar ? "Lettura pacchetti…" : "Dati LiDAR assenti. Verifica gli allegati e rigenera le anteprime.";
        if (!session.lidar) return;
        const script = document.createElement("script");
        script.src = "risultati/"+encodeURIComponent(session.nome)+"/telemetro.js";
        script.onload = () => {
            script.remove();
            const payload = window.datiTelemetro;
            delete window.datiTelemetro;
            if (version !== generation) return;
            if (payload?.times.length !== session.frames.length) {
                status.textContent = "Tempi LiDAR non allineati.";
                return;
            }
            samples = payload;
            draw(frame);
        };
        script.onerror = () => {
            script.remove();
            if (version === generation) status.textContent = "File LiDAR non leggibile.";
        };
        document.head.append(script);
    }
    function draw(i) {
        if (frame !== i) selected = null;
        frame = i;
        if (!samples || !panel.open) return;
        const {times,packets} = samples, t = times[i], max = Number(scale.value);
        const ratio = 372 / max;
        let lo=0, hi=packets.length;
        while (lo<hi) {
            const mid = (lo+hi)>>1;
            if (packets[mid][0]<=t) lo=mid+1;
            else hi=mid;
        }
        points = [];
        let received = false, returns = 0;
        for (let j=lo-1;j>=0 && t-packets[j][0]<=limit;j--) {
            const [stamp, hits] = packets[j];
            received = true;
            for (const [angle,d,c] of hits) {
                returns++;
                if (d>max*1000) continue;
                const rad = angle*Math.PI/180, r = d/1000;
                const side = r*Math.sin(rad), forward = r*Math.cos(rad);
                points.push({x:400+side*ratio,y:391-forward*ratio,side,forward,r,angle,c,age:t-stamp});
            }
        }
        following = -1;
        for (let j=lo;j<packets.length;j++) {
            const [stamp,hits] = packets[j];
            if (!hits.some(([,d])=>d<=max*1000)) continue;
            const candidate = times.findIndex((ms,k)=>k>i && ms>=stamp);
            if (candidate<0) break;
            if (times[candidate]-stamp<=limit) { following=candidate; break; }
        }
        next.disabled = following<0;
        ctx.clearRect(0,0,800,410);
        ctx.strokeStyle="#34505c";ctx.fillStyle="#aab8bf";ctx.font="16px Segoe UI";
        for(let m=max<=5?1: max/5;m<=max;m+=max<=5?1:max/5) {
            ctx.beginPath();ctx.arc(400,391,m*ratio,Math.PI,2*Math.PI);ctx.stroke();
            ctx.fillText(m+" m",409,391-m*ratio+6);
        }
        ctx.fillText("SX",12,400);ctx.fillText("DX",760,400);
        ctx.beginPath();ctx.moveTo(400,391);ctx.lineTo(400,12);ctx.stroke();
        ctx.fillStyle="#fff";ctx.fillRect(394,385,12,12);
        ctx.fillStyle="#72e4f4";
        for (const p of points) {ctx.beginPath();ctx.arc(p.x,p.y,3.8,0,Math.PI*2);ctx.fill();}
        const state = !received ? "Pacchetti assenti" : !returns ? "Nessun ritorno anteriore"
            : !points.length ? "Ritorni fuori scala" : points.length+" punti visibili";
        status.textContent = state+" · finestra "+limit+" ms · PTS "+fmt(t/1000)+" s"+
            (samples.error ? " · Registrazione parziale" : "");
        value.textContent = "";
        if (selected) {
            const p=selected;
            ctx.strokeStyle="#b7ef72";ctx.lineWidth=2;ctx.beginPath();
            ctx.moveTo(400,391);ctx.lineTo(p.x,p.y);ctx.stroke();
            ctx.beginPath();ctx.arc(p.x,p.y,10,0,Math.PI*2);ctx.stroke();ctx.lineWidth=1;
            value.textContent = fmt(p.r)+" m dal LiDAR · "+fmt(p.forward)+" m avanti · "+
                fmt(Math.abs(p.side))+" m "+(p.side<0?"a sinistra":"a destra")+" · "+
                fmt(p.angle)+"° · "+p.age+" ms fa · confidenza sensore "+p.c;
        }
    }
    canvas.onclick = e => {
        el("video").pause();
        const rect=canvas.getBoundingClientRect();
        const x=(e.clientX-rect.left)*800/rect.width,y=(e.clientY-rect.top)*410/rect.height;
        let best=12*800/rect.width;
        selected=null;
        for(const p of points) {
            const d=Math.hypot(p.x-x,p.y-y);
            if(d<best){best=d;selected=p;}
        }
        draw(frame);
        if (!selected) value.textContent="Nessuna misura in questo punto.";
    };
    next.onclick=()=>{if(following>=0) jump(following);};
    scale.onchange=()=>{selected=null;draw(frame);};
    panel.ontoggle=()=>draw(frame);
    return {load,draw};
})();
