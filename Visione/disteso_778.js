"use strict";
// Canale video autonomo. La forma del riquadro non determina la postura.
const persone=require("./persone_2d.js");
function videoAlerts(samples){
  const labels=persone.ids(samples);
  let live=new Map(),last=-Infinity;
  return samples.map(sample=>{
    if(sample.t<=last || sample.t-last>300)live.clear();
    const next=new Map();
    const boxes=sample.boxes.map((b,i)=>{
      const id=labels.get(sample)[i],since=live.get(id)??sample.t;
      next.set(id,since);
      const [x,y,r,d]=b.box;
      return {...b,id,wide:r-x>d-y,alert:sample.t-since>=200};
    });
    last=sample.t;
    live=next;
    return {...sample,boxes,alert:boxes.some(b=>b.alert)};
  });
}
function report(samples){
  const rows=samples.filter(s=>s.t>=14000 && s.t<=26600);
  const hits=rows.filter(s=>s.boxes.length), alerts=rows.filter(s=>s.alert);
  return {total:rows.length,hits:hits.length,wide:rows.filter(s=>s.boxes.some(b=>b.wide)).length,
    alerts:alerts.length,first:hits[0]?.t??null,confirmed:alerts[0]?.t??null};
}
module.exports={videoAlerts,report};
if(require.main===module){
  const fs=require("node:fs"),dir=__dirname+"/risultati/disteso_778/";
  const raw=JSON.parse(fs.readFileSync(dir+"rilevamenti.json","utf8")),runs={};
  const csv=["risoluzione;frame;tempo_ms;intervallo_disteso;riquadri;orizzontali;id_avviso;avviso_video"];
  for(const [size,samples] of Object.entries(raw)){
    const rows=videoAlerts(samples),stats=report(rows);
    runs[size]={rows,stats};
    console.log(size,stats);
    for(const s of rows)csv.push([size,s.frame+1,s.t,Number(s.t>=14000&&s.t<=26600),s.boxes.length,
      s.boxes.filter(b=>b.wide).length,s.boxes.filter(b=>b.alert).map(b=>b.id).join("|"),Number(s.alert)].join(";"));
  }
  fs.writeFileSync(dir+"confronto.csv","\ufeff"+csv.join("\r\n"));
  fs.writeFileSync(dir+"confronto.js","window.prove778="+JSON.stringify(runs)+";\n");
}
