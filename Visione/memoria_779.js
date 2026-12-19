"use strict";
// Stato dell'avviso video. Nessuna previsione di posizione o di identità.
const memoriaVideo=(()=>{
  const durations=[0,1,3,5,8];
  function states(rows,seconds){
    let last=null;
    return rows.map(s=>{
      if(s.alert)last=s.t;
      const age=last===null?Infinity:s.t-last;
      const memory=!s.alert && seconds>0 && age>=0 && age<=seconds*1000;
      return {age,memory,on:s.alert||memory};
    });
  }
  function count(rows,seconds){
    const status=states(rows,seconds);
    return rows.filter((s,i)=>s.t>=14000 && s.t<=26600 && status[i].on).length;
  }
  function departure(rows,exit,seconds){
    if(!rows.some(s=>s.t===exit)||rows.at(-1).t<exit+8000)
      throw Error("Finestra di uscita incompleta");
    const last=rows.filter(s=>s.alert && s.t<exit).at(-1)?.t;
    const newAlerts=rows.filter(s=>s.alert && s.t>=exit && s.t<=exit+8000).length;
    return {last,remaining:last==null?null:Math.max(0,last+1000*seconds-exit),newAlerts};
  }
  return {states,count,departure,durations};
})();
if(typeof module!=="undefined")module.exports=memoriaVideo;

if(typeof require!=="undefined" && require.main===module){
  const fs=require("node:fs"),root=__dirname+"/risultati/disteso_778/";
  const {videoAlerts}=require("./disteso_778");
  const read=file=>JSON.parse(fs.readFileSync(root+file+".json","utf8"));
  const cases={Disteso:{exit:30200,runs:read("rilevamenti")},...read("uscite")};
  const csv=["prova;larghezza_px;memoria_s;uscita_ms;ultima_conferma_ms;residuo_ms;nuove_conferme_8s;campioni_tratto_disteso"];
  const results=[];
  for(const [name,{exit,runs}] of Object.entries(cases)){
    for(const [size,samples] of Object.entries(runs)){
      const rows=videoAlerts(samples),delays=[];
      for(const seconds of memoriaVideo.durations){
        const {last,remaining,newAlerts}=memoriaVideo.departure(rows,exit,seconds);
        const count=name==="Disteso"?memoriaVideo.count(rows,seconds):null;
        csv.push([name,size,seconds,exit,last,remaining,newAlerts,count].join(";"));
        if(newAlerts)console.warn("Nuove conferme dopo uscita",name,size,newAlerts);
        delays.push(remaining);
      }
      results.push({name,size,exit,delays});
    }
  }
  fs.writeFileSync(root+"memoria.csv","\ufeff"+csv.join("\r\n"));
  fs.writeFileSync(root+"memoria.js","window.uscite779="+JSON.stringify(results)+";\n");
}
