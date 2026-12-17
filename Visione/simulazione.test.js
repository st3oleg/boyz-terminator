const test = require("node:test");
const assert = require("node:assert/strict");
const {campiona, simula} = require("./simulazione");
const frames = times => times.map(t => [t, [[5000,0,0,100,100]]]);

test("Tempi ripetuti e scadenze perse non duplicano i campioni", () => {
    const f = frames([10,10,50,210,210,1010,1030,1210]);
    assert.deepEqual(campiona(f,0),[0,1,2,3,4,5,6,7]);
    assert.deepEqual(campiona(f,5),[0,3,5,7]);
    assert.deepEqual(campiona(f,30),[0,2,3,5,7]);
});
test("Conferma solo sui campioni selezionati e reset al campione vuoto", () => {
    const f = frames([0,40,520,1000,1520]);
    f[1][1] = [];
    f[3][1] = [];
    const run = simula(f,2,50,2);
    assert.deepEqual(run.indices,[0,2,3,4]);
    assert.equal(run.first,520);
    assert.equal(run.total,1);
    assert.equal(run.pending,2);
    assert.equal(simula(f,0,50,2).first,null);
});
test("Su un secondo regolare include la scadenza finale senza deriva", () => {
    for (const fps of [1,2,5,10,15,30]) {
        const f = frames(Array.from({length:1001},(_,i) => i));
        assert.deepEqual(campiona(f,fps),Array.from({length:fps+1},(_,i)=>Math.ceil(i*1000/fps)));
    }
});
