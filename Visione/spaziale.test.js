"use strict";
const assert=require("node:assert/strict");
const {compare,follow}=require("./spaziale");
const hit=(t,x=0,id=null)=>({t,x,y:1,id});
function run(samples){
  const rows=samples.map((_,i)=>({t:i*100}));
  return compare(rows,[{start:0,end:rows.length-1,confirmed:2}],(_,i)=>samples[i])[0];
}
assert.equal(run([[hit(0)],[hit(100,.22)],[hit(200,.4)]]).at,2);
assert.equal(run([[hit(0)],[hit(100,1)],[hit(200,2)]]).at,null);
assert.equal(run([[hit(0,0,1)],[hit(100)],[hit(200,0,2)]]).at,null);
assert.equal(run([[hit(0)],[hit(0,.1)],[hit(200)]]).at,null);
assert.equal(run([[hit(0)],[hit(100)],[hit(100,.1)],[hit(300)]]).extra,100);
assert.equal(run([[hit(0)],[hit(100)],[hit(321)]]).at,null);
assert.equal(run([[hit(0)],[],[hit(200)]]).missing,true);
assert.equal(run([[hit(0)],[hit(100)],[hit(199)]]).at,null);
const pair=follow(follow([],[hit(0)],0),[hit(100),hit(100,.1)],1);
assert.deepEqual(pair.map(p=>p.n),[2,1]);
console.log("Persistenza spaziale verificata");
