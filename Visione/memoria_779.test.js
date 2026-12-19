"use strict";
const assert=require("node:assert/strict");
const {states,count,departure}=require("./memoria_779");
const rows=[{t:0,alert:true},{t:200,alert:false},{t:1000,alert:false,boxes:[{}]},
            {t:1200,alert:false},{t:8200,alert:false}];
assert.deepEqual(states(rows,0).map(s=>s.on),[true,false,false,false,false]);
assert.deepEqual(states(rows,1).map(s=>s.memory),[false,true,true,false,false]);
assert.equal(departure(rows,200,1).remaining,800);
assert.equal(departure(rows,200,0).remaining,0);
assert.throws(()=>departure(rows,1200,3));
assert.equal(count([{t:13800,alert:true},{t:14000},{t:15000}],1),1);
assert.equal(count([{t:14000},{t:15000}],8),0);
console.log("Scadenza, avvisi isolati e intervalli verificati");
