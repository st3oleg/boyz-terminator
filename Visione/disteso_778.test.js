"use strict";
const assert=require("node:assert/strict");
const {videoAlerts}=require("./disteso_778");
const a={box:[10,20,140,50],score:80},b={box:[180,20,250,160],score:87};
function test(input){
  return videoAlerts(input.map(([t,...boxes])=>({t,boxes}))).map(r=>r.alert);
}
assert.deepEqual(test([[0,a],[200,a],[400],[600,a]]),[false,true,false,false]);
assert.deepEqual(test([[0,a],[200,b],[400,b]]),[false,false,true]);
assert.deepEqual(test([[0,a],[0,a],[160,a],[360,a]]),[false,false,false,true]);
assert.deepEqual(test([[0,a],[301,a]]),[false,false]);
assert.deepEqual(test([[0,a,b],[200,b,a]]),[false,true]);
console.log("Avvisi video verificati");
