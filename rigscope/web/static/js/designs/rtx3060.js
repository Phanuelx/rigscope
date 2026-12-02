/* RTX 3060 design for gpu-art.js (this file owns the whole design).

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

   Look: mid-size 2-slot card in graphite plastic (the 3090 is the metal
   one): two fans in faceted octagon bezels (funnel facets lit from the tail
   end), a raised hourglass brace between them shaped as a shallow V with an
   amber slit along the bottom, angled end caps with diagonal grooves, shroud
   wings with diagonal cuts over the fin stack, a bevel along the skirt, one
   8-pin at the tail, light backplate, bracket with 3 DP + 1 HDMI and
   slanted vents.
*/

/* Fan screen radius r maps to a world circle of r/1.2247 (the renderer draws
   fans as screen ellipses), so the fan opening (r+4) is ~31 units here. */
const POD={ax:34, axIn:32, ay:34, d:53.5};   // octagon bezel: |dx|<=ax (axIn toward the other fan), |dy|<=ay, |dx|+|dy|<=d

export default {
  key:"rtx3060", label:"RTX 3060", match:/\b3060\b/i,
  W:150, D:74, H:24,
  fan:{xs:[40,110], r:34, blades:9, shape:"narrow", ring:false, hub:8.5, halo:false},
  shroud:{corner:6, skirt:8,
    top:["#4f4b44","#2f2d29","#1c1b19","#0f0f0e"], edge:"#6b6559",
    front:["#25231f","#121110","#060606"], side:["#201e1b","#0e0e0d","#050505"]},
  fins:{gap:3.6}, pcb:{x0:0}, power:{n:1, x:27},
  backplate:{t:2.5, c:["#9a9385","#45413a"]}, bracket:{ports:4},
  led:{x0:53, x1:97},
  decorate(k){
    const {W,D,H,fan}=k.spec, cy=k.cy, poly=k.poly, L=k.L;
    const bpT=k.spec.backplate?k.spec.backplate.t:0;

    /* light comes from the tail end (screen upper left) */
    const LX=-1, LY=-.35, LN=Math.hypot(LX,LY);
    const hex=c=>[16,8,0].map(s=>(parseInt(c.slice(1),16)>>s)&255);
    const mix=(a,b,t)=>{const A=hex(a),B=hex(b);
      return "#"+A.map((v,i)=>Math.round(v+(B[i]-v)*t).toString(16).padStart(2,"0")).join("")};
    const lit=(nx,ny)=>((nx*LX+ny*LY)/LN/Math.hypot(nx,ny)+1)/2;     // 0 dark .. 1 lit
    const area=pts=>pts.reduce((s,p,i)=>{const q=pts[(i+1)%pts.length];return s+p[0]*q[1]-q[0]*p[1]},0);

    /* raised slab: the walls that face the viewer, then the top */
    const slab=(pts,z0,z1,topAttr,dark,light)=>{
      const ccw=area(pts)>0;
      let s="";
      pts.forEach((a,i)=>{
        const b=pts[(i+1)%pts.length], ex=b[0]-a[0], ey=b[1]-a[1];
        const nx=ccw?ey:-ey, ny=ccw?-ex:ex;
        if(nx+ny<=0)return;
        s+=poly([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],`fill="${mix(dark,light,lit(nx,ny)*.8)}"`);
      });
      return s+poly(k.at(pts,z1),topAttr);
    };

    /* ---- top: recessed plate, octagon fan bezels, hourglass brace, end caps ---- */
    const zp=H+.3, zb=H+1.5, zh=H+2.3;
    let top=poly(k.at(k.cham(3,3,W-3,D-3,5),zp),`fill="${k.url("pl")}" stroke="#050505" stroke-width=".6"`);

    /* octagon bezel around a fan; the flat toward the other fan sits closer */
    const oct=(fx,side)=>{const {ax,axIn,ay,d}=POD, xr=side>0?axIn:ax, xl=side<0?axIn:ax;
      return [[xr,d-xr],[d-ay,ay],[-(d-ay),ay],[-xl,d-xl],[-xl,-(d-xl)],[-(d-ay),-ay],[d-ay,-ay],[xr,-(d-xr)]]
        .map(([dx,dy])=>[fx+dx,cy+dy]);};
    const [f1,f2]=fan.xs, {axIn,ay,d}=POD, mx=(f1+f2)/2;
    fan.xs.forEach((fx,i)=>{
      const o=oct(fx,i===0?1:-1);
      top+=slab(o,zp,zb,'fill="#1d1c1a"',"#050505","#2a2824");
      /* funnel facets: each slopes down into the fan, shaded by its facing */
      o.forEach((a,j)=>{
        const b=o[(j+1)%o.length];
        const nx=-(b[1]-a[1]), ny=b[0]-a[0];            // inward normal (vertices run counter-clockwise in x,y)
        const c=mix("#141311","#5b564c",lit(nx,ny));
        const w=p=>{const dx=p[0]-fx, dy=p[1]-cy, r=Math.hypot(dx,dy);return [fx+dx*29.5/r, cy+dy*29.5/r]};
        top+=poly(k.at([a,b,w(b),w(a)],zb),`fill="${c}" stroke="${c}" stroke-width=".25"`);
      });
      top+=poly(k.at(o,zb),'fill="none" stroke="#8d8573" stroke-width=".55" stroke-opacity=".55"');
    });

    /* hourglass brace between the fans: one graphite piece with diagonal
       cut edges and an amber slit down the middle */
    const yW=d-axIn;                                       // half height of the waist
    const hg=[[f1+d-ay,cy-ay],[f2-(d-ay),cy-ay],[f2-axIn,cy-yW],[f2-axIn,cy+yW],
              [f2-(d-ay),cy+ay],[f1+d-ay,cy+ay],[f1+axIn,cy+yW],[f1+axIn,cy-yW]];
    top+=slab(hg,zp,zh,'fill="#1a1917"',"#0d0c0b","#4a463e");
    /* a shallow V along the middle: the half facing the tail end is in shade,
       the other half catches the light; the amber slit runs along the bottom */
    const lhalf=[[mx,cy-ay],[f1+d-ay,cy-ay],[f1+axIn,cy-yW],[f1+axIn,cy+yW],[f1+d-ay,cy+ay],[mx,cy+ay]];
    const rhalf=lhalf.map(([x,y])=>[2*mx-x,y]);
    top+=poly(k.at(lhalf,zh),`fill="${k.url("hgd")}"`)+poly(k.at(rhalf,zh),`fill="${k.url("hgl")}"`);
    const rim=(x0,y0,x1,y1,a)=>L([x0,y0,zh+.05],[x1,y1,zh+.05],`stroke="#d3c9b1" stroke-width=".55" opacity="${a}"`);
    top+=rim(f2-(d-ay),cy-ay,f2-axIn,cy-yW,.75)+rim(f2-axIn,cy-yW,f2-axIn,cy+yW,.6)+rim(f2-axIn,cy+yW,f2-(d-ay),cy+ay,.75);
    top+=rim(f1+d-ay,cy-ay,f1+axIn,cy-yW,.25)+rim(f1+axIn,cy+yW,f1+d-ay,cy+ay,.25);
    /* groove with the amber slit */
    const gy0=cy-ay+1.5, gy1=cy+ay-1.5;
    top+=poly([[mx-1.3,gy0,zh+.05],[mx+1.3,gy0,zh+.05],[mx+1.3,gy1,zh+.05],[mx-1.3,gy1,zh+.05]],'fill="#060606"');
    top+=L([mx+1.3,gy0,zh+.06],[mx+1.3,gy1,zh+.06],'stroke="#8a8272" stroke-width=".35" opacity=".6"');
    top+=`<polygon class="ledbar" points="${[[mx-.55,gy0+2,zh+.1],[mx+.55,gy0+2,zh+.1],[mx+.55,gy1-2,zh+.1],[mx-.55,gy1-2,zh+.1]].map(k.pt).join(" ")}" fill="${k.url("led")}" opacity=".7"/>`;

    /* end caps: graphite corner wedges with diagonal grooves */
    for(const [ex,sx] of [[3,1],[W-3,-1]]){
      const fx=sx>0?f1:f2;
      for(const sy of [-1,1]){
        const ey=sy<0?3:D-3;
        const reach=Math.abs(fx-ex)+(cy-3)-d;          // legs of the corner left outside the bezel
        const tri=[[ex+sx*5,ey],[ex+sx*reach,ey],[ex,ey-sy*reach],[ex,ey-sy*5]];
        const pts=area(tri)>0?tri:tri.slice().reverse();
        top+=slab(pts,zp,zh-.4,`fill="${k.url("cap")}"`,"#0c0c0b","#4d483f");
        for(let g=1;g<=3;g++){
          const t=g/4*reach;
          top+=L([ex,ey-sy*t,zh-.35],[ex+sx*t,ey,zh-.35],'stroke="#080808" stroke-width=".7" opacity=".9"');
        }
        top+=L([ex,ey-sy*(reach-1.2),zh-.33],[ex+sx*(reach-1.2),ey,zh-.33],'stroke="#cfc5ad" stroke-width=".5" opacity=".5"');
      }
    }

    /* ---- front face: shroud wings with diagonal cuts over the fins ---- */
    const finTop=H-k.spec.shroud.skirt, yF=D+.08;
    let front="";
    for(const [a0,a1,b0,b1] of [[0,11,0,19],[W,W-9,W,W-15]]){
      front+=poly([[a0,yF,3],[a1,yF,3],[b1,yF,finTop+.2],[b0,yF,finTop+.2]],`fill="${k.url("wing")}"`);
      front+=L([a1,yF,3.2],[b1,yF,finTop],'stroke="#a39a86" stroke-width=".55" opacity=".7"');
    }
    /* bevel along the top of the skirt, cut at an angle at both ends */
    front+=poly([[4,yF,H],[W-4,yF,H],[W-6.6,yF,H-2.6],[6.6,yF,H-2.6]],`fill="${k.url("bev")}"`);
    front+=L([6.6,yF,H-2.6],[W-6.6,yF,H-2.6],'stroke="#000" stroke-width=".5" opacity=".6"');
    front+=L([19,yF,finTop+1.2],[W-15,yF,finTop+1.2],'stroke="#8f8775" stroke-width=".45" opacity=".4"');

    /* ---- bracket: redrawn face with 3 DP + 1 HDMI and slanted vents ---- */
    const bx=W+2, by0=5, by1=D-5, bz0=-bpT-1, bz1=H+5, xb=bx+.12;
    const face=pts=>pts.map(([y,z])=>[xb,y,z]);
    let bracket=poly([[bx,by0,bz0],[bx,by1,bz0],[bx,by1,bz1],[bx,by0,bz1]],`fill="${k.url("brk")}" stroke="#6a6458" stroke-width=".6"`);
    const pw=10, gap=(by1-by0-8-4*pw)/3;
    for(let i=0;i<4;i++){
      const y=by0+4+i*(pw+gap), hdmi=i===3, z0=1.4, z1=hdmi?6.4:7;
      const c=1.5;
      const hole=hdmi?[[y+c,z0],[y+pw-c,z0],[y+pw,z0+c],[y+pw,z1],[y,z1],[y,z0+c]]
                     :[[y,z0],[y+pw-c,z0],[y+pw,z0+c],[y+pw,z1],[y,z1]];
      bracket+=poly(face([[y-.9,z0-.9],[y+pw+.9,z0-.9],[y+pw+.9,z1+.9],[y-.9,z1+.9]]),'fill="#2b2925" stroke="#4c483f" stroke-width=".3"');
      bracket+=poly(face(hole),'fill="#030303"');
      bracket+=poly(face([[y+2,(z0+z1)/2-.5],[y+pw-2,(z0+z1)/2-.5],[y+pw-2,(z0+z1)/2+.5],[y+2,(z0+z1)/2+.5]]),'fill="#46423b"');
    }
    for(let y=by0+4;y<=by1-8;y+=4.4)
      bracket+=poly(face([[y,11],[y+2.2,11],[y+5,bz1-3],[y+2.8,bz1-3]]),'fill="#050505"');
    bracket+=poly([[bx,by0+2,bz1],[bx,by1-2,bz1],[bx+1.6,by1-4,bz1],[bx+1.6,by0+4,bz1]],'fill="#8a8273" opacity=".6"');

    /* ---- light backplate: highlight along its edge ---- */
    const under=L([2,D,-bpT+.3],[W-2,D,-bpT+.3],'stroke="#d6ccb4" stroke-width=".4" opacity=".35"');

    const defs=`
      <linearGradient id="${k.id("pl")}" x1="0" y1="0" x2=".7" y2="1">
        <stop offset="0" stop-color="#1d1c1a"/><stop offset="1" stop-color="#080808"/></linearGradient>
      <linearGradient id="${k.id("hgl")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#6a6458"/><stop offset="1" stop-color="#3c3933"/></linearGradient>
      <linearGradient id="${k.id("hgd")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#262421"/><stop offset="1" stop-color="#0e0e0d"/></linearGradient>
      <linearGradient id="${k.id("cap")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#47433b"/><stop offset="1" stop-color="#1a1917"/></linearGradient>
      <linearGradient id="${k.id("bev")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#5d584d"/><stop offset=".45" stop-color="#3a3731"/>
        <stop offset="1" stop-color="#1f1d1a"/></linearGradient>
      <linearGradient id="${k.id("wing")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#1c1b18"/><stop offset="1" stop-color="#080808"/></linearGradient>
      <linearGradient id="${k.id("brk")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#77715f"/><stop offset=".5" stop-color="#3a3731"/>
        <stop offset="1" stop-color="#151413"/></linearGradient>`;
    return {defs, under, front, bracket, top};
  },
};
