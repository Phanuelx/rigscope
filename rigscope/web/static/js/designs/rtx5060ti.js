/* RTX 5060 Ti design for gpu-art.js (this file owns the whole design).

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

   Look: compact 2-slot partner-style card (~222 x 119 x 39 mm), all soft
   curves. Three layers on top: the rounded shell, a raised matte-black plate
   with machined contour grooves rippling out from the fans, and a raised
   graphite frame shaped as two joined rings (a pinched waist bridges the
   fans). Each fan sits in the frame with a lit lip, a shadowed inner wall
   and a thin segmented light ring. Front edge: bevel, a light bar near the
   bracket, a window at the far end showing fins and heat-pipe bends (the
   short board leaves that end open: flow-through), heat pipes between the
   fins, one 8-pin where the board ends, thin light-metal backplate.
*/

export default {
  key:"rtx5060ti", label:"RTX 5060 Ti", match:/\b5060\s*ti\b/i,
  W:140, D:76, H:24,
  fan:{xs:[37,103], r:31, blades:7, shape:"wide", ring:true, hub:9, halo:false},
  shroud:{corner:10, rounded:true, skirt:9,
    top:["#3a3936","#232220","#151514","#0a0a0a"], edge:"#57544e",
    front:["#22211e","#100f0e","#050505"], side:["#1c1b19","#0d0d0c","#050505"]},
  fins:{gap:3.6}, pcb:{x0:58}, power:{n:1, x:61},
  backplate:{t:2, c:["#6b665d","#2a2825"]}, bracket:{ports:4},
  led:{x0:88, x1:130},
  decorate(k){
    const {W,D,H,fan,shroud,power,backplate,fins,led}=k.spec, c=shroud.corner, cy=k.cy;
    const P=k.P, f=k.f, deg=Math.PI/180, S=1.2247;     // S: screen radius per world radius (iso circle)
    const U=P(1,0,0)[0]-P(0,0,0)[0];
    const bpT=backplate.t, xs=fan.xs, mid=(xs[0]+xs[1])/2, h=(xs[1]-xs[0])/2;
    const finTop=H-shroud.skirt;
    const pts=a=>a.map(q=>f(q[0])+","+f(q[1])).join(" ");
    const area=p=>p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0);
    const arc=(ax,ay,R,a0,a1,step)=>{
      const n=Math.max(1,Math.ceil(Math.abs(a1-a0)/step)), p=[];
      for(let i=0;i<=n;i++){const a=(a0+(a1-a0)*i/n)*deg;p.push([ax+R*Math.cos(a),ay+R*Math.sin(a)])}
      return p;
    };

    /* sizes (world units): fan opening (renderer's r+4), frame hole, frame outline */
    const Ro=(fan.r+4)/S, Rh=Ro+.5, Rf=Rh+4.4, rf=7;
    const zP=H+1, zF=H+2.4;                              // plate top, frame top (= fan plane)

    /* two joined rings: circles of radius R round each fan, the waist
       filleted with radius r (r<=0: plain cusp) */
    const twin=(R,r)=>{
      if(r>.3){
        const yf=Math.sqrt((R+r)**2-h*h), th=Math.atan2(yf,h)/deg;
        return [...arc(xs[0],cy,R,th,360-th,6), ...arc(mid,cy-yf,r,180-th,th,15).slice(1,-1),
                ...arc(xs[1],cy,R,180+th,540-th,6), ...arc(mid,cy+yf,r,360-th,180+th,15).slice(1,-1)];
      }
      const th=Math.atan2(Math.sqrt(Math.max(0,R*R-h*h)),h)/deg;
      return [...arc(xs[0],cy,R,th,360-th,5), ...arc(xs[1],cy,R,180+th,540-th,5).slice(1)];
    };

    /* raised piece: walls that face the viewer, top face, edges lit by facing */
    const raise=(p,z0,z1,topAttr,walls,edge)=>{
      const sg=area(p)>0?1:-1;
      let w="", e="";
      p.forEach((a,i)=>{
        const b=p[(i+1)%p.length];
        let nx=(b[1]-a[1])*sg, ny=-(b[0]-a[0])*sg; const n=Math.hypot(nx,ny);
        if(n<1e-6)return; nx/=n; ny/=n;
        const lit=(-nx-ny*.6+1.2)/2.4;                    // light from the far end and back
        e+=k.L([a[0],a[1],z1],[b[0],b[1],z1],`stroke="${edge}" stroke-width=".5" opacity="${f(.2+lit*.6)}"`);
        if(nx+ny<.05)return;
        const t=Math.min(1,Math.max(0,(nx-ny+1)/2)), col=walls[t<.34?0:t<.67?1:2];
        w+=k.poly([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],`fill="${col}" stroke="${col}" stroke-width=".25"`);
      });
      return w+k.poly(k.at(p,z1),topAttr)+e;
    };

    /* screen ellipse of a world circle round a fan centre at height z */
    const ell=(fx,z,r)=>{const q=P(fx,cy,z);return {x:q[0],y:q[1],a:r*S,b:r*S*.5774}};
    const ePath=e=>`M${f(e.x-e.a)} ${f(e.y)}A${f(e.a)} ${f(e.b)} 0 1 0 ${f(e.x+e.a)} ${f(e.y)}A${f(e.a)} ${f(e.b)} 0 1 0 ${f(e.x-e.a)} ${f(e.y)}Z`;
    const ring=(fx,z,r,attrs)=>{const q=P(fx,cy,z);
      return `<g transform="translate(${f(q[0])},${f(q[1])}) scale(1,0.5774)"><circle r="${f(r*S)}" fill="none" ${attrs}/></g>`};

    /* fin gaps as a mask: drawn through it, things show only between the fins
       (renderer fins at x = 5.5 + i*gap); the 8-pin and the skirt (outside the
       far-end window) are cut out because they sit in front */
    const finX0=P(5.5,D,0)[0], pw=fins.gap*U;
    const sock=[[power.x-2.2,D,3],[power.x+14.2,D,3],[power.x+14.2,D,13.4],[power.x-2.2,D,13.4]];
    /* far end: the skirt is cut in a rising sweep, exposing the fin stack */
    const swX0=5, swX1=38, swZ=H-3.2;
    const sweepZ=x=>{const t=Math.min(1,Math.max(0,(swX1-x)/(swX1-swX0-3)));return finTop+(swZ-finTop)*(1-(1-t)**2.2)};
    const sweep=[];
    for(let x=swX1;x>=swX0+3;x-=1.5)sweep.push([x,D,sweepZ(x)]);
    sweep.push([swX0+1.2,D,swZ],[swX0,D,swZ-1.2]);
    const skirtM=[[0,D,finTop-.3],[swX0,D,finTop-.3],...sweep.slice().reverse(),[swX1,D,finTop-.3],
                  [W+2,D,finTop-.3],[W+2,D,H+2],[0,D,H+2]];
    /* bracket face box, to repaint its vent area with a matching gradient */
    const bx=W+2, by0=5, by1=D-5, bz0=-bpT-1, bz1=H+5;
    const bq=[[bx,by0,bz0],[bx,by1,bz0],[bx,by1,bz1],[bx,by0,bz1]].map(a=>P(...a));
    const bmin=[Math.min(...bq.map(q=>q[0])),Math.min(...bq.map(q=>q[1]))];
    const bsz=[Math.max(...bq.map(q=>q[0]))-bmin[0],Math.max(...bq.map(q=>q[1]))-bmin[1]];

    const defs=`
      <linearGradient id="${k.id("t5mat")}" x1="0" y1="0" x2=".8" y2="1">
        <stop offset="0" stop-color="#211f1d"/><stop offset=".45" stop-color="#121211"/>
        <stop offset="1" stop-color="#070707"/></linearGradient>
      <linearGradient id="${k.id("t5gph")}" x1="0" y1="0" x2=".75" y2="1">
        <stop offset="0" stop-color="#5a564d"/><stop offset=".35" stop-color="#36332e"/>
        <stop offset=".75" stop-color="#22211e"/><stop offset="1" stop-color="#141413"/></linearGradient>
      <linearGradient id="${k.id("t5lip")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#efe6d2"/><stop offset=".5" stop-color="#8f887a"/>
        <stop offset="1" stop-color="#3a3732"/></linearGradient>
      <linearGradient id="${k.id("t5iw")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#2b2925"/><stop offset="1" stop-color="#060606"/></linearGradient>
      <linearGradient id="${k.id("t5bev")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#6d685e"/><stop offset=".5" stop-color="#2f2d29"/>
        <stop offset="1" stop-color="#151514"/></linearGradient>
      <linearGradient id="${k.id("t5bpe")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#2a2825"/><stop offset=".55" stop-color="#777166"/>
        <stop offset="1" stop-color="#3a3733"/></linearGradient>
      <linearGradient id="${k.id("t5brk")}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1" y2="1"
        gradientTransform="matrix(${f(bsz[0])} 0 0 ${f(bsz[1])} ${f(bmin[0])} ${f(bmin[1])})">
        <stop offset="0" stop-color="#58534a"/><stop offset=".5" stop-color="#2a2722"/>
        <stop offset="1" stop-color="#101010"/></linearGradient>
      <pattern id="${k.id("t5fg")}" patternUnits="userSpaceOnUse" x="${f(finX0)}" y="0" width="${pw.toFixed(3)}" height="8">
        <rect x="1.1" y="0" width="${(pw-2.05).toFixed(3)}" height="8" fill="#fff"/></pattern>
      <mask id="${k.id("t5fm")}" maskUnits="userSpaceOnUse" x="0" y="0" width="320" height="226">
        <rect width="320" height="226" fill="${k.url("t5fg")}"/>
        ${[sock,skirtM].map(q=>`<polygon points="${pts(q.map(a=>P(...a)))}" fill="#000"/>`).join("")}</mask>`;

    /* ================= top ================= */
    let top="";
    /* the side faces are square, the top is rounded: fill the two front
       corners so they read as rounded vertical edges, not a notch */
    for(const [corner,ax,ay,a0] of [[[W,D,H],W-c,D-c,0],[[0,D,H],c,D-c,90]]){
      const a=arc(ax,ay,c,a0,a0+90,15).map(([x,y])=>[x,y,H]);
      top+=k.poly([corner,...a],'fill="#1e1d1b"')+
        `<polyline points="${a.map(k.pt).join(" ")}" fill="none" stroke="${shroud.edge}" stroke-width=".7"/>`;
    }
    /* layer 1: matte plate, inset from the shell edge so a lit ledge shows */
    const ins=1.5, plateP=k.rounded(ins,ins,W-ins,D-ins,c-ins,6);
    top+=raise(plateP,H,zP,`fill="${k.url("t5mat")}"`,["#1a1917","#121211","#0b0b0a"],"#a49d8e");
    /* machined contour grooves rippling out from the fan frame, clipped to the plate */
    const e=3.4, rc=c-e;
    const inside=([x,y])=>{
      if(x<e||x>W-e||y<e||y>D-e)return false;
      const qx=x<e+rc?e+rc:x>W-e-rc?W-e-rc:x, qy=y<e+rc?e+rc:y>D-e-rc?D-e-rc:y;
      return Math.hypot(x-qx,y-qy)<=rc;
    };
    let grooves="";
    for(let d=2.3;d<14;d+=2.3){
      let p=twin(Rf+d,rf-d);
      const s=p.findIndex(q=>!inside(q));
      if(s<0)continue;
      p=[...p.slice(s),...p.slice(0,s)];
      let run=[];
      const flush=()=>{
        if(run.length>1){
          const dk=run.map(([x,y])=>P(x,y,zP+.02)), lt=run.map(([x,y])=>P(x,y,zP+.02)).map(q=>[q[0],q[1]+.45]);
          grooves+=`<polyline points="${pts(dk)}" fill="none" stroke="#000" stroke-width=".6" opacity=".85"/>`+
                   `<polyline points="${pts(lt)}" fill="none" stroke="#8b8476" stroke-width=".3" opacity="${f(.34-d*.009)}"/>`;
        }
        run=[];
      };
      for(const q of p){if(inside(q))run.push(q);else flush()}
      flush();
    }
    top+=grooves;
    /* layer 2: graphite frame, two joined rings with fan holes */
    const frame=twin(Rf,rf);
    const sg=area(frame)>0?1:-1;
    let fw="", fe="";
    frame.forEach((a,i)=>{
      const b=frame[(i+1)%frame.length];
      let nx=(b[1]-a[1])*sg, ny=-(b[0]-a[0])*sg; const n=Math.hypot(nx,ny);
      if(n<1e-6)return; nx/=n; ny/=n;
      const lit=(-nx-ny*.6+1.2)/2.4;
      fe+=k.L([a[0],a[1],zF],[b[0],b[1],zF],`stroke="#d9d0bc" stroke-width=".55" opacity="${f(.22+lit*.6)}"`);
      if(nx+ny<.05)return;
      const t=Math.min(1,Math.max(0,(nx-ny+1)/2)), col=["#34322d","#24221f","#171615"][t<.34?0:t<.67?1:2];
      fw+=k.poly([[a[0],a[1],zP],[b[0],b[1],zP],[b[0],b[1],zF],[a[0],a[1],zF]],`fill="${col}" stroke="${col}" stroke-width=".25"`);
    });
    const framePath="M"+frame.map(([x,y])=>{const q=P(x,y,zF);return f(q[0])+" "+f(q[1])}).join("L")+"Z"+
      xs.map(fx=>ePath(ell(fx,zF,Rh))).join("");
    top+=fw+`<path d="${framePath}" fill="${k.url("t5gph")}" fill-rule="evenodd"/>`+
         `<path d="${framePath}" fill="${k.url("brush")}" fill-rule="evenodd" opacity=".22"/>`+fe;
    /* a soft crease across the waist bridge */
    top+=k.L([mid,cy-11,zF+.02],[mid,cy+11,zF+.02],'stroke="#000" stroke-width=".8" opacity=".55" stroke-linecap="round"')+
         k.L([mid+.7,cy-10.5,zF+.02],[mid+.7,cy+10.5,zF+.02],'stroke="#b8af9c" stroke-width=".35" opacity=".35" stroke-linecap="round"');
    /* dark ground inside the holes (the renderer's fan housing is a bit smaller) */
    top+=xs.map(fx=>`<path d="${ePath(ell(fx,zF,Rh))}" fill="#050505"/>`).join("");

    /* ================= over: fan surrounds ================= */
    let over="";
    for(const fx of xs){
      const t=ell(fx,zF,Rh), b=ell(fx,zF-1.5,Rh);
      // inner wall on the far side of the hole, in shadow
      over+=`<path d="M${f(t.x-t.a)} ${f(t.y)}A${f(t.a)} ${f(t.b)} 0 0 1 ${f(t.x+t.a)} ${f(t.y)}L${f(b.x+b.a)} ${f(b.y)}A${f(b.a)} ${f(b.b)} 0 0 0 ${f(b.x-b.a)} ${f(b.y)}Z" fill="${k.url("t5iw")}" opacity=".9"/>`;
      // lit lip, groove and the segmented light ring in it
      over+=ring(fx,zF,Rh,`stroke="${k.url("t5lip")}" stroke-width=".8"`);
      over+=ring(fx,zF+.02,Rh+1.25,'stroke="#050505" stroke-width="1.3"');
      over+=ring(fx,zF+.02,Rh+2,'stroke="#9c9586" stroke-width=".3" opacity=".35"');
      const C=2*Math.PI*(Rh+1.25)*S, seg=C/12;
      over+=ring(fx,zF+.04,Rh+1.25,`class="ledbar" stroke="${k.url("led")}" stroke-width=".7" opacity=".5" stroke-dasharray="${f(seg-1.6)} 1.6" stroke-dashoffset="${f(seg*.3)}"`);
    }

    /* ================= front edge ================= */
    let front="";
    // thin light-metal backplate along the whole card (the board ends early, the plate does not)
    front+=k.poly([[1.5,D,-bpT],[W-.4,D,-bpT],[W-.4,D,0],[1.5,D,0]],`fill="${k.url("t5bpe")}"`)+
      k.L([2,D,-.45],[W-1,D,-.45],'stroke="#d8d1c2" stroke-width=".45" opacity=".5"');
    // far-end sweep: fin backdrop and fins up to the cut edge
    front+=k.poly([[swX0,D,finTop-.4],[swX1,D,finTop-.4],...sweep.slice(1),[swX0,D,finTop-.4]],'fill="#090908"');
    for(let x=5.5;x<swX1-1;x+=fins.gap)if(x>swX0+.3){
      const zt=x<swX0+1.2?swZ-1.4:sweepZ(Math.max(x,swX0+3))-.35;
      front+=k.L([x,D,finTop-.5],[x,D,zt],'stroke="#040404" stroke-width="1.9"')+
             k.L([x+1,D,finTop-.5],[x+1,D,zt-.5],'stroke="#4a463e" stroke-width=".6" opacity=".45"');
    }
    // heat pipes between the fins; the top one turns back up into the sweep
    let pipes="";
    const pd=q=>q.map(a=>P(...a)).map(([x,y],i)=>(i?"L":"M")+f(x)+" "+f(y)).join("");
    for(const z of [7.6,10.4])pipes+=`<path d="${pd([[W-8,D,z],[6.5,D,z]])}" fill="none" stroke="#45413b" stroke-width="2"/>`+
      `<path d="${pd([[W-8,D,z],[6.5,D,z]])}" fill="none" stroke="#d6cfbf" stroke-width=".45" opacity=".45" transform="translate(0,-.55)"/>`;
    const u=[[W-8,D,13.2],...arc(11.5,16.2,3,90,270,15).map(([x,z])=>[x,D,z]),[44,D,19.2]];
    pipes+=`<path d="${pd(u)}" fill="none" stroke="#45413b" stroke-width="2"/>`+
      `<path d="${pd(u)}" fill="none" stroke="#d6cfbf" stroke-width=".45" opacity=".5" transform="translate(0,-.55)"/>`;
    front+=`<g mask="${k.url("t5fm")}">${pipes}</g>`;
    // lit cut edge
    front+=`<polyline points="${sweep.map(k.pt).join(" ")} ${k.pt([swX0,D,finTop])}" fill="none" stroke="#b9b09c" stroke-width=".55" opacity=".7"/>`;
    // bevel along the top of the skirt (rounded shoulder), groove under it
    front+=k.poly([[1,D+.04,H-1.9],[W-1,D+.04,H-1.9],[W-1,D+.04,H],[1,D+.04,H]],`fill="${k.url("t5bev")}"`)+
      k.L([1.5,D+.06,H-.15],[W-1.5,D+.06,H-.15],'stroke="#d9d0bc" stroke-width=".45" opacity=".55"');
    front+=k.L([swX1+4,D+.05,H-4.4],[W-1.5,D+.05,H-4.4],'stroke="#000" stroke-width=".7" opacity=".85"')+
      k.L([swX1+4,D+.05,H-5],[W-1.5,D+.05,H-5],'stroke="#9d978a" stroke-width=".35" opacity=".35"');
    // light bar in the shoulder near the bracket (the renderer's strip sits on the ledge above)
    front+=k.poly([[led.x0-1,D+.06,H-2.2],[led.x1+1,D+.06,H-2.2],[led.x1+1,D+.06,H+.1],[led.x0-1,D+.06,H+.1]],'fill="#050505"');
    front+=`<polygon class="ledbar" points="${[[led.x0,D+.08,H-1.7],[led.x1,D+.08,H-1.7],[led.x1,D+.08,H-.3],[led.x0,D+.08,H-.3]].map(k.pt).join(" ")}"
      fill="${k.url("led")}" opacity=".55"/>`;
    // rounded far end: the face darkens as it turns away
    front+=k.poly([[0,D+.03,3],[2.6,D+.03,3],[2.6,D+.03,H-1.9],[0,D+.03,H-1.9]],'fill="#000" opacity=".35"');

    /* ================= bracket: one row of tall slots ================= */
    const slots=[];
    for(let y=by0+5;y<=by1-4.5;y+=3.3)slots.push(y);
    let bracket=k.poly([[bx+.05,by0+2.5,11.2],[bx+.05,by1-2,11.2],[bx+.05,by1-2,bz1-.8],[bx+.05,by0+2.5,bz1-.8]],`fill="${k.url("t5brk")}"`);
    bracket+=slots.map(y=>
      k.L([bx+.1,y,12.6],[bx+.1,y,bz1-3],'stroke="#04070b" stroke-width="1.5" stroke-linecap="round"')+
      k.L([bx+.1,y+.95,12.8],[bx+.1,y+.95,bz1-3.2],'stroke="#8a8375" stroke-width=".35" opacity=".45"')).join("");

    return {defs, top, over, front, bracket};
  },
};
