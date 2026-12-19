// Algoritmo della vista dal vivo in static/telemetro.html, senza accesso al Rover.
if(typeof module!=="undefined")module.exports={estimateLane,scanPoints};
function scanPoints(scan){
    return scan.map(([a,d])=>({x:d/1000*Math.sin(a*Math.PI/180),y:d/1000*Math.cos(a*Math.PI/180),r:d/1000}));
}
function fitSide(points,sign){
    const cells=new Map();
    for(const p of points){
        if(p.x*sign<0.45 || p.x*sign>2.65 || Math.abs(p.y)>6)continue;
        cells.set(Math.round(p.y/.4)+","+Math.round(p.x/.1),p);
    }
    const pts=[...cells.values()].sort((a,b)=>a.y-b.y);
    let best=null;
    const stride=Math.max(1,Math.ceil(pts.length/24));
    for(let i=0;i<pts.length;i+=stride){
        for(let j=pts.length-1;j>i;j-=stride){
            const a=pts[i],b=pts[j];
            if(b.y-a.y<2)break;
            const m=(b.x-a.x)/(b.y-a.y), c=a.x-m*a.y;
            if(Math.abs(m)>.47 || sign*c<.55 || sign*c>2.55)continue;
            const bins=new Map();
            for(const p of pts){
                const err=Math.abs(p.x-m*p.y-c), key=Math.round(p.y/.4);
                if(err<.15 && (!bins.has(key)||bins.get(key).err>err))bins.set(key,{...p,err});
            }
            const group=[...bins.values()];
            if(group.length<3 || group[0].y>1 || group.at(-1).y< -1)continue;
            const score=group.reduce((sum,p)=>sum+1-2*p.err,0);
            if(!best || score>best.score)best={score,group};
        }
    }
    if(!best)return null;
    const g=best.group, n=g.length, span=g.at(-1).y-g[0].y;
    if(span<2)return null;
    const x=g.reduce((s,p)=>s+p.x,0)/n,y=g.reduce((s,p)=>s+p.y,0)/n;
    const xy=g.reduce((s,p)=>s+(p.x-x)*(p.y-y),0);
    const yy=g.reduce((s,p)=>s+(p.y-y)**2,0);
    return {x,y,xy,yy,n,span,group:g};
}
function estimateLane(points){
    const l=fitSide(points,-1),r=fitSide(points,1);
    if(!l||!r)return {error:!l&&!r?"Filari insufficienti":!l?"Filare SX incerto":"Filare DX incerto"};
    if(Math.abs(Math.atan(l.xy/l.yy)-Math.atan(r.xy/r.yy))>7*Math.PI/180)
        return {error:"Filari divergenti"};
    // Pendenza comune con intercette distinte. Distanze perpendicolari.
    const m=(l.xy+r.xy)/(l.yy+r.yy), norm=Math.hypot(1,m);
    const left=(m*l.y-l.x)/norm,right=(r.x-m*r.y)/norm,width=left+right;
    if(width<2.2||width>3.8||Math.min(left,right)<.5)return {error:"Geometria fuori intervallo"};
    const residual=g=>Math.sqrt(g.group.reduce((s,p)=>s+((p.x-g.x)-m*(p.y-g.y))**2,0)/g.n)/norm;
    const noise=Math.max(residual(l),residual(r));
    if(noise>.11)return {error:"Punti troppo dispersi"};
    const quality=Math.min(l.n,r.n)>=5 && Math.min(l.span,r.span)>=3 && noise<.07?"buono":"limitato";
    const extent=g=>{
        const along=g.group.map(p=>(p.y+m*p.x)/norm);
        return [Math.min(...along),Math.max(...along)];
    };
    return {left,right,width,offset:(left-right)/2,angle:-Math.atan(m)*180/Math.PI,
            m,norm,quality,sx:l.n,dx:r.n,leftSpan:extent(l),rightSpan:extent(r)};
}
function obstacleGroups(points,lane){
    if(!lane||lane.error)return [];
    const start=Math.min(lane.leftSpan[0],lane.rightSpan[0])-.5;
    const end=Math.max(lane.leftSpan[1],lane.rightSpan[1])+.5;
    const pending=points.filter(p=>{
        const lateral=(p.x-lane.m*p.y)/lane.norm, along=(p.y+lane.m*p.x)/lane.norm;
        return lateral> -lane.left+.35 && lateral<lane.right-.35 && along>=start && along<=end;
    });
    const groups=[];
    while(pending.length){
        const cluster=[pending.pop()];
        for(const p of cluster){
            for(let i=pending.length-1;i>=0;i--){
                const other=pending[i];
                if((other.x-p.x)**2+(other.y-p.y)**2<=.4**2)cluster.push(pending.splice(i,1)[0]);
            }
        }
        // Il marcatore coincide con un ritorno selezionabile.
        groups.push(cluster.reduce((a,b)=>a.r<b.r?a:b));
    }
    return groups.sort((a,b)=>a.r-b.r);
}
