"use strict";
// Esegue le stesse funzioni del player in un contesto separato per ciascun video.
const fs=require("node:fs"), vm=require("node:vm");
const context=vm.createContext({window:{}, input:JSON.parse(fs.readFileSync(0,"utf8"))});
for(const name of ["corsia_guida","proiezione","associazione","persone_2d","avvisi","spaziale","guida"])
  vm.runInContext(fs.readFileSync(__dirname+"/"+name+".js","utf8"),context,{filename:name});
function analyze(){
  data=input;
  window.personeGuida=data.samples;
  window.tempiRaggi=data;
  const [lat,lon]=data.route[0];
  const local=([a,b])=>[(b-lon)*111320*Math.cos(lat*rad),(a-lat)*111132];
  track=data.fixes.map(f=>local(f.xy));
  labels2D=persone2D.ids(data.samples);
  routePreview=data.full?persone2D.routeAt(data.route.map(local)):
    (_,ref)=>ref?[[0,0],[0,6]]:[];
  const rows=data.times.map((t,i)=>warningAt(i,1,1000));
  const results=spaziale.replay(rows,avvisi.summarize(rows).episodes);
  const pts=i=>i===null?null:rows[i].t-data.times[0];
  const events=results.map(e=>({start:pts(e.start),end:pts(e.end),time:pts(e.confirmed),
    packets:pts(e.spanAt),spatial:pts(e.at),extra:e.extra,id:e.match?.id??null,
    distance:rows[e.min].distance,missing:!!e.missing}));
  const video=data.samples.map(s=>{
    const i=s.frame;
    const projected=proiettaLidar(data.scans[i],optics);
    const wide=s.boxes.filter(({box:[l,t,r,b]})=>r-l>b-t);
    return {t:pts(i),frame:i+1,boxes:s.boxes.length,wide:wide.length,
      inside:projected.filter(p=>wide.some(({box:[l,t,r,b]})=>p.u>=l&&p.u<=r&&p.v>=t&&p.v<=b)).length,
      associated:positions(i).length,red:rows[i].level===2};
  });
  return {events,video,frames:rows.length,pose:rows.filter(r=>sensorPose(r.t)).length,
    lidar:rows.filter((_,i)=>data.scans[i].length).length,full:data.full};
}
console.log(JSON.stringify(vm.runInContext("("+analyze.toString()+")()",context)));
