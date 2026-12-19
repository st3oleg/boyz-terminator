"use strict";

function leggiRegistro(text) {
  const rows = [];
  let last = 0, times = [], errors = 0;
  for (const line of text.trim().split(/\r?\n/)) {
    if (!line.trim()) continue;
    const r = JSON.parse(line);
    if (r.event === "immagine") {
      if (!Number.isFinite(r.inference_ms) || r.inference_ms < 0) throw Error();
      times.push(r.inference_ms);
    } else if (r.event === "sconosciuto") errors++;
    else if (r.event === "risorse") {
      const dt = r.seconds-last;
      if (!(dt>0) || !["seconds","cpu_system","cpu_process","cpu_process_total_pct",
            "ram_total_mib","ram_used_mib","rss_mib"].every(k=>Number.isFinite(r[k]) && r[k]>=0)
          || !r.ram_total_mib || !r.cpu_process_total_pct ||
          (r.temp_c!=null && !Number.isFinite(r.temp_c))) throw Error();
      rows.push({...r, errors, fps:times.length/dt,
        latency_ms:times.length ? times.reduce((a,b)=>a+b)/times.length : null});
      times = [];
      errors = 0;
      last = r.seconds;
    }
  }
  if (!rows.length) throw Error();
  return rows;
}

function creaMonitor(jump) {
  const el = id=>document.getElementById(id);
  const select = el("source"), slider = el("moment");
  const fmt = (v, digits=1)=>Number.isFinite(v) ?
    v.toLocaleString("it-IT",{maximumFractionDigits:digits}) : "—";
  const sets = new Map(), charts = [];
  let data, index;
  const specs = [
    ["cpu_system","CPU sistema","#66e8ba",v=>fmt(v)+"% / 100%",
      r=>"Processo "+fmt(r.cpu_process/100,2)+" / "+fmt(r.cpu_process_total_pct/100)+" core"],
    ["ram_used_mib","RAM sistema","#7cbdff",(v,r)=>fmt(v)+" / "+fmt(r.ram_total_mib)+" MiB",
      r=>"Processo "+fmt(r.rss_mib)+" MiB"],
    ["temp_c","Temperatura CPU","#ffc071",v=>fmt(v)+" °C"],
    ["fps","FPS effettivi","#c6a3ff",v=>fmt(v,2)+" FPS"],
    ["latency_ms","Latenza media","#ff9da1",v=>fmt(v,2)+" ms"]
  ];
  function add(id,name,rows,note) {
    if (!rows?.length) return;
    if (!sets.has(id)) select.add(new Option(name,id));
    sets.set(id,{rows,note});
  }
  for (const [name,rows] of Object.entries(window.provePi || {})) {
    add(name,"Pi 4 · "+(name.startsWith("Filare")?"Filare 1":"Persona")+" · 16 dic",rows,
      "Benchmark Raspberry Pi 4 del 16 dicembre · 120 immagini, Pose spenta. Tempo medio per immagine stimato dalla durata di ogni intervallo, lettura inclusa. Grafici indipendenti dal video.");
  }
  function show(i) {
    if (!data || i===index) return;
    index=i;
    slider.value=i;
    const r=data.rows[i];
    el("interval").textContent="Elaborazione da "+fmt(data.rows[i-1]?.seconds??0,2)+" a "+fmt(r.seconds,2)+" s"+
      (r.end ? " · campioni video "+((data.rows[i-1]?.end??0)+1)+"–"+r.end : "")+
      (select.value==="log" ? " · immagini inutilizzabili "+r.errors : "");
    for (const {key,value,sub,b,span,line,pos,lo,hi} of charts) {
      const v=r[key];
      b.textContent=Number.isFinite(v)?value(v,r):"—";
      span.textContent=!Number.isFinite(v)?"Dato non disponibile":sub?sub(r):
        "Min "+fmt(lo,2)+" · max "+fmt(hi,2);
      line.setAttribute("x1",pos(i));
      line.setAttribute("x2",pos(i));
    }
  }
  function choose(i) {
    show(i);
    if (select.value==="pc") jump(data.rows[i-1]?.end??0);
  }
  function render() {
    data=sets.get(select.value);
    index=-1;
    charts.length=0;
    el("charts").replaceChildren();
    if (!data) {el("method").textContent="Rigenera le misure con prepara_visione_live.py";return;}
    const rows=data.rows, duration=rows.at(-1).seconds;
    const pos=i=>2+196*rows[i].seconds/duration;
    el("method").textContent=data.note;
    slider.max=rows.length-1;
    el("duration").textContent=fmt(duration,2)+" s";
    for (const [key,label,color,value,sub] of specs) {
      const panel=document.createElement("article");
      const values=rows.map(r=>r[key]).filter(Number.isFinite);
      const lo=values.length?Math.min(...values):0,hi=values.length?Math.max(...values):0;
      const floor=key==="cpu_system"||key==="ram_used_mib"?0:Math.max(0,lo-(hi-lo)*.2-0.1);
      const top=key==="cpu_system"?100:key==="ram_used_mib"?rows[0].ram_total_mib:hi+(hi-lo)*.2+.1;
      const y=v=>84-76*(v-floor)/(top-floor);
      const title=select.value==="pc"||select.value==="log"?label:
        key==="latency_ms"?"Tempo per immagine":label;
      panel.innerHTML=`<div>${title}</div><b style="color:${color}"></b><span></span>
        <svg viewBox="0 0 200 92" preserveAspectRatio="none" aria-label="${title}">
        <path stroke="#284151" d="M0 8H200 M0 46H200 M0 84H200"/>
        <path fill="none" stroke="${color}" stroke-width="2"/>
        <line y1="0" y2="92" stroke="white" opacity=".8"/></svg>`;
      const svg=panel.querySelector("svg");
      let d="", connected=false;
      rows.forEach((r,i)=>{
        if (!Number.isFinite(r[key])) {connected=false;return;}
        d+=(connected?"L":"M")+(i?pos(i-1):2)+" "+y(r[key])+"H"+pos(i);
        connected=true;
      });
      svg.querySelectorAll("path")[1].setAttribute("d",d);
      svg.onclick=e=>{
        const rect=svg.getBoundingClientRect();
        const x=(e.clientX-rect.left)*200/rect.width;
        const i=rows.findIndex((r,i)=>pos(i)>=x);
        choose(i<0?rows.length-1:i);
      };
      charts.push({key,value,sub,b:panel.querySelector("b"),span:panel.querySelector("span"),
                   line:svg.querySelector("line"),pos,lo,hi});
      el("charts").append(panel);
    }
    show(select.value==="pc"?0:rows.length-1);
  }
  let current=0;
  function follow(sample) {
    current=sample;
    if (select.value==="pc" && data && !(sample<data.rows[index]?.end &&
        sample>=(data.rows[index-1]?.end??0))) {
      const i=data.rows.findIndex(r=>sample<r.end);
      if (i>=0) show(i);
    }
  }
  slider.oninput=()=>choose(Number(slider.value));
  select.onchange=()=>{render();follow(current);};
  el("logfile").onchange=async e=>{
    const file=e.target.files[0];
    if (!file) return;
    try {
      const rows=leggiRegistro(await file.text());
      add("log","Registro importato",rows,"Registro USB 1 · "+file.name+
        " · FPS sulle immagini elaborate e latenza media YOLO. Grafici indipendenti dal video.");
      select.value="log";
      render();
      el("logerror").textContent="";
    } catch {
      el("logerror").textContent="Importazione fallita. Serve un registro JSONL di visione_live.py dalla fase 7.5.3 con intervalli completi.";
    }
    e.target.value="";
  };
  return {follow, video(clip) {
    add("pc","PC · video selezionato",clip.stats,
      "PC · misure durante la preparazione offline, senza attese. FPS di elaborazione su gruppi di massimo 10 immagini, latenza media YOLO. Il video resta analizzato a 5 campioni/s. Seleziona un intervallo per rivederlo.");
    if (sets.has("pc")) select.value="pc";
    render();
  }};
}
