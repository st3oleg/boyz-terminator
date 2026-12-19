"use strict";

const confrontoPersistenza=(()=>{
  let selected=200, results=[], frames=[];
  const ratings=new Map();
  function reset(){
    ratings.clear();
    results=[];
    frames=[];
    $('comparison').replaceChildren();
    $('reviewRows').replaceChildren();
    put('delayInfo','Calcolo in corso…');
  }
  function show(rows,episodes){
    frames=rows;
    results=avvisi.persistence(rows,episodes);
    $('reviewFilter').onchange=review;
    compare();
    review();
  }
  function ms(n){
    return n==null?'—':Math.round(n)+' ms';
  }
  function compare(){
    $('comparison').replaceChildren();
    const assessed=[...ratings.values()].filter(v=>v!=='unknown').length;
    for(const result of results){
      const tr=$('comparison').insertRow();
      const btn=document.createElement('button');
      btn.textContent=result.ms?fmt(result.ms/1000,2,' s'):'Immediata';
      tr.classList.toggle('active',selected===result.ms);
      btn.setAttribute('aria-pressed',String(selected===result.ms));
      btn.onclick=()=>{selected=result.ms;compare();review();};
      tr.insertCell().append(btn);
      const lost=label=>assessed?result.events.filter(e=>e.confirmed===null &&
        ratings.get(e.start)===label).length:'—';
      const total=result.events.length;
      const removed=result.removed+(total?' ('+fmt(result.removed*100/total,1,'%)'):'');
      const ids=result.events.filter(e=>e.ids.size).length;
      for(const value of [result.kept,removed,result.withId+' / '+ids,ms(result.mean),
                          ms(result.max),lost('false'),lost('real')])
        tr.insertCell().textContent=value;
      if(selected===result.ms){
        const delays=result.events.filter(e=>e.ids.size).map(e=>
          'ID '+[...e.ids].join('/')+' · '+(e.delay==null?'escluso':ms(e.delay)));
        const close=result.events.filter(e=>e.confirmed===null && frames[e.min].distance<1);
        put('delayInfo',[btn.textContent,...delays,'Esclusi sotto 1 m · '+close.length,
          'Valutati '+assessed+' / '+total].join('   |   '));
      }
    }
  }
  function link(cell,i){
    const btn=document.createElement('button');
    btn.textContent=clock(frames[i].t-frames[0].t);
    btn.onclick=()=>{
      jump(i);
      $('warningNow').scrollIntoView({block:'center'});
    };
    cell.append(btn);
  }
  function review(){
    const body=$('reviewRows'), filter=$('reviewFilter').value;
    body.replaceChildren();
    const current=results.find(r=>r.ms===selected);
    if(!current)return;
    for(const e of current.events){
      const removed=e.confirmed===null;
      if(filter==='close' && (!removed || frames[e.min].distance>=1))continue;
      if((filter==='id'&&!e.ids.size)||(filter==='kept'&&removed)||(filter==='excluded'&&!removed))continue;
      const tr=body.insertRow();
      link(tr.insertCell(),e.start);
      tr.insertCell().textContent=e.ids.size?'ID '+[...e.ids].join(', '):'LiDAR';
      const cell=tr.insertCell();
      if(removed)cell.textContent='Escluso';
      else link(cell,e.confirmed);
      tr.insertCell().textContent=ms(e.delay);
      tr.insertCell().textContent=fmt(frames[e.min].distance,2,' m');
      const select=document.createElement('select');
      select.setAttribute('aria-label','Valutazione frame '+(e.start+1));
      for(const [key,name] of [['unknown','Incerto'],['false','Falso allarme'],['real','Reale']])
        select.add(new Option(name,key));
      select.value=ratings.get(e.start)||'unknown';
      select.onchange=()=>{ratings.set(e.start,select.value);compare();};
      tr.insertCell().append(select);
    }
    if(!body.rows.length){
      const cell=body.insertRow().insertCell();
      cell.colSpan=6;cell.textContent='Nessun episodio per questo filtro.';
    }
  }
  return {reset,show};
})();
