"use strict";
// Coordinate LiDAR in metri, x a destra, z verso prua. Immagine 640×480.
function proiettaLidar(scan, config) {
  const rad=Math.PI/180, f=320/Math.tan(config.fov*rad/2);
  const a=config.yaw*rad, b=config.pitch*rad, r=config.roll*rad;
  const points=[];
  for(const [angle,mm] of scan) {
    if(!(mm>80 && mm<=config.range*1000))continue;
    const x=mm/1000*Math.sin(angle*rad)-config.right/100;
    const z=mm/1000*Math.cos(angle*rad)-config.forward/100;
    const lateral=x*Math.cos(a)-z*Math.sin(a);
    const along=x*Math.sin(a)+z*Math.cos(a);
    const down=-config.height/100;
    const depth=along*Math.cos(b)+down*Math.sin(b);
    if(depth<=0)continue;
    const vertical=down*Math.cos(b)-along*Math.sin(b);
    const u=320+f*(lateral*Math.cos(r)+vertical*Math.sin(r))/depth;
    const v=240+f*(vertical*Math.cos(r)-lateral*Math.sin(r))/depth;
    if(u>=0 && u<640 && v>=0 && v<480)points.push({u,v,angle,mm,depth});
  }
  return points;
}

const otticaIniziale={fov:64,yaw:0,pitch:2.5,roll:0,right:0,forward:0,height:3,range:10};
if(typeof module!=="undefined")module.exports={proiettaLidar,otticaIniziale};
