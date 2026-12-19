"use strict";

function provaValidita(rows,episodes,width,hold,level){
  const variant={scans:new Map(),cache:new Map()};
  const affected=new Set();
  for(const [key,bad] of Object.entries(window.validitaLidar.masks)){
    const i=Number(key);
    const skip=new Set(bad.filter(([,flag])=>flag>=level).map(([j])=>j));
    if(!skip.size)continue;
    variant.scans.set(i,data.scans[i].filter((_,j)=>!skip.has(j)));
    for(let j=i;j<rows.length && rows[j].t-rows[i].t<=hold;j++)affected.add(j);
  }
  const filtered=rows.slice();
  for(const i of affected)filtered[i]=warningAt(i,width,hold,variant);
  const report=avvisi.summarize(filtered);
  const persisted=avvisi.persistence(filtered,report.episodes).find(p=>p.ms===200);
  const missing=[],shorter=[],late=[];
  for(const e of episodes){
    let n=0,firstRed=null;
    for(let j=e.start;j<=e.end;j++){
      if(filtered[j].level===2){
        n++;
        firstRed??=j;
      }
    }
    if(!n)missing.push(e.start);
    else if(n<e.end-e.start+1)shorter.push(e.start);
    if(n && firstRed!==e.start)late.push(filtered[firstRed].t-rows[e.start].t);
  }
  const added=report.episodes.filter(e=>!rows.slice(e.start,e.end+1).some(r=>r.level===2));
  return {missing,shorter,late,added:added.length,total:report.episodes.length,
    frames:variant.scans.size,kept:persisted.kept,
    ids:report.episodes.filter(e=>e.ids.size).length,branch:filtered[7760]?.level===2};
}

function mostraValidita(rows,episodes,width,hold){
  const diag=window.validitaLidar;
  if(!diag || diag.origin!==data.origin || diag.frames!==rows.length){
    put("validityResults","Dati mancanti o non allineati. Esegui validita_lidar.py.");
    return;
  }
  const tests=[2,1].map(level=>provaValidita(rows,episodes,width,hold,level));
  const root=$('validityResults'), counts=diag.counts;
  root.replaceChildren();
  function note(text){
    const p=document.createElement('p');p.textContent=text;root.append(p);
  }
  note(counts.packets.toLocaleString('it-IT')+' pacchetti · '+counts.single.toLocaleString('it-IT')+
    ' con un solo raggio, senza verifica del passo. Confronto separato dalla barra e dal video originali.');
  const wrap=document.createElement('div'),table=document.createElement('table');
  wrap.className='scrollTable';wrap.append(table);root.append(wrap);
  const header=table.createTHead().insertRow();
  for(const name of ['Controllo','Sospetti','Frame modificati','Rossi','Con ID','Ramo 07:51','Rossi dopo 0,20 s']){
    const th=document.createElement('th');th.textContent=name;header.append(th);
  }
  const body=table.createTBody();
  function row(name,n,r){
    const tr=body.insertRow();
    for(const v of [name,n,r.frames,r.total,r.ids,r.branch?'Rosso':'Non rosso',r.kept])
      tr.insertCell().textContent=v;
  }
  row('Originale','—',{frames:0,total:episodes.length,ids:episodes.filter(e=>e.ids.size).length,
    branch:rows[7760]?.level===2,kept:avvisi.persistence(rows,episodes).find(p=>p.ms===200).kept});
  const names=['Prudente','Esteso'];
  tests.forEach((test,i)=>{
    row(names[i],i?counts.broad:counts.strong,test);
    note(names[i]+' · '+test.missing.length+' episodi esclusi, '+test.shorter.length+
      ' accorciati, '+test.late.length+' con inizio posticipato, '+test.added+' nuovi senza sovrapposizione.');
    for(const idx of test.missing){
      const e=episodes.find(e=>e.start===idx), btn=document.createElement('button');
      btn.textContent=clock(rows[idx].t-first)+' · '+fmt(rows[e.min].distance,2,' m');
      btn.onclick=()=>{jump(e.min);$('frame').scrollIntoView({block:'center'});};
      root.append(btn);
    }
  });
  note('Le esclusioni indicano avvisi sensibili al filtro. Non dimostrano un falso allarme. Il ramo è verificato al frame 7761 prima della persistenza.');
}
