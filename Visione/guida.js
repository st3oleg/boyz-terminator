'use strict';
const $ = id => document.getElementById(id);
const put = (id,value) => $(id).textContent=value;
const rad=Math.PI/180, mint='#66e8ba', blue='#7cbdff', grid='#294352', orange='#ffac55';
const fmt=(n,d=1,unit='')=>Number.isFinite(n)?n.toFixed(d).replace('.',',')+unit:'—';
const cm=n=>n==null?'—':(n>0?'+':'')+fmt(100*n,1,' cm');
const clock=t=>new Date(t).toISOString().slice(14,22);
const blocks=new Map(), pending=new Set();
let data, index=0, playing=false, anchor, start, animation, turns, follow=false;
let first,last,route,track,extent;

function load(name){
  const script=document.createElement('script');
  script.src='risultati/guida_164512/'+name+'.js';
  script.onload=()=>script.remove();
  script.onerror=()=>{
    pause();
    $('loading').hidden=false;
    put('loading','Dati locali mancanti · '+name+'.js. Esegui prepara_guida.py e riapri la pagina.');
  };
  document.head.append(script);
}

function requestBlock(id){
  if(id<0 || id*data.block>=data.times.length || blocks.has(id)||pending.has(id))return;
  pending.add(id);
  load('video_'+id);
}
function showFrame(){
  const id=Math.floor(index/data.block);
  const jpeg=blocks.get(id)?.[index%data.block];
  $('frame').style.visibility=jpeg?'visible':'hidden';
  if(jpeg) $('frame').src='data:image/jpeg;base64,'+jpeg;
  else requestBlock(id);
  if(playing)requestBlock(id+1);
}
function before(list,t){
  let a=0,b=list.length;
  while(a<b){
    const m=(a+b)>>1;
    if((list[m].t??list[m])<=t)a=m+1;
    else b=m;
  }
  return a-1;
}
function recent(list,t,max){
  const row=list[before(list,t)];
  return row && t-row.t<=max ? row : {};
}
function canvas(id){
  const el=$(id), w=el.clientWidth, h=el.clientHeight, ratio=devicePixelRatio;
  if(el.width!==Math.round(w*ratio)||el.height!==Math.round(h*ratio)){
    el.width=Math.round(w*ratio);el.height=Math.round(h*ratio);
  }
  const c=el.getContext('2d');
  c.setTransform(ratio,0,0,ratio,0,0);
  c.clearRect(0,0,w,h);
  c.font='11px Segoe UI';c.fillStyle='#9cb6c5';
  return [c,w,h];
}
function path(c,points,color,width=1,dash=[]){
  c.strokeStyle=color;c.lineWidth=width;c.setLineDash(dash);c.beginPath();
  let pen=false;
  for(const p of points){
    if(!p){pen=false;continue}
    if(pen)c.lineTo(...p);else c.moveTo(...p);
    pen=true;
  }
  c.stroke();c.setLineDash([]);
}
function rover(c,x,y,heading){
  c.save();c.translate(x,y);
  c.fillStyle='#fff';c.strokeStyle='#071822';c.lineWidth=2;c.beginPath();
  if(heading==null)c.arc(0,0,5,0,2*Math.PI);
  else{
    c.rotate(heading*rad);
    c.moveTo(0,-11);c.lineTo(8,9);c.lineTo(0,5);c.lineTo(-8,9);c.closePath();
  }
  c.fill();c.stroke();c.restore();
}
function drawMap(t,fix,imu){
  const [c,w,h]=canvas('map');
  const [x0,x1,y0,y1]=extent, k=before(data.fixes,t);
  const zoom=follow && fix.xy;
  const [cx,cy]=zoom?track[k]:[(x0+x1)/2,(y0+y1)/2];
  const scale=zoom?Math.min(w,h)/14:Math.min((w-52)/(x1-x0),(h-50)/(y1-y0));
  const xy=([x,y])=>[w/2+(x-cx)*scale,h/2-(y-cy)*scale];
  const step=zoom?2:10;
  for(let x=xy([0,0])[0]%(step*scale);x<w;x+=step*scale)path(c,[[x,0],[x,h]],grid);
  for(let y=xy([0,0])[1]%(step*scale);y<h;y+=step*scale)path(c,[[0,y],[w,y]],grid);
  path(c,route.map(xy),blue,3.8);
  const trail=[];
  for(let i=0;i<=k;i++){
    if(i && data.fixes[i].t-data.fixes[i-1].t>1500)trail.push(null);
    trail.push(xy(track[i]));
  }
  path(c,trail,mint,2);
  if(fix.xy)rover(c,...xy(track[k]),imu.heading);
  c.fillText('↑ N',12,18);c.fillText(step+' m',12,h-14);
  path(c,[[12,h-8],[12+step*scale,h-8]],'#adbfcb',2);
}
function drawHorizon({roll,pitch}){
  const c=$('horizon').getContext('2d');
  c.clearRect(0,0,200,200);
  if(!Number.isFinite(roll)||!Number.isFinite(pitch))return;
  c.save();
  c.translate(100,100);
  c.beginPath();c.arc(0,0,95,0,Math.PI*2);c.clip();
  c.fillStyle='#3987be';c.fillRect(-100,-100,200,200);
  c.save();
  c.rotate(-roll*rad);c.translate(0,pitch*4);
  c.fillStyle='#945733';c.fillRect(-150,0,300,900);
  for(let n=-4;n<=4;n++){
    const w=n===0?110:n%2?17:32;
    path(c,[[-w,n*20],[w,n*20]],'white',n?2:4);
  }
  c.restore();
  c.strokeStyle='#a1bed1';c.lineWidth=6;c.beginPath();c.arc(0,0,93,0,Math.PI*2);c.stroke();
  for(let a=-60;a<=60;a+=15){
    c.save();c.rotate(a*rad);path(c,[[0,-88],[0,a%30?-81:-75]],'white',3);c.restore();
  }
  const wings=[[-74,0],[-34,0],[-22,13],[0,-4],[22,13],[34,0],[74,0]];
  path(c,wings,'#13232d',12);path(c,wings,'#ffe074',6);
  c.restore();
}

