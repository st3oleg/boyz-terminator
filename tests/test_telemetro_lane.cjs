const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"../static/telemetro.html"),"utf8");
const source=html.split('<script id="lane-model">')[1].split('</script>')[0];
const estimate=new Function(source+"\nreturn estimateLane;")();
const compare=new Function(source+"\nreturn compareOffsets;")();
const fix={offset_m:-.03,angle_deg:0,fix_age_ms:80,progress_m:12};
const lane={offset:.1,angle:0};
assert.equal(compare(lane,fix).delta,.13);
assert.equal(compare(lane,{...fix,offset_m:.1}).delta,0);
for(const bad of [null,{error:"stop"},{...fix,fix_age_ms:301},{...fix,angle_deg:12}]){
    assert.ok(compare(lane,bad).error);
    assert.equal(compare(lane,bad).delta,undefined);
}
assert.equal(compare({error:"assente"},fix).rtk,-.03);
assert.equal(compare({error:"assente"},fix).delta,undefined);
function row(d,m=0){
    return [-3,-2,-1,0,1,2,3].map(y=>({x:d*Math.hypot(1,m)+m*y,y}));
}
const obstacles=new Function(source+"\nreturn obstacleGroups;")();
const borders=[...row(-1.5),...row(1.5).slice(0,5)];
const corridor=estimate(borders);
assert.deepEqual(corridor.leftSpan,[-3,3]);
assert.deepEqual(corridor.rightSpan,[-3,1]);
const rear={x:0,y:-1.6,r:1.6},front={x:0,y:2,r:2};
const returns=[...borders,rear,{x:.18,y:-1.65,r:1.66},front,
    {x:1.3,y:.1,r:1.31},{x:0,y:5,r:5},{x:-4.5,y:1,r:4.61}];
assert.deepEqual(obstacles(returns,corridor),[rear,front]);
assert.deepEqual(obstacles(returns,estimate([])),[]);
const rotated=estimate([...row(-1.5,.2),...row(1.5,.2)]);
const inner={x:1.35,y:2.5,r:2.84};
assert.deepEqual(obstacles([inner,{x:-1,y:2.5,r:2.69}],rotated),[inner]);
for(const [width,offset,m] of [[3,0,0],[2.65,.18,.1],[3.5,-.22,-.12]]){
    const sample=estimate([...row(-width/2-offset,m),...row(width/2-offset,m),
        ...row(-4.5),...row(4.5),{x:0,y:4.78},{x:.83,y:1.9}]);
    assert.ok(Math.abs(sample.offset-offset)<1e-6);
    assert.ok(Math.abs(sample.width-width)<1e-6);
    assert.ok(Math.abs(sample.angle+Math.atan(m)*180/Math.PI)<1e-6);
}
for(const points of [[],row(-1.5),[...row(-1.5),...row(1.5).slice(2,4)],
    [...row(-1.5),...row(1.5,.25)],[...row(-2.2),...row(2.2)]]){
    assert.ok(estimate(points).error);
}
console.log("Test geometria corsia OK");

// Prova facoltativa su pacchetti COIN-D6 registrati. Una finestra ogni 200 ms.
for(const file of process.argv.slice(2)){
    const packets=fs.readFileSync(file,"utf8").trim().split(/\r?\n/).map(s=>JSON.parse(s));
    const start=packets[0].timestamp, valid=[],csv=["t_s,sx_m,dx_m,larghezza_m,scarto_m,angolo_gradi,supporto"];
    let i=0;
    for(let tick=1;start+tick/5<=packets.at(-1).timestamp;tick++){
        const t=start+tick/5,rays=new Map();
        while(i<packets.length && packets[i].timestamp<=t){
            const packet=packets[i++];
            if(packet.timestamp<t-.15)continue;
            for(const [a,d] of packet.samples)rays.set(Math.round(a*2)%720,[a,d]);
        }
        const points=[...rays.values()].filter(([,d])=>d>80).map(([a,d])=>({
            x:d/1000*Math.sin(a*Math.PI/180),y:d/1000*Math.cos(a*Math.PI/180)
        }));
        const v=estimate(points);
        if(!v.error)valid.push(v);
        csv.push([tick/5,...[v.left,v.right,v.width,v.offset,v.angle].map(x=>x?.toFixed(4)),v.error||v.quality].join(","));
    }
    const median=f=>valid.map(f).sort((a,b)=>a-b)[Math.floor(valid.length/2)]?.toFixed(3);
    const name=path.basename(path.dirname(file));
    console.log(name,valid.length,csv.length-1,median(v=>v.width),median(v=>Math.abs(v.offset)));
    fs.writeFileSync(path.join("Visione/risultati","corsia_"+name+".csv"),csv.join("\n"));
}
