/* Generic design for gpu-art.js: every GPU without a model design of its own
   (other NVIDIA models, AMD, ...). Must stay brand-neutral.

   Spec: card size in drawing units (W length, D height, H thickness; about
   0.62 units per mm, the same for every design), fans, shroud colours, fin
   spacing, circuit-board start (pcb.x0 > 0 = short board, open heatsink),
   8-pin sockets, backplate, I/O bracket and the front light strip.
   decorate(k) returns extra SVG for this model, by layer: under, front,
   bracket, top (shroud details, before the fans), over (after the fans), defs.
   k holds the projection helpers: P(x,y,z), pt, poly(pts,attrs), L(a,b,attrs),
   at(pts,z), id(name), url(name), cham, rounded, outline, f, cx, cy, spec.
   Axes: x along the card, y across it (y=D is the visible top edge), z up
   from the board (z=H is the fan side).

   Look: the panel's own "house" card, industrial and brand-neutral. A 2.5-slot
   body only as long as its two fans (~247 x 129 x 50 mm): a chunky raised
   graphite frame with bolts holds two square windows, one per fan, split by a
   shared middle rail; each fan sits in a square, screwed-down housing that
   fills its window. The front light strip runs in a channel cut along the
   frame (the one amber accent, widened by a second strip in the channel).
   Front edge: end blocks with bolts over a full-length fin stack, ribbed
   skirt, two 8-pin sockets at the tail. Bracket: four DisplayPorts under a
   perforated vent panel.
*/

/* Layout: frame rail, middle rail and the square fan windows set the size. */
const RAIL=6, MID=5, BAY=68, HS=32;      // HS: half size of a fan housing
const LEN=2*RAIL+2*BAY+MID;

