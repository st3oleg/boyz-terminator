"use strict";
const persone2D=(()=>{
  // Associazione uno a uno dei riquadri YOLO in ordine di registrazione.
  function ids(samples){
    const result=new Map();
    let next=1, active=[];
    for(const sample of samples){
      active=active.filter(p=>sample.t-p.t<=1000);
      const pairs=[], used=new Set(), labels=[];
      sample.boxes.forEach(({box:b},i)=>{
        for(const p of active){
          const a=p.box;
          const area=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*
            Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
          const score=area/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-area);
          if(score>=.30)pairs.push({score,i,p});
        }
      });
      for(const {i,p} of pairs.sort((a,b)=>b.score-a.score)){
        if(labels[i] || used.has(p.id))continue;
        labels[i]=p.id;
        used.add(p.id);
      }
      active=active.filter(p=>!used.has(p.id));
      sample.boxes.forEach(({box},i)=>{
        labels[i]??=next++;
        active.push({box,t:sample.t,id:labels[i]});
      });
      result.set(sample,labels);
    }
    return result;
  }

  // Heading orario da nord. Origine locale al centro del LiDAR.
  function pose([e,n],heading){
    const a=heading*Math.PI/180, s=Math.sin(a), c=Math.cos(a);
    return {
      world:([x,y])=>[e+c*x+s*(y+.43),n-s*x+c*(y+.43)],
      local:([u,v])=>[c*(u-e)-s*(v-n),s*(u-e)+c*(v-n)-.43]
    };
  }
  function routeAt(route){
    const segments=[];
    let length=0;
    for(let i=1;i<route.length;i++){
      const [x,y]=route[i-1], dx=route[i][0]-x, dy=route[i][1]-y;
      const d=Math.hypot(dx,dy);
      if(!d)continue;
      segments.push({x,y,dx,dy,d,start:length});
      length+=d;
    }
    const closed=route.length>1 && route[0].every((v,i)=>v===route.at(-1)[i]);
    return (progress,ref)=>{
      if(!ref || !Number.isFinite(progress) || progress<0 || !length)return [];
      const line=[];
      for(let j=0;j<=60;j++){
        let at=progress+j/10;
        if(closed)at%=length;
        if(at>length)break;
        const seg=segments.find(o=>o.start+o.d>=at);
        if(!seg)break;
        const f=(at-seg.start)/seg.d;
        line.push(ref.local([seg.x+seg.dx*f,seg.y+seg.dy*f]));
      }
      return line;
    };
  }
  function inside([x,y],line,width){
    for(let i=1;i<line.length;i++){
      const [a,b]=line[i-1], dx=line[i][0]-a, dy=line[i][1]-b;
      const len=dx*dx+dy*dy;
      if(!len)continue;
      const t=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/len));
      if(Math.hypot(x-a-t*dx,y-b-t*dy)<=width/2)return true;
    }
    return false;
  }
  function remember(t,ref,live,past,hold){
    const seen=new Set(live.map(p=>p.id)), result=live.slice();
    if(ref)for(const p of past){
      const age=t-p.t;
      if(!p.world || age<=0 || age>hold || seen.has(p.id))continue;
      seen.add(p.id);
      result.push({id:p.id,age,xy:ref.local(p.world)});
    }
    return result;
  }
  return {ids,pose,routeAt,inside,remember};
})();
if(typeof module!=="undefined")module.exports=persone2D;
