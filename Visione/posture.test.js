const test = require("node:test");
const assert = require("node:assert/strict");
const {classifica, associaPose} = require("./posture");
function punti(coords) {
    const p = Array(17).fill([0,0,0]);
    [5,11,13,15].forEach((i,j)=>p[i]=[...coords[j],0.9]);
    return p;
}
const upright = punti([[0,0],[0,100],[0,180],[0,260]]);
const seated = punti([[0,0],[0,100],[75,100],[75,180]]);
const squat = punti([[0,0],[0,100],[65,70],[10,140]]);
const lying = punti([[0,0],[100,0],[180,0],[260,0]]);
test("Quattro geometrie di prova", () => {
    assert.deepEqual([upright,seated,squat,lying].map(classifica),
        ["In piedi","Seduta","Accovacciata","Distesa"]);
});
test("Punti assenti, discordanti o poco affidabili", () => {
    const disagree = upright.slice();
    for (const i of [5,11,13,15]) disagree[i+1] = seated[i];
    const hidden = seated.slice();
    hidden[15] = [75,180,0.2];
    for (const x of [undefined,[],hidden,disagree])
        assert.equal(classifica(x),"Indeterminata");
});
test("La posa si associa una volta sola e soltanto alla persona sovrapposta", () => {
    const a = [6000,0,0,100,260,"person"];
    const b = [6000,10,0,110,260,"person"];
    const dog = [9000,0,0,100,260,"dog"];
    associaPose({frames:[[0,[dog,b,a]]],poses:[[[[0,0,100,260],upright]]]});
    assert.equal(a[6],"In piedi");
    assert.equal(b[6],"Indeterminata");
    assert.equal(dog[6],undefined);
});

const {campionaPose} = require("./posture");
const persona = (label,x=0) => [9000,x,0,x+20,50,"person",label,[]];
test("Pose al primo campione e ogni tre, con ripartenza dopo assenza", () => {
    const frames = ["Seduta","Distesa","Distesa","Distesa",null,"Seduta"]
        .map((label,i)=>[i*200,label ? [persona(label)] : []]);
    const counts = new Map();
    const out = campionaPose(frames,50,false,new Set(["Seduta","Distesa"]),counts);
    assert.deepEqual(out.map(([,b])=>b[0]?.[8]),[0,0,0,600,undefined,1000]);
    assert.equal(out[1][1][0][6],"Seduta");
    assert.equal(out[1][1][0][7],null);
    assert.equal(counts.get("Seduta"),2);
    assert.equal(frames[1][1][0][6],"Distesa");
});
test("Una seconda persona non eredita la posa, le altre classi restano visibili", () => {
    const dog = [8500,0,0,20,20,"dog"];
    const frames = [[0,[persona("Seduta")]],[200,[persona("Distesa"),persona("Distesa",5),dog]]];
    const out = campionaPose(frames,50,false,new Set(["Seduta","Indeterminata"]),new Map());
    assert.deepEqual(out[1][1].map(b=>b[6]),[undefined,"Seduta","Indeterminata"]);
    assert.deepEqual(campionaPose(frames,50,true,new Set(["Seduta"]),new Map())[1][1],[dog]);
});
