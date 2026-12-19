'use strict';
if(window.vigneto){
  const $=id=>document.getElementById(id);
  const {layers,density,stats,basis,origin}=window.vigneto;
  const canvas=$('plot'), c=canvas.getContext('2d');
  const colors={rtk:'#66caff',filari:'#76e3a7',centri:'#fff3bb',estremita:'#ffb354'};
  const traces=window.tracceOffline;
  const compare=location.hash==='#ricentrata';
  const merged=window.mappaUnita;
  if(merged && merged.origin.every((v,i)=>v===origin[i])){
    $('merged').disabled=false;
    $('merged').checked=!compare && location.hash!=='#singola';
  }
  const visible=info=>(!$('pending').checked||info.origine==='previsti') &&
    $(info.ripetuto?'repeated':'uncertain').checked;
  const poles=window.paliOffline;
  if(poles && poles.origin.every((v,i)=>v===origin[i])){
    layers.push(...poles.layers);
    colors.pali='#fca8ff';colors.testate='#4ef5fc';
    for(const key of ['pali','testate']){
      $(key).disabled=false;
      $(key).checked=!compare;
    }
    $('downloadPoles').hidden=false;
    const count=kind=>poles.layers.filter(([k])=>k===kind).length;
    const irregular=poles.layers.filter(([k])=>k==='irregolari');
    if(irregular.length){
      colors.irregolari='#ffe329';
      $('irregolari').disabled=false;
      $('irregolari').checked=!compare;
      const tips=irregular.filter(a=>a[3].terminale).length;
      $('turnInfo').hidden=false;
      $('turnInfo').textContent='Inversioni · '+tips+' candidati terminali (◆) e '+
        (irregular.length-tips)+' altri gruppi nei 7 m di testata (◇). Posizioni alla quota del LiDAR. Viti e tiranti possono generare ritorni simili.';
    }
    if(poles.step && count('previsti')+count('confermati')){
      colors.previsti='#ffe329';colors.confermati='#8421ce';
      $('pali').checked=false;
      for(const key of ['previsti','confermati']){
        $(key).disabled=false;
        $(key).checked=!compare;
      }
      $('poleInfo').textContent='Passo stimato '+poles.step.toFixed(2).replace('.',',')+' m · '+
        count('previsti')+' solo previsti · '+count('confermati')+' con un candidato LiDAR entro 40 cm. '+
        'La griglia esclude i 7 m vicini alle testate. La conferma usa la stessa prova e può includere viti.';
    }else{
      $('poleInfo').textContent='Griglia non disponibile. Verifica i dati e rigenera pali_guida.py.';
    }
  }
  if(traces && traces.origin.every((v,i)=>v===origin[i])){
    colors.original='#ff8dac';colors.virtual='#ffda4c';
    for(const key of ['original','virtual']){
      layers.push([key,0,traces[key]]);
      $(key).disabled=false;
      $(key).checked=compare;
    }
    if(compare)for(const id of ['rtk','centri','density'])$(id).checked=false;
    $('downloadTracks').hidden=false;
    $('detail').disabled=false;
    $('adjustment').textContent=traces.changed+' punti ricentrati su '+traces.original.length+
      ' · correzione massima '+traces.max_cm.toLocaleString('it-IT')+' cm · raccordi invariati · simulazione offline';
  }
  let w,h,scale,cx,cy,drag;
  const rotate=([x,y])=>$('north').checked?[x,-y]:[basis[0][1]*x+basis[1][1]*y,basis[0][0]*x+basis[1][0]*y];
  const screen=p=>{const [x,y]=rotate(p);return [w/2+(x-cx)*scale,h/2+(y-cy)*scale]};
  const num=n=>n.toLocaleString('it-IT');
  $('stats').textContent=num(stats.projected)+' ritorni proiettati · '+num(stats.returns-stats.projected)+' senza posa interpolabile';
  function fit(id=0){
    const points=layers.filter(([k,n])=>!id||k==='estremita'&&n===id).flatMap(a=>a[2]).map(rotate);
    const bounds=i=>[Math.min(...points.map(p=>p[i])),Math.max(...points.map(p=>p[i]))];
    const [a,b]=bounds(0),[d,e]=bounds(1);
    cx=(a+b)/2;cy=(d+e)/2;
    scale=id?Math.min(w,h)/17:Math.min((w-65)/(b-a),(h-80)/(e-d));
    draw();
  }
  function draw(){
    const multi=$('merged').checked;
    document.body.classList.toggle('unita',multi);
    $('mode').textContent=multi?'· più registrazioni':'· 16:45:12 PWM 60%';
    $('stats').textContent=multi?merged.sources.filter(s=>s.span>=3).length+' registri integrati · '+
      merged.layers.filter(a=>a[3].origine && visible(a[3])).length+' punti visibili':
      num(stats.projected)+' ritorni proiettati · '+num(stats.returns-stats.projected)+' senza posa interpolabile';
    c.clearRect(0,0,w,h);
    const step=scale>35?1:scale>8?5:10, size=step*scale;
    c.strokeStyle='#1b3240';c.lineWidth=1;c.beginPath();
    for(let x=(w/2-cx*scale)%size;x<w;x+=size){c.moveTo(x,0);c.lineTo(x,h)}
    for(let y=(h/2-cy*scale)%size;y<h;y+=size){c.moveTo(0,y);c.lineTo(w,y)}
    c.stroke();
    if(!multi && $('density').checked){
      c.fillStyle='#bcadff';
      const side=Math.max(1,scale*.1);
      for(const [a,b,n] of density){
        const [x,y]=screen([a/10,b/10]);
        if(x<0||x>w||y<0||y>h)continue;
        c.globalAlpha=Math.min(.86,.06+.115*Math.log(n));
        c.fillRect(x-side/2,y-side/2,side,side);
      }
      c.globalAlpha=1;
    }
    const keys=multi?['filari','centri','griglia','testata']:['filari','rtk','centri','original','virtual','pali','estremita','testate','previsti','confermati','irregolari'];
    for(const k of keys){
      if(!multi&&!$(k).checked)continue;
      for(const [kind,id,line,info] of (multi?merged.layers:layers)){
        if(kind!==k)continue;
        if(multi && info.origine){
          if(!visible(info))continue;
          c.save();c.translate(...screen(line[0]));
          if(k==='testata')c.rotate(Math.PI/4);
          c.fillStyle=info.ripetuto?'#8421ce':'#ffe329';c.strokeStyle='#ffe329';c.lineWidth=2;
          c.fillRect(-4,-4,8,8);c.strokeRect(-4,-4,8,8);
          if(k==='testata'&&!info.terminale){c.fillStyle='#13202a';c.fillRect(-2,-2,4,4)}
          c.restore();continue;
        }
        c.beginPath();c.strokeStyle=colors[k];c.lineWidth=k==='centri'?1.5:2.4;
        if(k==='irregolari'){
          const [x,y]=screen(line[0]),r=info.terminale?6:4;
          c.moveTo(x,y-r);c.lineTo(x+r,y);c.lineTo(x,y+r);c.lineTo(x-r,y);c.closePath();
          c.fillStyle=info.terminale?'#8421ce':'#13202a';c.fill();c.lineWidth=2;
        }else if(k==='previsti'||k==='confermati'){
          const x=Math.round(screen(line[0])[0]),y=Math.round(screen(line[0])[1]);
          c.fillStyle='#13202a';c.fillRect(x-6,y-6,12,12);
          c.fillStyle=colors.previsti;c.fillRect(x-5,y-5,10,10);
          c.fillStyle=colors[k];c.fillRect(x-3,y-3,6,6);
        }else if(k==='pali'){
          const [x,y]=screen(line[0]);
          c.fillStyle=colors[k];c.fillRect(x-3,y-3,6,6);
          c.strokeStyle='#421c46';c.lineWidth=1;c.rect(x-3,y-3,6,6);
        }else if(k==='testate'){
          c.arc(...screen(line[0]),8,0,Math.PI*2);
        }else if(k==='estremita'){
          c.arc(...screen(line[0]),5,0,Math.PI*2);c.fillStyle=colors[k];c.fill();
          c.strokeStyle='#532907';c.lineWidth=1.5;
        }else{
          if(k==='centri')c.setLineDash(id===2?[2,5]:[8,5]);
          if(k==='virtual')c.setLineDash([12,6]);
          for(const p of line)c.lineTo(...screen(p));
        }
        c.stroke();c.setLineDash([]);
      }
    }
    c.fillStyle='#e7f4fb';c.font='bold 12px Segoe UI';
    c.fillText(step+' m',18,h-24);c.fillRect(18,h-18,size,2);
    const [u,v]=rotate([0,1]);
    c.save();c.translate(38,40);c.fillText('N',u*24-4,v*24+4);c.rotate(Math.atan2(v,u));
    c.beginPath();c.moveTo(16,0);c.lineTo(-10,6);c.lineTo(-6,0);c.lineTo(-10,-6);c.fill();c.restore();
  }
  function zoom(f,x=w/2,y=h/2){
    const next=Math.max(2,Math.min(180,scale*f));
    cx+=(x-w/2)*(1/scale-1/next);cy+=(y-h/2)*(1/scale-1/next);scale=next;draw();
  }
  canvas.onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?1.25:.8,e.offsetX,e.offsetY)};
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,cx,cy]};
  canvas.onlostpointercapture=()=>drag=null;
  canvas.onpointermove=e=>{
    const hit=$('irregolari').checked && layers.find(([k,,line])=>{
      if(k!=='irregolari')return false;
      const [x,y]=screen(line[0]);return Math.hypot(x-e.offsetX,y-e.offsetY)<8;
    });
    canvas.title=hit?'Filare '+hit[1]+' · inversione '+hit[3].inversione+' · '+hit[3].ritorni+
      ' ritorni · arco '+hit[3].arco_gradi+'° · dispersione '+hit[3].dispersione_cm+' cm':'';
    if($('merged').checked){
      const point=merged.layers.find(([,id,line,info])=>{
        if(!info.origine||!visible(info))return false;
        const [x,y]=screen(line[0]);return Math.hypot(x-e.offsetX,y-e.offsetY)<7;
      });
      canvas.title=point?'Filare '+point[1]+' · passaggi con riscontro '+point[3].passaggi+
        ' · '+(point[3].ripetuto?'ripetuto':'da verificare'):'';
    }
    if(drag){cx=drag[2]-(e.clientX-drag[0])/scale;cy=drag[3]-(e.clientY-drag[1])/scale;draw()}
    const x=cx+(e.offsetX-w/2)/scale,y=cy+(e.offsetY-h/2)/scale;
    const project=([a,b])=>x*a+y*b;
    const deg=180/Math.PI/6371000,lat=origin[0]+project(rotate([0,1]))*deg;
    const lon=origin[1]+project(rotate([1,0]))*deg/Math.cos((lat+origin[0])*Math.PI/360);
    $('coords').textContent='WGS84 · '+lat.toFixed(7)+'°, '+lon.toFixed(7)+'°';
  };
  $('plus').onclick=()=>zoom(1.5);$('minus').onclick=()=>zoom(1/1.5);
  $('one').onclick=()=>fit(1);$('two').onclick=()=>fit(2);$('fit').onclick=()=>fit();
  $('detail').onclick=()=>{
    const shifts=traces.original.map(([x,y],i)=>Math.hypot(x-traces.virtual[i][0],y-traces.virtual[i][1]));
    [cx,cy]=rotate(traces.original[shifts.indexOf(Math.max(...shifts))]);
    scale=Math.min(w,h)/5;
    $('original').checked=$('virtual').checked=true;
    draw();
  };
  document.querySelectorAll('input').forEach(el=>el.onchange=()=>el.id==='north'?fit():draw());
  function resize(){
    w=canvas.clientWidth;h=canvas.clientHeight;
    const d=devicePixelRatio;canvas.width=w*d;canvas.height=h*d;c.setTransform(d,0,0,d,0,0);fit();
  }
  window.addEventListener('resize',resize);resize();
}
