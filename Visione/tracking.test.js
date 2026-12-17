const test = require("node:test");
const assert = require("node:assert/strict");
const {simula} = require("./simulazione");
const {traccia} = require("./tracking");
const a = [8000,0,0,100,100,"person"];
const b = [8000,200,0,300,100,"person"];
const dog = [...a.slice(0,5),"dog"];
function prova(frames, hold=1000, minimum=1, fps=0) {
    return traccia(frames, simula(frames, fps, 50, minimum), hold);
}

test("Due persone in ordine inverso e classi sovrapposte mantengono ID distinti", () => {
    const {snapshots:s} = prova([[0,[a,b,dog]],[40,[dog,b,a]],[80,[a,a]]]);
    assert.deepEqual(s[1].observed.map(x=>x.id), [3,2,1]);
    assert.deepEqual(s[2].observed.map(x=>x.id), [1,4]);
    assert.equal(s[0].observed[0].id,1);
});
test("Solo le conferme alimentano la memoria, senza colmare i buchi nei conteggi", () => {
    const frames = [[0,[a]],[40,[a]],[80,[]],[100,[a]],[120,[a]]];
    const run = simula(frames,0,50,2);
    const {snapshots:s,losses} = traccia(frames,run,1000);
    assert.deepEqual(losses,[2]);
    assert.equal(s[0].observed[0].id,undefined);
    assert.equal(s[3].missing[0].ms,40);
    assert.equal(s[4].observed[0].id,1);
    assert.equal(s[4].observed[0].recovered,true);
    assert.equal(run.total,2);
});
test("Scadenza al superamento della durata e nessun riuso di ID scaduti", () => {
    const frames = [[0,[a]],[0,[]],[1000,[]],[1001,[]],[1040,[a]]];
    const {snapshots:s} = prova(frames);
    assert.equal(s[2].missing.length,1);
    assert.equal(s[3].missing.length,0);
    assert.equal(s[3].lastExpired.id,1);
    assert.equal(s[4].observed[0].id,2);
    assert.equal(prova(frames,0).snapshots[1].expired,1);
});
test("Gli FPS simulati saltano immagini ma la scadenza usa il tempo CSV", () => {
    const frames = [[0,[a]],[200,[]],[500,[]],[800,[]],[1000,[a]]];
    const {snapshots:s,losses} = prova(frames,600,1,2);
    assert.deepEqual(losses,[2]);
    assert.equal(s[2].missing.length,1);
    assert.equal(s[3].expired,1);
    assert.equal(s[4].observed[0].id,2);
});
