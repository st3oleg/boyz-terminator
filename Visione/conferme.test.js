const test = require("node:test");
const assert = require("node:assert/strict");
const {conferme} = require("./conferme.js");

const a = [5000,0,0,100,100];
const b = [9000,200,0,300,100];
const moved = [7000,10,0,110,100];
const below = [4999,0,0,100,100];
const states = (frames, n=2) => conferme(frames.map(boxes => [0,boxes]),50,n)
    .map(items => items.map(item => item.confirmed));

test("Soglia inclusiva, conferma senza retroattività e reset dopo un buco", () => {
    assert.deepEqual(states([[a],[moved],[below],[a],[],[a]]),
        [[false],[true],[],[false],[],[false]]);
    assert.deepEqual(states([[a]],1),[[true]]);
    assert.deepEqual(states(Array(10).fill([a]),10).flat(), [...Array(9).fill(false),true]);
});
test("Riquadri distanti non si confermano a vicenda", () => {
    assert.deepEqual(states([[a],[b],[a]]),[[false],[false],[false]]);
});
test("Il riquadro precedente conferma solo la coppia con maggiore sovrapposizione", () => {
    assert.deepEqual(states([[a],[moved,a],[b,a]],3),[[false],[false,false],[false,true]]);
    assert.deepEqual(states([[a],[moved,a]]),[[false],[false,true]]);
});
test("Due classi diverse sovrapposte non si confermano tra loro", () => {
    const dog = [...a, "dog"], cat = [...a, "cat"];
    assert.deepEqual(states([[dog],[cat],[dog,cat],[cat,dog]]),
        [[false],[false],[false,true],[true,true]]);
});
