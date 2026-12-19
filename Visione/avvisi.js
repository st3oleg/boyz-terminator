"use strict";
// Simulazione sul piano LiDAR. Nessuna interfaccia verso gli attuatori.
const avvisi=(()=>{
  function evaluate(tracks,points,line,width,unknown,inside){
    let level=0, reason="Nessuna interferenza rilevata", distance=Infinity, id=null;
    function warn(n,label,r=Infinity,target=null){
      if(n>level || (n===level && r<distance)){
        level=n; reason=label; distance=r; id=target;
      }
    }
    if(!points.some(p=>p.y>=0))warn(1,"LiDAR senza ritorni anteriori");
    if(line.length<2)warn(1,"Corridoio non disponibile");
    if(unknown)warn(1,unknown);
    const people=tracks.map(p=>{
      const r=Math.hypot(...p.xy), hit=p.xy[1]>=0 && inside(p.xy,line,width);
      const red=!p.age && hit && r<=3;
      if(r<=6)warn(red?2:1,(p.age?"Memoria":"Persona?")+" #"+p.id+
        (line.length<2?"":hit?" in fascia":" fuori fascia"),r,p.id);
      return {...p,r,hit,red};
    });
    // Verifica anche ritorni senza riquadro, inclusi quelli in svolta.
    const candidates=points.filter(p=>p.y>=0 && p.r<=6 && inside([p.x,p.y],line,width));
    const obstacles=[];
    while(candidates.length){
      const group=[candidates.pop()];
      for(const a of group){
        for(let i=candidates.length-1;i>=0;i--){
          const b=candidates[i];
          if((a.x-b.x)**2+(a.y-b.y)**2<=.30**2)group.push(candidates.splice(i,1)[0]);
        }
      }
      const p=group.reduce((a,b)=>a.r<b.r?a:b);
      const red=group.length>=2 && p.r<=3;
      const owner=people.find(q=>!q.age && q.hit && Math.hypot(p.x-q.xy[0],p.y-q.xy[1])<=.4);
      if(owner && red){
        owner.red=true;
        warn(2,"Ritorni presso ID "+owner.id,p.r,owner.id);
        continue;
      }
      if(owner)continue;
      warn(red?2:1,group.length>=2?"Ostacolo LiDAR in fascia":"Ritorno isolato in fascia",p.r);
      obstacles.push({...p,red});
    }
    return {level,reason,distance,id,people,obstacles};
  }

  // Episodi di rosso continuo. Il preavviso richiede lo stesso ID senza interruzioni.
  function summarize(rows){
    let active=null, since=new Map();
    const episodes=[], durations=[0,0,0];
    rows.forEach((row,i)=>{
      if(i && row.t-rows[i-1].t>300)since.clear();
      const next=new Map();
      for(const p of row.people){
        if(p.r<=6)next.set(p.id,since.get(p.id)??i);
      }
      since=next;
      if(row.level!==2)active=null;
      else{
        if(!active || row.t-rows[i-1].t>300){
          const first=row.id==null?i:since.get(row.id);
          active={start:i,first,end:i,min:i,id:row.id,ids:new Set()};
          episodes.push(active);
        }
        active.end=i;
        if(row.id!=null)active.ids.add(row.id);
        const target=row.people.find(p=>p.id===active.id && !p.age);
        if(target && (!active.closest || target.r<active.closest.r))
          active.closest={r:target.r,i};
        if(row.distance<rows[active.min].distance)active.min=i;
      }
      if(i+1<rows.length)durations[row.level]+=rows[i+1].t-row.t;
    });
    return {episodes,durations};
  }
  // Conferma al primo campione ancora rosso dopo la soglia, senza retrodatare.
  function persistence(rows,episodes=summarize(rows).episodes){
    return [0,100,200,300,500].map(ms=>{
      const events=episodes.map(e=>{
        const start=rows[e.start].t;
        let i=e.start;
        while(i<=e.end && rows[i].t-start<ms)i++;
        const confirmed=i<=e.end?i:null;
        return {...e,confirmed,delay:confirmed===null?null:rows[i].t-start};
      });
      const kept=events.filter(e=>e.confirmed!==null);
      const delays=kept.map(e=>e.delay);
      return {ms,events,kept:kept.length,removed:events.length-kept.length,
        withId:kept.filter(e=>e.ids.size).length,
        mean:delays.length?delays.reduce((s,n)=>s+n,0)/delays.length:null,
        max:delays.length?Math.max(...delays):null};
    });
  }
  return {evaluate,summarize,persistence};
})();
if(typeof module!=="undefined")module.exports=avvisi;