export default {
  key:"generic", label:"GPU", W:LEN, D:BAY+2*RAIL, H:27,
  fan:{xs:[RAIL+BAY/2, LEN-RAIL-BAY/2], r:33, blades:9, shape:"wide", ring:false, hub:9, halo:false},
  shroud:{corner:8, skirt:9,
    top:["#3d3a35","#272522","#1a1917","#0e0e0d"], edge:"#5a554c",
    front:["#24221f","#121110","#060606"], side:["#1f1d1b","#0e0e0d","#050505"]},
  fins:{gap:3.3}, pcb:{x0:0}, power:{n:2, x:15},
  backplate:{t:3, c:["#5a564e","#1e1d1a"]}, bracket:{ports:4},
  led:{x0:12, x1:LEN-12},
  decorate(k){
    const {W,D,H,fan,shroud}=k.spec, cy=k.cy, poly=k.poly, L=k.L, P=k.P, f=k.f;
    const bpT=k.spec.backplate?k.spec.backplate.t:0;
    const zF=H+3, zM=H+2;                 // frame top, fan housing top
    const xm=RAIL+BAY+MID/2;              // middle of the shared rail
    const pts=a=>a.map(q=>f(q[0])+","+f(q[1])).join(" ");

    /* shading: light from the tail end (screen upper left) */
    const LX=-1, LY=-.35, LN=Math.hypot(LX,LY);
    const hex=c=>[16,8,0].map(s=>(parseInt(c.slice(1),16)>>s)&255);
    const mix=(a,b,t)=>{const A=hex(a),B=hex(b);
      return "#"+A.map((v,i)=>Math.round(v+(B[i]-v)*t).toString(16).padStart(2,"0")).join("")};
    const lit=(nx,ny)=>((nx*LX+ny*LY)/LN/Math.hypot(nx,ny)+1)/2;
    const area=p=>p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0);
    /* walls along a polygon between z0 and z1, only those that face the viewer;
       inside=true draws the walls of a hole (normals point into it) */
    const walls=(p,z0,z1,dark,light,inside=false)=>{
      const ccw=area(p)>0!==inside;
      let s="";
      p.forEach((a,i)=>{
        const b=p[(i+1)%p.length], ex=b[0]-a[0], ey=b[1]-a[1];
        const nx=ccw?ey:-ey, ny=ccw?-ex:ex;
        if(nx+ny<=.001)return;
        s+=poly([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],`fill="${mix(dark,light,lit(nx,ny))}"`);
      });
      return s;
    };
    /* a circle lying flat on the top (z) as an iso ellipse */
    const disc=(x,y,z,r,attr)=>{const q=P(x,y,z);
      return `<ellipse cx="${f(q[0])}" cy="${f(q[1])}" rx="${f(r*1.2247)}" ry="${f(r*.7071)}" ${attr}/>`};
    const bolt=(x,y,z,r=1.5)=>disc(x,y,z,r,'fill="#0c0c0b" stroke="#6f695d" stroke-width=".45"')+
      disc(x-.2,y-.2,z,r*.45,'fill="#3c3933"');
    /* a circle standing on the front face (y=D) */
    const frontCircle=(x,z,r,n=12)=>Array.from({length:n},(_,i)=>{const a=i/n*2*Math.PI;return [x+r*Math.cos(a),D+.1,z+r*Math.sin(a)]});

    /* ---- top: two recessed windows, fan housings, chunky frame ---- */
    const outer=k.cham(0,0,W,D,shroud.corner);
    const bays=[k.cham(RAIL,RAIL,RAIL+BAY,D-RAIL,4),k.cham(W-RAIL-BAY,RAIL,W-RAIL,D-RAIL,4)];
    let top="";
    for(const b of bays)top+=poly(k.at(b,H+.05),`fill="${k.url("gnfl")}"`)+walls(b,H,zF,"#0b0b0a","#35322d",true);

    /* fans in square housings screwed to the bay floor */
    const hs=HS;
    for(const fx of fan.xs){
      const sq=k.rounded(fx-hs,cy-hs,fx+hs,cy+hs,5,3);
      top+=walls(sq,H+.05,zM,"#070707","#2e2b27");
      top+=poly(k.at(sq,zM),`fill="${k.url("gnhs")}" stroke="#0a0a09" stroke-width=".4"`);
      top+=poly(k.at(sq,zM),`fill="${k.url("brush")}" opacity=".25"`);
      /* lit rim on the edges that face the tail end */
      top+=L([fx-hs,cy-hs+5,zM+.02],[fx-hs,cy+hs-5,zM+.02],'stroke="#b5ab95" stroke-width=".5" opacity=".55"');
      top+=L([fx-hs+5,cy-hs,zM+.02],[fx+hs-5,cy-hs,zM+.02],'stroke="#b5ab95" stroke-width=".45" opacity=".35"');
      top+=disc(fx,cy,zM+.02,31.7,`fill="none" stroke="${k.url("gnlp")}" stroke-width=".9"`);
      for(const [sx,sy] of [[-1,-1],[1,-1],[1,1],[-1,1]])top+=bolt(fx+sx*(hs-4.6),cy+sy*(hs-4.6),zM+.02,1.35);
    }

    /* the frame: outer walls, top with the two windows cut out, lit inner edges */
    top+=poly([[0,D,H],[W,D,H],[W,D,zF],[0,D,zF]],`fill="${k.url("gnfw")}"`)+
         poly([[W,0,H],[W,D,H],[W,D,zF],[W,0,zF]],'fill="#141312"');
    const loop=p=>"M"+pts(p.map(q=>P(q[0],q[1],zF)))+"Z";
    top+=`<path d="${loop(outer)}${bays.map(loop).join("")}" fill-rule="evenodd" fill="${k.url("gnfr")}" stroke="${shroud.edge}" stroke-width=".7"/>`;
    top+=`<path d="${loop(outer)}${bays.map(loop).join("")}" fill-rule="evenodd" fill="${k.url("brush")}" opacity=".3"/>`;
    const edge=(a,b,o)=>L([a[0],a[1],zF+.02],[b[0],b[1],zF+.02],`stroke="#d2c8b0" stroke-width=".5" opacity="${o}"`);
    for(const b of bays){
      const [x0,y0,x1,y1]=[b[7][0],b[0][1],b[2][0],b[4][1]];
      top+=edge([x1,y1-4],[x1,y0+4],.5)+edge([x0+4,y1],[x1-4,y1],.6);    // near rims of the bays catch the light
    }
    top+=edge([shroud.corner,0],[W-shroud.corner,0],.25)+edge([0,shroud.corner],[0,D-shroud.corner],.4);
    /* bolts in the frame corners and along the middle rail */
    for(const [x,y] of [[3,10],[3,D-10],[W-3,10],[W-3,D-10],[xm,3.2],[xm,cy],[xm,D-3.2]])
      top+=bolt(x,y,zF+.02,1.2);
    /* channel along the front of the frame for the light strip */
    const {x0:lx0,x1:lx1}=k.spec.led;
    top+=poly([[lx0-3,D+.03,H+.05],[lx1+3,D+.03,H+.05],[lx1+3,D+.03,H+2.3],[lx0-3,D+.03,H+2.3]],'fill="#030303"');
    top+=L([lx0-3,D+.04,H+2.3],[lx1+3,D+.04,H+2.3],'stroke="#6b655a" stroke-width=".35" opacity=".6"');
    top+=`<polygon class="ledbar" points="${[[lx0,D+.05,H+.3],[lx1,D+.05,H+.3],[lx1,D+.05,H+2],[lx0,D+.05,H+2]].map(k.pt).join(" ")}" fill="${k.url("led")}" opacity=".55"/>`;

    /* ---- front face: end blocks with bolts, ribbed skirt ---- */
    const finTop=H-shroud.skirt, yF=D+.08;
    let front="";
    for(const [a,b] of [[0,9],[W-9,W]]){
      front+=poly([[a,yF,3],[b,yF,3],[b,yF,finTop+.1],[a,yF,finTop+.1]],`fill="${k.url("gnbk")}"`);
      front+=L([a===0?b:a,yF,3.3],[a===0?b:a,yF,finTop],'stroke="#000" stroke-width=".6" opacity=".7"');
      front+=poly(frontCircle((a+b)/2,(3+finTop)/2,1.5),'fill="#0c0c0b" stroke="#6f695d" stroke-width=".4"');
    }
    for(const z of [finTop+2.4,finTop+4.8]){
      front+=L([10,yF,z],[W-10,yF,z],'stroke="#000" stroke-width=".55" opacity=".75"');
      front+=L([10,yF,z-.45],[W-10,yF,z-.45],'stroke="#5d584e" stroke-width=".3" opacity=".45"');
    }
    front+=L([4,yF,finTop+.05],[W-4,yF,finTop+.05],'stroke="#7a7466" stroke-width=".4" opacity=".5"');

    /* ---- backplate edge ---- */
    const under=L([2,D,-bpT+.35],[W-2,D,-bpT+.35],'stroke="#cfc5ad" stroke-width=".35" opacity=".3"');

    /* ---- bracket: four DisplayPorts under a perforated vent panel ---- */
    const bx=W+2, by0=5, by1=D-5, bz0=-bpT-1, bz1=H+5, xb=bx+.12;
    const face=p=>p.map(([y,z])=>[xb,y,z]);
    let bracket=poly([[bx,by0,bz0],[bx,by1,bz0],[bx,by1,bz1],[bx,by0,bz1]],`fill="${k.url("gnbr")}" stroke="#6a6458" stroke-width=".6"`);
    const pw=10.5, gap=(by1-by0-8-4*pw)/3;
    for(let i=0;i<4;i++){
      const y=by0+4+i*(pw+gap), z0=1.4, z1=7.2, c=1.6;
      bracket+=poly(face([[y-.9,z0-.9],[y+pw+.9,z0-.9],[y+pw+.9,z1+.9],[y-.9,z1+.9]]),'fill="#2b2925" stroke="#4c483f" stroke-width=".3"');
      bracket+=poly(face([[y,z0],[y+pw-c,z0],[y+pw,z0+c],[y+pw,z1],[y,z1]]),'fill="#030303"');
      bracket+=poly(face([[y+2,(z0+z1)/2-.5],[y+pw-2,(z0+z1)/2-.5],[y+pw-2,(z0+z1)/2+.5],[y+2,(z0+z1)/2+.5]]),'fill="#46423b"');
    }
    const vent=[[by0+3,11],[by1-3,11],[by1-3,bz1-2.5],[by0+3,bz1-2.5]];
    bracket+=poly(face(vent),'fill="#1a1917" stroke="#0a0a09" stroke-width=".5"');
    bracket+=poly(face(vent),`fill="${k.url("gnbh")}"`);
    bracket+=poly([[bx,by0+2,bz1],[bx,by1-2,bz1],[bx+1.6,by1-4,bz1],[bx+1.6,by0+4,bz1]],'fill="#8a8273" opacity=".6"');

    /* ---- defs: gradients, perforation patterns laid in the iso planes ---- */
    const ob=P(bx+.12,0,0), U=P(1,0,0)[0]-P(0,0,0)[0], Vv=P(1,0,0)[1]-P(0,0,0)[1];
    /* hex-staggered holes; a lighter crescent on the far side shows the hole's wall */
    const holes=(r,c)=>[[1.75,1.5],[0,4.5],[3.5,4.5]].map(([x,y])=>
      `<circle cx="${x}" cy="${y}" r="${r}" fill="#4a463e"/><circle cx="${x+.3}" cy="${y+.3}" r="${r}" fill="${c}"/>`).join("");
    const defs=`
      <pattern id="${k.id("gnbh")}" patternUnits="userSpaceOnUse" width="3.5" height="6"
        patternTransform="matrix(${f(-U)} ${f(Vv)} 0 -1 ${f(ob[0])} ${f(ob[1])})">${holes(1.05,"#030303")}</pattern>
      <linearGradient id="${k.id("gnfr")}" x1="0" y1="0" x2=".8" y2="1">
        <stop offset="0" stop-color="#57534a"/><stop offset=".35" stop-color="#36332e"/>
        <stop offset="1" stop-color="#1a1917"/></linearGradient>
      <linearGradient id="${k.id("gnfl")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#121110"/><stop offset="1" stop-color="#060606"/></linearGradient>
      <linearGradient id="${k.id("gnhs")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#3a3732"/><stop offset=".5" stop-color="#24221f"/>
        <stop offset="1" stop-color="#121110"/></linearGradient>
      <linearGradient id="${k.id("gnlp")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#050505"/><stop offset=".5" stop-color="#2a2824"/>
        <stop offset="1" stop-color="#a39a85"/></linearGradient>
      <linearGradient id="${k.id("gnfw")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#2c2a26"/><stop offset="1" stop-color="#151413"/></linearGradient>
      <linearGradient id="${k.id("gnbk")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#2a2825"/><stop offset="1" stop-color="#0c0c0b"/></linearGradient>
      <linearGradient id="${k.id("gnbr")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#6c665a"/><stop offset=".5" stop-color="#36332e"/>
        <stop offset="1" stop-color="#141312"/></linearGradient>`;
    return {defs, under, front, top, bracket};
  },
};
