"use strict";
if (window.proveVisione?.length) avviaVisione(window.proveVisione);

function avviaVisione(clips) {
  const $ = id => document.getElementById(id);
  const video = $("film"), ctx = $("boxes").getContext("2d"), strip = $("strip").getContext("2d");
  const colors = {confermata:"#66e8ba", provvisoria:"#7cbdff", memoria:"#ffc071"};
  const labels = {confermata:"Conferma", provvisoria:"Rilevamento provvisorio", memoria:"Perdita"};
  const clock = t => String(Math.floor(t/60)).padStart(2,"0")+":"+
    (Math.round(t*100)%6000/100).toFixed(2).padStart(5,"0").replace(".",",");
  let clip, frame = 0, stride, raf;
  const monitor = creaMonitor(i => seek(i*stride));
  function box(track) {
    const {state,id,box:[x,y,r,b]} = track;
    if (!$("overlay").checked || (state==="memoria" && !$("memory").checked) ||
        (state==="provvisoria" && !$("pending").checked)) return;
    ctx.strokeStyle = ctx.fillStyle = colors[state];
    ctx.lineWidth = 3;
    ctx.setLineDash(state==="memoria" ? [9,5] : state==="provvisoria" ? [3,3] : []);
    ctx.strokeRect(x,y,r-x,b-y);
    const tag = (state==="memoria" ? "Memoria" : state==="provvisoria" ? "Possibile persona" : "Persona")+
      ($("ids").checked ? " #"+id : "");
    ctx.font = "bold 15px Segoe UI, sans-serif";
    const w = ctx.measureText(tag).width+14;
    const left = Math.max(0,Math.min(x-1,640-w)), top = Math.max(0,y-25);
    ctx.fillRect(left,top,w,24);
    ctx.fillStyle="#07161e";
    ctx.fillText(tag,left+7,top+17);
  }
  function draw() {
    frame = Math.min(clip.frames-1,Math.floor(video.currentTime*clip.fps+0.0001));
    const i = Math.floor(frame/stride), tracks = clip.samples[i];
    monitor.follow(i);
    $("seek").value = frame;
    $("clock").textContent = clock(frame/clip.fps)+" / "+clock(clip.frames/clip.fps);
    $("sample").textContent = "Campione "+(i+1)+" di "+clip.samples.length+" · "+clock(i/5);
    $("count").textContent = tracks.filter(t=>t.state==="confermata").length;
    ctx.clearRect(0,0,640,480);
    $("list").replaceChildren();
    if (!tracks.length) $("list").textContent = "Nessun rilevamento nel campione";
    for (const t of tracks) {
      box(t);
      const row = document.createElement("div"), detail = document.createElement("span");
      row.textContent = "ID "+t.id;
      detail.textContent = t.state==="memoria" ? "In memoria · "+t.age_ms+" ms" :
        t.state==="confermata" ? "Confermata" : "Provvisoria";
      detail.style.color = colors[t.state];
      row.append(detail);
      $("list").append(row);
    }
  }
  function seek(target) {
    video.pause();
    video.currentTime = Math.max(0,Math.min(target,clip.frames-1))/clip.fps;
    draw();
  }
  function load() {
    video.pause();
    clip = clips[$("clip").selectedIndex];
    stride = clip.fps/5;
    monitor.video(clip);
    $("message").textContent = "";
    $("seek").max = clip.frames-1;
    video.src = "../risultati/visione_live/"+clip.key+".mp4";
    video.playbackRate = parseFloat($("speed").value);
    const events = {confermata:[],provvisoria:[],memoria:[]};
    strip.clearRect(0,0,strip.canvas.width,12);
    let confirmed = 0;
    clip.samples.forEach((tracks,i)=>{
      const state = ["confermata","memoria","provvisoria"].find(s=>tracks.some(t=>t.state===s));
      if (!state) return;
      if (state==="confermata") confirmed++;
      const width = strip.canvas.width*stride/clip.frames;
      strip.fillStyle = colors[state];
      strip.fillRect(i*width,0,Math.max(1,width),12);
      for (const t of tracks) {
        const previous = clip.samples[i-1]?.find(p=>p.id===t.id);
        if (previous?.state!==t.state && events[t.state].at(-1)!==i) events[t.state].push(i);
      }
    });
    $("summary").textContent = confirmed+" campioni con almeno una conferma su "+clip.samples.length+".";
    $("jump").replaceChildren();
    for (const [state, indices] of Object.entries(events)) {
      const btn = document.createElement("button"), count = document.createElement("span");
      btn.textContent = labels[state];
      btn.style.color = colors[state];
      count.textContent = indices.length;
      btn.append(count);
      btn.disabled = !indices.length;
      btn.onclick = () => seek((indices.find(i=>i*stride>frame) ?? indices[0])*stride);
      $("jump").append(btn);
    }
    draw();
  }
  function tick() {
    draw();
    if (!video.paused) raf = requestAnimationFrame(tick);
  }
  video.onplay = () => { $("play").textContent="Ⅱ Pausa"; cancelAnimationFrame(raf); tick(); };
  video.onpause = () => { $("play").textContent="▶ Riproduci"; cancelAnimationFrame(raf); draw(); };
  video.onseeked = video.onloadeddata = draw;
  video.onerror = () => {
    $("message").textContent="Video assente o illeggibile. Rigenera le anteprime.";
    ctx.clearRect(0,0,640,480);
    $("count").textContent="—";
    $("list").replaceChildren();
  };
  $("play").onclick = () => video.paused ? video.play() : video.pause();
  $("seek").oninput = e => seek(Number(e.target.value));
  $("speed").onchange = e => video.playbackRate = parseFloat(e.target.value);
  $("prev").onclick = () => seek(frame-stride);
  $("next").onclick = () => seek(frame+stride);
  document.querySelectorAll("input[type=checkbox]").forEach(el=>el.onchange=draw);
  clips.forEach(c=>$("clip").add(new Option(c.name,c.key)));
  $("clip").onchange = load;
  load();
}