let projected=[], optics={...otticaIniziale};
const measures=new Map();
let labels2D,routePreview;
const observations=new Map();
function sensorPose(t){
  const k=before(data.fixes,t), imu=recent(data.imu,t,500);
  if(k<0 || t-data.fixes[k].t>1500 || !Number.isFinite(imu.heading))return null;
  const a=track[k], b=track[k+1], dt=data.fixes[k+1]?.t-data.fixes[k].t;
  const f=b && dt>0 && dt<=1500?(t-data.fixes[k].t)/dt:0;
  return persone2D.pose(f?a.map((v,i)=>v+f*(b[i]-v)):a,imu.heading);
}
function positions(i,variant){
  const cache=variant?.cache??observations;
  if(cache.has(i))return cache.get(i);
  const t=data.times[i], sample=recent(window.personeGuida||[],t,200);
  const result=[];
  if(sample.boxes?.length && sample.frame<=i){
    const scan=variant?.scans.get(i)??data.scans[i], points=proiettaLidar(scan,optics);
    const row=recent(data.offsets,t,350);
    const lane=row.memory?.turning?null:estimateLane(scanPoints(scan));
    const ref=sensorPose(t);
    for(const {boxIndex,members} of associaRitorni(points,sample.boxes,lane,optics.fov)){
      const m=misuraPersona(members,lane,t-sample.t);
      if(!m)continue;
      const xy=[m.lateral,Math.sqrt(Math.max(0,m.distance**2-m.lateral**2))];
      result.push({id:labels2D.get(sample)[boxIndex],xy,t,world:ref?.world(xy),age:0,reliability:m.reliability});
    }
  }
  cache.set(i,result);
  return result;
}
const levels=['Verde','Arancione','Rosso'], paints=[mint,orange,'#ff616b'];
let alertRows=[], episodes=[], alertTimer;
function warningAt(i,width,hold,variant){
  const t=data.times[i],ref=sensorPose(t);
  const line=routePreview(recent(data.drive,t,400).progress,ref);
  const past=[];
  for(let j=i-1;j>=0 && hold && t-data.times[j]<=hold;j--)past.push(...positions(j,variant));
  const live=positions(i,variant);
  const people=persone2D.remember(t,ref,live,past,hold);
  const sample=recent(window.personeGuida||[],t,200);
  const unknown=variant?.scans.has(i)?'Pacchetto LiDAR sospetto':!sample.boxes||sample.frame>i?'YOLO non recente':
    sample.boxes.length>live.length?'Riquadro senza misura':null;
  return {t,...avvisi.evaluate(people,scanPoints(variant?.scans.get(i)??data.scans[i]),line,width,unknown,persone2D.inside)};
}
function showSpatial(rows,events){
  const results=spaziale.replay(rows,events);
  if(!results){
    put('spatialTotals','Tempi LiDAR mancanti o non allineati. Esegui validita_lidar.py e riapri la pagina.');
    return;
  }
  const count=key=>results.filter(e=>e[key]!==null).length;
  put('spatialTotals',results.length+' rossi · '+count('confirmed')+' a 200 ms · '+
    count('spanAt')+' con tempi distinti su 200 ms · '+count('at')+' con bersaglio coerente');
  function draw(){
    const body=$('spatialRows');
    body.replaceChildren();
    for(const e of results){
      if(e.confirmed===null && !$('spatialAll').checked)continue;
      const tr=body.insertRow();
      for(const i of [e.start,e.confirmed,e.spanAt,e.at]){
        const cell=tr.insertCell();
        if(i===null){cell.textContent='—';continue}
        const button=document.createElement('button');
        button.textContent=clock(rows[i].t-rows[0].t);
        button.onclick=()=>{jump(i);$('frame').scrollIntoView({block:'center'})};
        cell.append(button);
      }
      tr.insertCell().textContent=e.extra===null?'—':e.extra+' ms';
      tr.insertCell().textContent=e.match?(e.match.id==null?'LiDAR':'ID '+e.match.id):
        e.confirmed===null?'Rosso breve':e.missing?'Dati incompleti':
        e.spanAt===null?'Tempi insufficienti':'Continuità insufficiente';
    }
  }
  $('spatialAll').onchange=draw;
  draw();
}
function recalcWarnings(){
  clearTimeout(alertTimer);
  confrontoPersistenza.reset();
  $('spatialAll').onchange=null;
  $('spatialRows').replaceChildren();
  put('spatialTotals','Ricalcolo in corso…');
  $('validityResults').textContent='Ricalcolo in corso…';
  alertRows=[];episodes=[];
  $('warningRows').replaceChildren();
  $('warningChart').getContext('2d').clearRect(0,0,2200,20);
  put('warningTotals','Calcolo degli intervalli…');
  $('nextRed').disabled=true;
  $('personRed').disabled=true;
  const width=+$('pathWidth').value, hold=+$('remember').value;
  const rows=[];
  function batch(){
    const deadline=performance.now()+20;
    do{rows.push(warningAt(rows.length,width,hold));}
    while(rows.length<data.times.length && performance.now()<deadline);
    if(rows.length<data.times.length){alertTimer=setTimeout(batch,0);return;}
    alertRows=rows;
    const report=avvisi.summarize(rows);
    episodes=report.episodes;
    confrontoPersistenza.show(rows,episodes);
    showSpatial(rows,episodes);
    mostraValidita(rows,episodes,width,hold);
    $('nextRed').disabled=!episodes.length;
    $('personRed').disabled=!episodes.some(e=>e.id!=null);
    const c=$('warningChart').getContext('2d');
    const x=t=>(t-first)/(last-first)*c.canvas.width;
    $('warningTotals').replaceChildren();
    levels.forEach((name,k)=>{
      c.fillStyle=paints[k];
      rows.forEach((r,i)=>{
        if(r.level===k)c.fillRect(Math.floor(x(r.t)),0,Math.ceil(x(rows[i+1]?.t??last)-Math.floor(x(r.t)))||1,20);
      });
      const span=document.createElement('span');
      span.style.color=paints[k];span.textContent=name+' '+fmt(report.durations[k]/1000,2,' s');
      $('warningTotals').append(span);
    });
    const brief=episodes.filter(e=>(rows[e.end+1]?.t??last)-rows[e.start].t<300).length;
    $('warningTotals').append(episodes.length+' episodi rossi · '+episodes.filter(e=>e.ids.size).length+' con ID · '+brief+' sotto 0,30 s');
    function link(cell,i){
      const btn=document.createElement('button');
      btn.textContent=clock(rows[i].t-first);btn.onclick=()=>jump(i);cell.append(btn);
    }
    const seconds=ms=>fmt(ms/1000,2,' s');
    for(const e of episodes){
      const tr=$('warningRows').insertRow(),start=rows[e.start].t;
      const early=tr.insertCell();
      if(e.first<e.start)link(early,e.first);else early.textContent='—';
      link(tr.insertCell(),e.start);
      tr.insertCell().textContent=e.ids.size?'ID '+[...e.ids].join(', '):'LiDAR';
      tr.insertCell().textContent=e.id==null?'—':seconds(start-rows[e.first].t);
      tr.insertCell().textContent=seconds((rows[e.end+1]?.t??last)-start);
      tr.insertCell().textContent=fmt(rows[e.min].distance,2,' m');
      tr.insertCell().textContent=e.closest?fmt(e.closest.r,2,' m'):'—';
      tr.insertCell().textContent=e.closest?seconds(rows[e.closest.i].t-start):'—';
    }
  }
  alertTimer=setTimeout(batch,120);
}
function drawTracks(c,xy,radius,line,ref){
  const width=+$('pathWidth').value;
  const warning=alertRows[index]??warningAt(index,width,+$('remember').value);
  $('warningNow').style.color=paints[warning.level];
  put('warningNow',levels[warning.level]+' · '+warning.reason+
    (Number.isFinite(warning.distance)?' · '+fmt(warning.distance,2,' m'):''));
  $('warningCursor').style.left=((data.times[index]-first)/(last-first)*100)+'%';
  if($('obstacles').checked)for(const p of warning.obstacles){
    if(p.r>radius)continue;
    c.save();c.translate(...xy([p.x,p.y]));c.rotate(Math.PI/4);
    c.fillStyle=p.red?paints[2]:orange;c.fillRect(-4,-4,8,8);c.restore();
  }
  const notes=[];
  if($('showPath').checked)notes.push(line.length>1?'Traccia · 6 m × '+fmt(width,1,' m'):'Corridoio non disponibile');
  if($('showTracks').checked){
    if(!$('yolo').checked || !$('associate').checked || !$('rays').checked)
      notes.push('Attiva YOLO, Punti LiDAR e Associa YOLO');
    else{
      const tracks=warning.people;
      if(!ref && +$('remember').value)notes.push('Memoria sospesa · verifica RTK e IMU');
      if(!tracks.length)notes.push('Nessuna posizione associata');
      for(const p of tracks){
        const hit=p.hit;
        const color=p.age?orange:p.red?paints[2]:p.r<=6?orange:'#70dbff';
        const tag='#'+p.id, distance=Math.hypot(...p.xy);
        const source=p.age?'Memoria '+fmt(p.age/1000,2,' s'):'Affid. '+p.reliability.toLowerCase();
        notes.push(tag+' · '+source+(line.length>1?(hit?' · DENTRO':' · fuori fascia'):'')+
          (distance>radius?' · fuori vista':''));
        if(distance>radius)continue;
        const [x,y]=xy(p.xy);
        c.save();c.translate(x,y);c.rotate(Math.PI/4);
        c.fillStyle=p.age?'#112331':color;c.fillRect(-6,-6,12,12);
        c.strokeStyle=p.age?orange:'white';c.lineWidth=2;c.setLineDash(p.age?[4,2]:[]);
        c.strokeRect(-6,-6,12,12);c.restore();
        c.save();c.font='bold 12px Segoe UI';
        const text=tag+(p.age?' '+fmt(p.age/1000,1,' s'):'')+(hit?' !':'');
        const w=c.measureText(text).width+8;
        const tx=x+(x>0?-1:1)*(12+w/2),ty=y+(y<0?8:-8);
        c.fillStyle='#061521';c.fillRect(tx-w/2,ty-10,w,18);
        c.fillStyle=color;c.fillText(text,tx,ty+3);c.restore();
      }
    }
  }
  put('tracksInfo',notes.join('\n'));
}
let geometry;
function scanGeometry(){
  if(geometry?.index!==index){
    const points=scanPoints(data.scans[index]);
    const row=recent(data.offsets,data.times[index],350);
    geometry={index,points,lane:row.memory?.turning?null:estimateLane(points)};
  }
  return geometry;
}
const rayColors={person:'#ff404e',row:'#b788ff',generic:'#ffdc4c'};
const rayNames={person:'Persona?',row:'Filare?',generic:'Generico'};
function drawProjection(selected=null){
  const c=$('projection').getContext('2d');
  c.clearRect(0,0,640,480);
  projected=[];
  measures.clear();
  $('measureInfo').replaceChildren();
  $('measures').disabled=!$('associate').checked || !$('rays').checked || !$('yolo').checked;
  for(const id of ['personHits','rowHits','genericHits','assocStatus'])put(id,'');
  $('associate').disabled=!$('rays').checked;
  if(!$('rays').checked || $('frame').style.visibility==='hidden')return put('rayStatus','');
  projected=proiettaLidar(data.scans[index],optics);
  if($('associate').checked && projected.length){
    const {lane}=scanGeometry(), t=data.times[index];
    const sample=recent(window.personeGuida||[],t,200);
    const boxes=$('yolo').checked && sample.frame<=index ? sample.boxes : null;
    const groups=associaRitorni(projected,boxes||[],lane,optics.fov);
    if($('measures').checked && boxes){
      for(const {boxIndex,members} of groups){
        const measure=misuraPersona(members,lane,t-sample.t);
        if(measure)measures.set(boxIndex,measure);
      }
    }
    const count=k=>projected.filter(p=>p.kind===k).length;
    put('personHits','● Persona? '+count('person'));
    put('rowHits','● Filare? '+count('row'));
    put('genericHits','● Altri '+count('generic'));
    const msg=!$('yolo').checked?'YOLO spento':!boxes?'YOLO non recente':
      !boxes.length?'Nessun riquadro YOLO':groups.length+' su '+boxes.length+' riquadri associati';
    put('assocStatus',msg+(!lane||lane.error?' · filari non verificabili':''));
  }
  for(const p of projected){
    c.beginPath();c.arc(p.u,p.v,p.kind==='person'?4.8:3.8,0,2*Math.PI);
    c.fillStyle=rayColors[p.kind||'generic'];c.fill();c.strokeStyle='#15190c';c.lineWidth=1.5;c.stroke();
  }
  if(selected){
    c.beginPath();c.arc(selected.u,selected.v,8,0,2*Math.PI);
    c.strokeStyle='white';c.lineWidth=2;c.stroke();
    put('rayStatus',rayNames[selected.kind||'generic']+' · '+fmt(selected.mm/1000,2,' m')+' · '+fmt((selected.angle+540)%360-180,1,'°'));
  }else put('rayStatus',projected.length?projected.length+' punti · stima':
    data.scans[index].length?'Nessun punto in vista':'Nessun ritorno recente');
}
function setupProjection(){
  const fields=[
    ['fov','Campo orizz.',40,100,0.5,'°'],['yaw','Asse a destra',-15,15,0.1,'°'],
    ['pitch','Asse in basso',-15,20,0.1,'°'],['roll','Rollio',-12,12,0.1,'°'],
    ['right','Camera a destra',-50,50,1,' cm'],['forward','Camera avanti',-80,80,1,' cm'],
    ['height','Dislivello',-20,20,0.5,' cm'],['range','Raggio LiDAR',1,15,1,' m']
  ];
  for(const [key,name,min,max,step,unit] of fields){
    const label=document.createElement('label'), input=document.createElement('input');
    const out=document.createElement('output');
    Object.assign(input,{type:'range',min,max,step,value:optics[key],defaultValue:optics[key]});
    label.append(name,input,out);$('sliders').append(label);
    input.oninput=()=>{
      optics[key]=input.valueAsNumber;
      out.textContent=input.value.replace('.',',')+unit;
      observations.clear();recalcWarnings();render();
    };
    out.textContent=input.value.replace('.',',')+unit;
  }
  $('resetOptics').onclick=()=>document.querySelectorAll('#sliders input').forEach(input=>{
    input.value=input.defaultValue;input.oninput();
  });
  for(const id of ['rays','associate','measures','remember','showTracks','showPath','pathWidth'])$(id).onchange=render;
  for(const id of ['remember','pathWidth'])$(id).onchange=()=>{recalcWarnings();render();};
  $('enlarge').onclick=()=>{
    const big=$('frame').closest('section').classList.toggle('expanded');
    $('enlarge').setAttribute('aria-pressed',String(big));
    put('enlarge',big?'Riduci':'Ingrandisci');render();
  };
  $('projection').onclick=e=>{
    if(!projected.length)return;
    pause();
    const rect=e.currentTarget.getBoundingClientRect();
    const scale=Math.min(rect.width/640,rect.height/480);
    const x=(e.clientX-rect.left-rect.width/2)/scale+320;
    const y=(e.clientY-rect.top-rect.height/2)/scale+240;
    const distance=p=>Math.hypot(p.u-x,p.v-y);
    const point=projected.reduce((a,b)=>distance(a)<distance(b)?a:b);
    drawPeople(data.times[index],distance(point)*scale<=12?point:null);
  };
}
function drawPeople(t,selected=null){
  drawProjection(selected);
  const c=$('people').getContext('2d');
  c.clearRect(0,0,640,480);
  const boxes=$('yolo').checked, pose=$('pose').checked;
  $('person').disabled=!(boxes||pose)||!window.personeGuida;
  if(!window.personeGuida)return put('vision','Dati assenti · esegui persone_guida.py');
  if(!boxes&&!pose)return put('vision','');
  const sample=recent(window.personeGuida,t,260);
  if(!sample.boxes||sample.frame>index)return put('vision','Campione assente');
  put('vision','5 Hz · soglia 50% · '+(t-sample.t)+' ms fa');
  if($('frame').style.visibility==='hidden')return;
  function box(det,color,label,i){
    const [x,y,right,bottom]=det.box;
    c.lineWidth=3;c.strokeStyle=color;c.strokeRect(x,y,right-x,bottom-y);
    if(i!==undefined && $('measures').checked && !$('measures').disabled){
      const m=measures.get(i), info=document.createElement('div');
      const name='YOLO #'+labels2D.get(sample)[i];
      const title=name+' '+det.score+'%';
      const lateral=m?Math.round(m.lateral*100):0;
      const offset=(lateral>0?'+':'')+lateral+' cm';
      const range=m?fmt(m.distance,2,' m'):'—';
      const first=title+'  ·  LiDAR '+range;
      const second=m?m.position+' '+offset+'  ·  Affid. '+m.reliability.toLowerCase():'Misura assente';
      info.textContent=m?name+' · '+range+' · '+m.position+' '+offset+' · Affidabilità '+
        m.reliability.toLowerCase()+' · '+m.count+' punti · dispersione '+fmt(m.spread*100,1,' cm'):
        name+' · Distanza non disponibile';
      $('measureInfo').append(info);
      c.font='bold 16px Segoe UI';
      const w=Math.ceil(Math.max(c.measureText(first).width,c.measureText(second).width))+16;
      let left=Math.max(0,Math.min(x,640-w)),top=Math.max(0,y-48);
      if(y<48){
        if(x>=w)left=x-w;
        else if(right+w<=640)left=right;
      }
      c.fillStyle=color;c.fillRect(left,top,w,24);
      c.fillStyle='#071822';c.fillText(first,left+8,top+18);
      c.fillRect(left,top+24,w,24);
      c.fillStyle=m?.reliability==='Buona'?mint:m?.reliability==='Media'?'#ffdc4c':'#ffb187';
      c.fillText(second,left+8,top+42);
      return;
    }
    c.fillStyle=color;c.fillRect(Math.min(x,510),Math.max(0,y-24),130,24);
    c.fillStyle='#071822';c.font='bold 17px Segoe UI';
    c.fillText((i===undefined?label:'ID '+labels2D.get(sample)[i])+' '+det.score+'%',Math.min(x,510)+4,Math.max(18,y-6));
  }
  if(boxes)sample.boxes.forEach((det,i)=>box(det,mint,'Persona',i));
  if(pose)for(const det of sample.poses){
    if(!boxes||!sample.boxes.length)box(det,orange,'Pose');
    const p=det.points;
    for(const [a,b] of [[0,1],[0,2],[1,3],[2,4],[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16]]){
      if(p[a]&&p[b])path(c,[p[a],p[b]],orange,4);
    }
    for(const point of p)if(point){
      c.fillStyle='#fff';c.beginPath();c.arc(...point,3.5,0,2*Math.PI);c.fill();
    }
  }
}
function drawScan(row){
  const [c,w,h]=canvas('scan'), radius=+$('radius').value;
  const r=Math.min(w,h)/2-18, s=r/radius;
  c.translate(w/2,h/2);c.textAlign='center';c.fillText('PRUA',0,-r-4);
  const xy=([x,y])=>[x*s,-y*s];
  for(let i=1;i<=5;i++){
    c.strokeStyle=grid;c.beginPath();c.arc(0,0,r*i/5,0,Math.PI*2);c.stroke();
    c.fillText(radius*i/5+' m',-r*i/5+9,-5);
  }
  c.save();c.clip();
  path(c,[[-r,0],[r,0]],grid);path(c,[[0,-r],[0,r]],grid);
  const m=row.memory;
  const t=data.times[index], ref=sensorPose(t);
  const line=$('showPath').checked?routePreview(recent(data.drive,t,400).progress,ref):[];
  if(line.length>1){
    c.save();c.beginPath();c.rect(-r,-r,2*r,r);c.clip();c.lineCap='round';c.lineJoin='round';
    path(c,line.map(xy),'#56aaff55',s*Number($('pathWidth').value));
    path(c,line.map(xy),blue,1.5,[4,4]);c.restore();
  }
  if($('memory').checked)for(const line of m?.lines||[])path(c,line.map(xy),'#bf94ff99',1.8);
  const {points,lane}=scanGeometry();
  if($('lane').checked && lane && !lane.error){
    const a=lane.angle*rad;
    function segment(x,span,mid=false){
      path(c,span.map(y=>xy([x*Math.cos(a)-y*Math.sin(a),x*Math.sin(a)+y*Math.cos(a)])),
        mid?'#ffde81':mint,2,mid?[5,5]:[]);
    }
    const [l,r]=[lane.leftSpan,lane.rightSpan];
    segment(-lane.left,l);segment(lane.right,r);
    if(Math.max(l[0],r[0])<Math.min(l[1],r[1]))
      segment(-lane.offset,[Math.max(l[0],r[0]),Math.min(l[1],r[1])],true);
  }
  function dot(x,y,size,color){
    c.fillStyle=color;c.beginPath();c.arc(x,y,size,0,Math.PI*2);c.fill();
  }
  for(const [a,d] of data.scans[index]){
    if(d<=radius*1000)dot(...xy([d*Math.sin(a*rad)/1000,d*Math.cos(a*rad)/1000]),2.2,'#83deff');
  }
  rover(c,0,0,0);
  const groups=$('obstacles').checked?obstacleGroups(points.filter(p=>p.r<=radius),lane):[];
  for(const p of groups){
    dot(...xy([p.x,p.y]),5.5,'white');dot(...xy([p.x,p.y]),4,'#8e6e55');
  }
  const nearest=groups[0];
  const ends=$('simEnds').checked ? row.simEnds : m?.ends;
  if($('ends').checked)for(const end of ends||[])dot(...xy(end),4.6,orange);
  drawTracks(c,xy,radius,line,ref);
  put('obstacleInfo',!points.length?'Nessun ritorno':!$('obstacles').checked?'':m?.turning?'Sospeso in svolta':!lane||lane.error?'Corsia assente':
    nearest?groups.length+' · '+(nearest.y>=0?'Prua ':'Retro ')+fmt(nearest.r,2,' m'):'Nessun candidato');
  c.restore();
}
const baseline=window.centraggioOffline;
function stressReport(){
  const mode=$('caseMode').value, results=window.scenariOffline[mode];
  const table=$('caseResults'), events=mode==='events';
  const names={controllo:'Controllo',lidar:'LiDAR assente',fix:'FIX perso',solo_sx:'Solo filare SX',
    solo_dx:'Solo filare DX',attraversamento:'Attraversamento sintetico',falsa_testata:'Falso avviso di pre-curva'};
  table.replaceChildren();
  const header=events?['Anomalia','Misure accettate','Picco assoluto','Ripresa dopo evento','Residuo finale']:
    ['Scarto aggiunto','Mediana iniziale¹','Mediana simulata','P95 simulato','Misure accettate','Residuo finale'];
  const tr=table.insertRow();
  for(const label of header)tr.appendChild(document.createElement('th')).textContent=label;
  for(const key of events?Object.keys(names):[-60,-40,-20,0,20,40,60]){
    const r=results[key], count=r.accepted+' / '+r.samples;
    const cells=events?[names[key],count,fmt(r.peak_cm,2,' cm'),r.resume_s==null?'Nessuna interruzione':fmt(r.resume_s,2,' s')]:
      [(key>0?'+':'')+key+' cm',fmt(r.input_cm,2,' cm'),fmt(r.median_cm,2,' cm'),fmt(r.p95_cm,2,' cm'),count];
    const row=table.insertRow();
    for(const value of [...cells,fmt(r.last_cm,2,' cm')])row.insertCell().textContent=value;
  }
  put('caseNote',events?'Solo modello laterale. Il passaggio di un ostacolo è simulato con un cilindro. La guida reale, la frenata e il riconoscimento delle persone non sono simulati.':
    '¹ Mediana assoluta prima della correzione. Anche i campioni scartati per lo scarto aggiunto restano nel confronto. Il residuo finale ha segno.');
}
if(window.scenariOffline){$('caseMode').onchange=stressReport;stressReport()}
let simulation=baseline;
function chart(){
  const [c,w,h]=canvas('chart');
  const x=t=>(t-first)/(last-first)*w;
  const keys=['scarto_dx_m','rtk_dx_m'];
  const sim=$('simulate').checked?simulation.rows:[];
  const bound=Math.ceil(Math.max(.1,...data.offsets.flatMap(o=>keys.map(k=>Math.abs(o[k]))),
    ...sim.map(o=>Math.abs(o.simulated)))*10)/10;
  for(const o of data.offsets)if(o.memory?.turning){
    c.fillStyle='#bf94ff22';c.fillRect(x(o.t),0,.2*1000*w/(last-first),h);
  }
  for(let i=60000;i<last-first;i+=60000){
    const left=x(first+i);
    path(c,[[left,0],[left,h]],grid);c.fillStyle='#7998aa';
    if(left<w-40)c.fillText(clock(i).slice(0,5),left+4,h-4);
  }
  path(c,[[0,h/2],[w,h/2]],'#506573');
  keys.forEach((key,i)=>path(c,data.offsets.map(o=>o[key]==null?null:[x(o.t),h/2-o[key]*h*.44/bound]),i?blue:mint,1.4));
  if(sim.length)path(c,sim.map(o=>o.simulated==null?null:[x(o.scan),h/2-o.simulated*h*.44/bound]),orange,1.8);
  c.fillStyle='#c2d4de';c.fillText('±'+Math.round(bound*100),4,13);
}
function render(){
  const t=data.times[index], d=recent(data.drive,t,400), row=recent(data.offsets,t,350);
  const imu=recent(data.imu,t,500), fix=recent(data.fixes,t,1500);
  if(!$('simulate').disabled){
    const r=recent(simulation.rows,t,350);
    put('simulationStatus',!$('simulate').checked?'Vista originale':
      (r.state||'In attesa')+(r.recorded==null?'':' · LiDAR '+cm(r.recorded)+' → simulato '+cm(r.simulated))+
      (r.shift==null?'':' · spostamento virtuale '+cm(r.shift)));
  }
  $('seek').value=t;$('cursor').style.left=((t-first)/(last-first)*100)+'%';
  if(document.activeElement!==$('number'))$('number').value=index+1;
  $('prev').disabled=index===0;$('next').disabled=index===data.times.length-1;
  put('elapsed',clock(t-first)+' / '+clock(last-first).slice(0,5));
  put('clock',new Date(Math.round(data.origin*1000)+3600000+t).toISOString().slice(11,23));
  put('counter','Frame '+(index+1)+' / '+data.times.length);
  put('phase',row.memory?.turning?'Svolta LiDAR':d.braking?'Pre-curva':d.target_pct!=null?'Rettilineo':d.phase||'—');
  put('speed',fmt(d.gps_mps,2,' m/s'));put('limit','Limite '+fmt(d.ceiling_mps,2,' m/s'));
  put('pwm',d.pwm?d.pwm.join(' / ')+' %':'—');put('target','Slider '+fmt(d.slider_pct,0,'%')+' · obiettivo '+fmt(d.target_pct,0,'%'));
  put('rtk',cm(row.rtk_dx_m));put('source',row.metodo_rtk||'—');
  put('offset',cm(row.scarto_dx_m));put('width','Corsia '+(row.sx_m==null?'—':fmt(row.sx_m+row.dx_m,2,' m')));
  put('delta',cm(row.lidar_meno_rtk_m));put('status',row.status||'Nessun campione');
  // Orientamento stimato dal video della prova delle 16:45, solo per la vista offline.
  const attitude=$('rawAxes').checked ? imu : {roll:imu.pitch,pitch:imu.roll};
  put('heading',fmt(imu.heading,1,'°'));put('attitude','Roll '+fmt(attitude.roll,1,'°')+' · Pitch '+fmt(attitude.pitch,1,'°'));
  put('fix',fix.xy?'FIX · '+fix.sat+' sat':'FIX assente');
  put('ages','Età al fotogramma · FIX '+fmt(t-fix.t,0,' ms')+' · IMU '+fmt(t-imu.t,0,' ms')+' · Scarti '+fmt(t-row.t,0,' ms')+' · RTCM alla guida '+fmt(d.age,2,' s'));
  put('alert',d.alert||'');
  drawMap(t,fix,imu);drawScan(row);drawPeople(t);drawHorizon(attitude);
}
function pause(){
  playing=false;cancelAnimationFrame(animation);put('play','▶ Riproduci');
}
function jump(i){
  pause();index=Math.max(0,Math.min(data.times.length-1,i));
  showFrame();render();
}
function tick(now){
  const t=anchor+(now-start)*Number($('rate').value);
  const next=before(data.times,t);
  if(next>index){
    index=next;showFrame();render();
  }
  if(t>=last)pause();else animation=requestAnimationFrame(tick);
}
function play(){
  if(playing)return pause();
  if(index===data.times.length-1)jump(0);
  playing=true;anchor=data.times[index];start=performance.now();
  put('play','Ⅱ Pausa');animation=requestAnimationFrame(tick);
}
function init(){
  const sim=window.estremitaOffline;
  const aligned=sim?.origin===data.origin && sim.rows.length===data.offsets.length &&
    sim.rows.every((r,i)=>r.t===data.offsets[i].t);
  if(aligned)sim.rows.forEach((r,i)=>data.offsets[i].simEnds=r.ends);
  $('simEnds').disabled=!aligned;
  $('simEnds').checked=aligned;
  $('missingEnds').hidden=aligned;
  first=data.times[0];last=data.times.at(-1);
  if(simulation?.origin===data.origin && simulation.rows.length===data.drive.length){
    let worse=[];
    function selectModel(){
      simulation=baseline[$('simModel').value]||baseline;
      const s=simulation.summary;
      worse=simulation.rows.filter(r=>r.simulated!=null && Math.abs(r.simulated)-Math.abs(r.recorded)>.01);
      $('worse').disabled=!worse.length;
      put('simReport','Modello selezionato · '+s.samples+' campioni confrontabili · mediana assoluta '+
        fmt(s.recorded_cm[0],2,' cm')+' → '+fmt(s.simulated_cm[0],2,' cm')+' · '+s.worse_cm1+' peggioramenti oltre 1 cm.');
    }
    if(baseline.adaptive?.rows.length===baseline.rows.length){
      $('simModel').disabled=false;
      $('simModel').value='adaptive';
      if(baseline.optimized?.rows.length===baseline.rows.length){
        $('simModel').querySelector('[value="optimized"]').disabled=false;
        $('simModel').value='optimized';
        const [dead,tau,dist]=baseline.config;
        const old=baseline.adaptive, opt=baseline.optimized;
        const difference=i=>Math.abs(old.rows[i].simulated-opt.rows[i].simulated);
        const peak=opt.rows.reduce((best,r,i)=>r.simulated!=null&&difference(i)>difference(best)?i:best,0);
        $('maxChange').hidden=false;
        $('maxChange').onclick=()=>{
          $('simulate').checked=true;
          if(simulation===baseline){$('simModel').value='optimized';selectModel()}
          chart();jump(before(data.times,opt.rows[peak].t-1)+1);
        };
        put('optReport','7.4.3 · zona morta ±'+dead+' cm · smorzamento '+fmt(tau,2,' s')+
          ' · transizione '+dist+' m. Adattivo → ottimizzato · P95 '+fmt(old.summary.simulated_cm[1],2,' cm')+
          ' → '+fmt(opt.summary.simulated_cm[1],2,' cm')+' · variazione RMS della prua virtuale per passo '+
          fmt(old.summary.yaw_step_rms_deg,3,'°')+' → '+fmt(opt.summary.yaw_step_rms_deg,3,'°'));
      }
      $('simModel').onchange=()=>{selectModel();$('simulate').checked=true;chart();render()};
      const a=baseline.summary,b=baseline.adaptive.summary;
      put('compareReport','Base → adattivo · scarto mediano '+fmt(a.simulated_cm[0],2,' cm')+
        ' → '+fmt(b.simulated_cm[0],2,' cm')+' · peggioramenti oltre 1 cm '+a.worse_cm1+' → '+b.worse_cm1+
        ' · variazione RMS della prua virtuale per passo '+fmt(a.yaw_step_rms_deg,3,'°')+' → '+fmt(b.yaw_step_rms_deg,3,'°'));
    }
    selectModel();
    $('simulate').disabled=false;
    $('simulate').onchange=()=>{chart();render()};
    $('worse').onclick=()=>{
      const hit=worse.find(r=>r.t>data.times[index])||worse[0];
      $('simulate').checked=true;chart();jump(before(data.times,hit.t-1)+1);
    };
  }
  const [lat,lon]=data.route[0];
  const local=([a,b])=>[(b-lon)*111320*Math.cos(lat*rad),(a-lat)*111132];
  route=data.route.map(local);track=data.fixes.map(f=>local(f.xy));
  labels2D=persone2D.ids(window.personeGuida||[]);
  routePreview=persone2D.routeAt(route);
  recalcWarnings();
  $('nextRed').onclick=()=>jump((episodes.find(e=>e.start>index)||episodes[0]).start);
  $('personRed').onclick=()=>{
    const hits=episodes.filter(e=>e.id!=null);
    jump((hits.find(e=>e.start>index)||hits[0]).start);
  };
  $('warningChart').onclick=e=>{
    const rect=e.currentTarget.getBoundingClientRect();
    jump(before(data.times,first+(last-first)*(e.clientX-rect.left)/rect.width));
  };
  $('warningDetails').open=location.hash==='#avvisi';
  $('persistence').open=location.hash==='#persistenza';
  $('nearAudit').open=location.hash==='#vicini';
  $('otherRuns').open=location.hash==='#prove';
  const other=$('otherRows');
  other.replaceChildren();
  for(const r of window.prove777||[]){
    const tr=other.insertRow();
    for(const text of [r.prova.replace('_2026-12-17_',' · '),r.completa?'Completi':'Ridotti',
      fmt(100*r.lidar/r.frame,1,'%'),r.rossi,r.time,r.packets,r.spatial])tr.insertCell().textContent=text;
  }
  if(!other.rows.length)other.insertRow().insertCell().textContent='Esegui verifica_prove.py e analisi_777.py';
  $('spatialAudit').open=location.hash==='#spaziale';
  $('redAudit').open=location.hash==='#rossi';
  $('packetAudit').open=location.hash==='#validita';
  extent=[0,1].flatMap(k=>{
    const v=route.concat(track).map(p=>p[k]);return [Math.min(...v),Math.max(...v)];
  });
  turns=data.offsets.filter((o,i)=>o.memory?.turning&&!data.offsets[i-1]?.memory?.turning);
  $('seek').min=first;$('seek').max=last;$('number').max=data.times.length;
  $('loading').hidden=true;document.querySelector('main').hidden=false;
  // Use the entire graph width, independent of the native range thumb size.
  const scrub=e=>{
    const box=$('seek').getBoundingClientRect();
    jump(before(data.times,first+(last-first)*(e.clientX-box.left)/box.width));
  };
  $('seek').onpointerdown=e=>{
    e.preventDefault();$('seek').setPointerCapture(e.pointerId);scrub(e);
  };
  $('seek').onpointermove=e=>{if($('seek').hasPointerCapture(e.pointerId))scrub(e)};
  $('seek').oninput=e=>jump(before(data.times,+e.target.value));
  $('number').onchange=e=>{e.target.blur();jump(Math.round(+e.target.value)-1)};
  setupProjection();
  $('prev').onclick=()=>jump(index-1);$('next').onclick=()=>jump(index+1);
  $('play').onclick=play;
  $('rate').onchange=()=>{if(playing){pause();play()}};
  $('turn').disabled=!turns.length;
  document.querySelectorAll('[data-frame]').forEach(button=>{
    button.onclick=()=>{
      jump(Number(button.dataset.frame)-1);
      if(button.closest('#nearCases,#redCases'))$('frame').scrollIntoView({block:'center'});
    };
  });
  $('turn').onclick=()=>{
    const turn=turns.find(o=>o.t>data.times[index])||turns[0];
    jump(before(data.times,turn.t-1)+1);
  };
  $('zoom').onclick=()=>{$('zoom').setAttribute('aria-pressed',String(follow=!follow));render()};
  for(const id of ['memory','ends','simEnds','lane','radius','obstacles','yolo','pose','rawAxes'])$(id).onchange=render;
  $('person').onclick=()=>{
    const hits=window.personeGuida.filter(o=>($('yolo').checked&&o.boxes.length)||($('pose').checked&&o.poses.length));
    const starts=hits.filter((o,i)=>!i||o.t-hits[i-1].t>1000);
    const hit=starts.find(o=>o.frame>index)||starts[0];
    if(hit)jump(hit.frame);
  };
  window.onresize=()=>{chart();render()};
  document.onkeydown=e=>{
    if(e.target.matches('input[type=number],#sliders input,select')||e.ctrlKey||e.altKey||e.metaKey)return;
    if(e.code==='Space'){e.preventDefault();if(!e.repeat)play()}
    if(['ArrowRight','ArrowLeft'].includes(e.code)){e.preventDefault();jump(index+(e.code==='ArrowRight'?1:-1))}
  };
  const preview=location.hash==='#proiezione';
  const corridor=['#corridoio','#avvisi','#persistenza'].includes(location.hash);
  $('trackHelp').open=corridor;
  $('optics').open=preview;
  chart();jump(location.hash==='#rossi'?4377:location.hash==='#validita'?4511:location.hash==='#vicini'?7760:preview?2760:corridor?745:0);
  if(preview)$('enlarge').click();
}
window.guidaOffline=payload=>{
  if(payload.times){data=payload;init();return}
  pending.delete(payload.index);blocks.set(payload.index,payload.jpeg);
  while(blocks.size>4)blocks.delete(blocks.keys().next().value);
  if(payload.index===Math.floor(index/data.block)){showFrame();drawPeople(data.times[index])}
};
if(typeof document!=='undefined')load('dati');
