"use strict";
// Replay offline. Un abbinamento per bersaglio e fotogramma.
const spaziale=(()=>{
  function follow(previous,hits,i){
    const pairs=[];
    for(const a of previous)for(const b of hits){
      if(a.id!=null && b.id!=null && a.id!==b.id)continue;
      const dt=b.t-a.t;
      if(dt<0 || dt>220)continue;
      const d=Math.hypot(a.x-b.x,a.y-b.y);
      if(d>.18+1.8*dt/1000)continue;
      pairs.push({a,b,d});
    }
    const used=new Set(), links=new Map();
    for(const {a,b} of pairs.sort((p,q)=>p.d-q.d)){
      if(!used.has(a) && !links.has(b)){
        used.add(a);
        links.set(b,a);
      }
    }
    return hits.map(b=>{
      const a=links.get(b);
      // Stesso pacchetto, altro raggio vicino. Non avanzare né spostare la traccia.
      if(a && a.t===b.t)return {...a,id:b.id??a.id};
      return a?{...b,id:b.id??a.id,start:a.start,first:a.first,n:a.n+Number(b.t>a.t)}
              :{...b,start:i,first:b.t,n:1};
    });
  }

  function compare(rows,events,observations){
    return events.map(e=>{
      let tracks=[],missing=false,spanAt=null,earliest=Infinity,latest=-Infinity;
      const stamps=new Set();
      for(let i=e.start;i<=e.end;i++){
        const hits=observations(rows[i],i);
        if(!hits.length)missing=true;
        // Controllo intermedio senza vincoli di posizione o di identità.
        for(const hit of hits){
          stamps.add(hit.t);
          earliest=Math.min(earliest,hit.t);
          latest=Math.max(latest,hit.t);
        }
        if(spanAt===null && rows[i].t-rows[e.start].t>=200 && stamps.size>=3 && latest-earliest>=200)spanAt=i;
        tracks=follow(tracks,hits,i);
        const match=tracks.find(a=>rows[i].t-rows[a.start].t>=200 && a.t-a.first>=200 && a.n>=3);
        if(match)return {...e,at:i,match,spanAt,extra:rows[i].t-rows[e.confirmed].t};
      }
      return {...e,at:null,missing,spanAt,extra:null};
    });
  }

  function replay(rows,episodes){
    const source=window.tempiRaggi;
    if(!source || source.origin!==data.origin || source.times.length!==rows.length ||
      rows.some((r,i)=>source.times[i]!==r.t || source.stamps[i]?.length!==data.scans[i].length))return null;
    const baseline=avvisi.persistence(rows,episodes).find(p=>p.ms===200);
    return compare(rows,baseline.events,(row,i)=>{
      const points=scanPoints(data.scans[i]), hits=[],seen=new Set();
      const targets=row.people.filter(p=>p.red && !p.age).map(p=>({x:p.xy[0],y:p.xy[1],id:p.id}));
      targets.push(...row.obstacles.filter(p=>p.red));
      for(const q of targets){
        // Per una persona la misura è aggregata. Cerca il raggio più vicino.
        let j=-1,best=q.id==null?1e-6:.18;
        points.forEach((p,k)=>{
          const d=Math.hypot(q.x-p.x,q.y-p.y);
          if(d<best){j=k;best=d}
        });
        if(j<0 || seen.has(j))continue;
        seen.add(j);
        const t=source.stamps[i][j], ref=sensorPose(t);
        if(!ref || !Number.isFinite(t))continue;
        const [x,y]=ref.world([points[j].x,points[j].y]);
        hits.push({x,y,t,id:q.id});
      }
      return hits;
    });
  }
  return {follow,compare,replay};
})();
if(typeof module!=="undefined")module.exports=spaziale;
