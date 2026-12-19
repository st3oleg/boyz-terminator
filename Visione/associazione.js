"use strict";

// Le coordinate restano nel riferimento del LiDAR, anche regolando la camera.
function associaRitorni(points, boxes, lane, fov) {
  const valid = lane && !lane.error;
  const focal = 320/Math.tan(fov*Math.PI/360);
  const candidates = boxes.map(()=>[]);
  const groups = [];
  for (const p of points) {
    p.kind = "generic";
    const r=p.mm/1000, a=p.angle*Math.PI/180;
    const x=r*Math.sin(a), y=r*Math.cos(a);
    if (valid) {
      const across=(x-lane.m*y)/lane.norm, along=(y+lane.m*x)/lane.norm;
      const side=across<0 ? lane.leftSpan : lane.rightSpan;
      const gap=across<0 ? lane.left+across : lane.right-across;
      if (Math.abs(gap)<=.20 && along>=side[0]-.5 && along<=side[1]+.5)
        p.kind="row";
      // Lascia una fascia incerta fra la fila e i possibili ostacoli.
      if (gap<.30) continue;
    }
    const hits=[];
    boxes.forEach(({box:[l,t,right,b]},i)=>{
      if (p.u>=l && p.u<=right && p.v>=t && p.v<=b) hits.push(i);
    });
    if (hits.length===1) candidates[hits[0]].push({p,x,y,r});
  }

  for (const [i,list] of candidates.entries()) {
    const [l,t,right,b]=boxes[i].box, w=right-l, h=b-t;
    if (w<=0 || h<w || t<=1 || b>=479) continue;
    // Componenti connesse sul piano della scansione, non sulle coordinate video.
    const options=[];
    while (list.length) {
      const cluster=[list.pop()];
      for (const c of cluster) {
        for (let j=list.length-1;j>=0;j--) {
          if (Math.hypot(c.x-list[j].x,c.y-list[j].y)<=.25)
            cluster.push(list.splice(j,1)[0]);
        }
      }
      if (cluster.length<(valid?3:4)) continue;
      const xs=cluster.map(c=>c.p.u);
      const span=Math.max(...xs)-Math.min(...xs);
      const mid=(Math.max(...xs)+Math.min(...xs))/2;
      if (Math.abs(mid-(l+right)/2)>w*(valid ? .30:.20) || span<w*.12) continue;
      const ranges=cluster.map(c=>c.r);
      if (Math.max(...ranges)-Math.min(...ranges)>.45) continue;
      const diameter=Math.max(...cluster.flatMap(c=>cluster.map(d=>Math.hypot(c.x-d.x,c.y-d.y))));
      if (diameter<.10 || diameter>.85) continue;
      // Compatibilità prospettica grossolana con una figura verticale intera.
      const apparentHeight=cluster.reduce((s,c)=>s+c.p.depth,0)/cluster.length*h/focal;
      if (apparentHeight<(valid ? .95:1.2) || apparentHeight>(valid?2.45:2.2)) continue;
      options.push(cluster);
    }
    if (options.length!==1) continue;
    const members=options[0].map(c=>c.p);
    for (const p of members) p.kind="person";
    groups.push({boxIndex:i, members});
  }
  return groups;
}
// Stima sulla superficie osservata. L'asse longitudinale passa per il LiDAR.
function misuraPersona(members,lane,ageMs){
  if(members.length<3 || !Number.isFinite(ageMs) || ageMs<0 || ageMs>200 ||
     members.some(p=>!Number.isFinite(p.mm)||p.mm<=80||!Number.isFinite(p.angle)))return null;
  function median(values){
    values.sort((a,b)=>a-b);
    const n=values.length;
    return (values[Math.floor((n-1)/2)]+values[Math.floor(n/2)])/2;
  }
  const ranges=members.map(p=>p.mm/1000);
  const distance=median(ranges);
  const lateral=median(members.map(p=>p.mm/1000*Math.sin(p.angle*Math.PI/180)));
  const spread=ranges.at(-1)-ranges[0];
  const position=Math.abs(lateral)<=.15?'Davanti':lateral<0?'Sinistra':'Destra';
  let reliability='Media';
  if(!lane || lane.error || ageMs>120 || members.length<4 || spread>.25)reliability='Bassa';
  else if(lane.quality==='buono' && ageMs<=80 && members.length>=5 && spread<=.15)
    reliability='Buona';
  return {distance,lateral,position,reliability,spread,count:members.length};
}
if(typeof module!=="undefined"){
  module.exports=associaRitorni;
  module.exports.misuraPersona=misuraPersona;
}
