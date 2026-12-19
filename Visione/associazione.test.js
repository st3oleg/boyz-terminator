"use strict";
const assert=require("node:assert/strict");
const associate=require("./associazione");
const {misuraPersona}=associate;
const {estimateLane,scanPoints}=require("./corsia_guida");
const {proiettaLidar,otticaIniziale}=require("./proiezione");
const lane={left:1.5,right:1.5,leftSpan:[-3,5],rightSpan:[-3,5],m:0,norm:1};
const project=scan=>proiettaLidar(scan,otticaIniziale);
const person=[{box:[260,70,380,364]}];
const cluster=(r)=>project([-3,-1,1,3].map(a=>[a,r]));
const match=(points,boxes=person,model=lane)=>associate(points,boxes,model,64);
const points=cluster(3000), far=cluster(7000);
assert.equal(match([...points,...far]).length,1);
assert(points.every(p=>p.kind==="person"));
assert(far.every(p=>p.kind==="generic"));
assert.equal(match([...points,...cluster(3600)]).length,0);
assert.equal(match(points,[...person,...person]).length,0);
assert.equal(match(points.slice(0,2)).length,0);
assert.equal(match(points,[],lane).length,0);
assert.equal(match(points,person,null).length,1);
assert.equal(match(points.slice(0,3),person,null).length,0);
const posts=project([25,26,27,28].map(a=>[a,1500/Math.sin(a*Math.PI/180)]));
assert.equal(match(posts,[{box:[500,50,630,360]}]).length,0);
assert(posts.every(p=>p.kind==="row"));
assert.equal(match([],person).length,0);
const good={...lane,quality:"buono"};
const testGroup=[-3,-2,0,2,3].map(angle=>({mm:3000,angle}));
const centered=misuraPersona(testGroup,good,0);
assert.equal(centered.position,"Davanti");
assert.equal(centered.distance,3);
assert.equal(centered.lateral,0);
assert.equal(centered.reliability,"Buona");
assert.equal(misuraPersona(testGroup,good,100).reliability,"Media");
assert.equal(misuraPersona(testGroup,good,150).reliability,"Bassa");
assert.equal(misuraPersona(testGroup,null,0).reliability,"Bassa");
assert.equal(misuraPersona(testGroup,good,201),null);
assert.equal(misuraPersona([],good,0),null);
for(const angle of [30,330]){
  const m=misuraPersona([1800,1900,2100,2200].map(mm=>({mm,angle})),good,0);
  assert.equal(m.distance,2);
  assert.equal(m.position,angle===30?"Destra":"Sinistra");
  assert(Math.abs(m.lateral-(angle===30?1:-1))<1e-8);
  assert.equal(m.reliability,"Bassa");
}
console.log("Verifiche sintetiche superate");

if(process.argv.includes("--anello")){
  global.window=global;
  const dir="./risultati/guida_164512/";
  require(dir+"persone.js");
  global.guidaOffline=d=>{
    let pos=-1;
    const levels={Buona:0,Media:0,Bassa:0};
    const counts={samples:0,yolo:0,associated:0,withoutLane:0,none:0,rows:0,other:0};
    for(const s of global.personeGuida){
      assert.equal(s.t,d.times[s.frame]);
      counts.samples++;
      while(d.offsets[pos+1]?.t<=s.t)pos++;
      const turning=pos>=0 && s.t-d.offsets[pos].t<=350 && d.offsets[pos].memory?.turning;
      const scan=d.scans[s.frame], points=project(scan);
      const model=turning?null:estimateLane(scanPoints(scan));
      const groups=match(points,s.boxes,model);
      for(const group of groups){
        const m=misuraPersona(group.members,model,0);
        assert(m.distance>0 && Math.abs(m.lateral)<=m.distance);
        levels[m.reliability]++;
        if(!model || model.error)assert.equal(m.reliability,"Bassa");
      }
      const red=points.filter(p=>p.kind==="person");
      if(!s.boxes.length){assert.equal(red.length,0);continue;}
      counts.yolo++;
      if(groups.length){
        counts.associated++;
        if(!model || model.error)counts.withoutLane++;
      }
      if(!points.length)counts.none++;
      if(!groups.length && points.length)counts.other++;
      if(points.some(p=>p.kind==="row" && s.boxes.some(({box:[x,y,r,b]})=>
        p.u>=x && p.u<=r && p.v>=y && p.v<=b)))counts.rows++;
      const expected={443:6,746:7,4114:4,2761:5}[s.frame+1];
      if(expected)assert.equal(red.length,expected);
    }
    console.log(counts,levels);
  };
  require(dir+"dati.js");
}
