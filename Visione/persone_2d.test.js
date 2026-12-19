"use strict";
const assert=require("node:assert/strict");
const {ids,pose,routeAt,inside,remember}=require("./persone_2d");
const box=x=>({box:[x,0,x+60,160]});
const samples=[
  {t:0,boxes:[box(10),box(200)]},
  {t:200,boxes:[box(195),box(15)]},
  {t:400,boxes:[]},
  {t:1200,boxes:[box(15)]},
  {t:2201,boxes:[box(15)]}
];
const labels=ids(samples);
assert.deepEqual([...labels.values()],[[1,2],[2,1],[],[1],[3]]);
const north=pose([0,0],0),east=pose([0,1],90);
const xy=north.world([0,3]);
assert.deepEqual(xy,[0,3.43]);
const past=[{t:0,id:1,world:xy}];
const [saved]=remember(1000,east,[],past,1000);
assert(Math.abs(saved.xy[0]+2.43)<1e-8 && Math.abs(saved.xy[1]+.43)<1e-8);
assert.equal(remember(1001,east,[],past,1000).length,0);
assert.equal(remember(1,null,[],past,1000).length,0);
assert.equal(remember(1,east,[],past,0).length,0);
assert.deepEqual(remember(100,east,[{id:1}],past,1000),[{id:1}]);
const line=routeAt([[0,0],[0,0],[0,3],[5,3]])(0,north);
assert(inside([.5,1],line,1));
assert(!inside([.51,1],line,1));
assert(inside([2,2.57],line,1));
assert(!inside([0,4],line,1));
assert(!inside([0,0],[],1));
const loop=routeAt([[0,0],[0,3],[4,3],[4,0],[0,0]]);
const second=loop(15,north),first=loop(1,north);
assert.equal(second.length,61);
assert(second.every(([x,y],i)=>Math.hypot(x-first[i][0],y-first[i][1])<1e-8));
assert.deepEqual(loop(null,north),[]);
assert.deepEqual(loop(0,null),[]);
console.log("ID, rotazione, memoria, svolta e chiusura anello verificati");
