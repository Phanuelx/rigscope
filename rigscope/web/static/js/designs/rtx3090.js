/* RTX 3090 design for gpu-art.js (this file owns the whole design).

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

   Look: long 3-slot flagship (~330 mm). Graphite shroud in layers: a scalloped
   frame hugs three fans set in raised collars, brushed-silver facets sit in
   the gaps and corners, a dense fin stack with heatpipes shows along the top
   edge, three 8-pin sockets at the end of a short board, and the heatsink is
   open through a backplate cut-out at the far end (flow-through).
*/

export default {
  key:"rtx3090", label:"RTX 3090", match:/\b3090\b/i,
  W:206, D:84, H:36,
  fan:{xs:[39,103,167], r:35, blades:11, shape:"narrow", ring:false, hub:9.5, halo:false},
  shroud:{corner:10, skirt:11,
    top:["#625d52","#3d3a33","#25231f","#121110"], edge:"#8f8878",
    front:["#2e2b27","#161513","#070707"], side:["#24221e","#100f0e","#060606"]},
  fins:{gap:3.1}, pcb:{x0:46}, power:{n:3, x:54},
  backplate:{t:4.5, c:["#6f695d","#26241f"]}, bracket:{ports:4},
  led:{x0:16, x1:134},
  decorate(k){
    const {W,D,H,fan,shroud,pcb,backplate,fins}=k.spec, cy=k.cy, xs=fan.xs, f=k.f;
    const S=1.2247;                          // fan-space radius per world unit (iso circle)
    const Ro=(fan.r+4)/S, Rc=Ro+1.9, Rt=Rc+1, Ra=Rt+1.3;   // opening, collar, frame edge, facets
    const zF=H+1.6, zA=H+3;                  // frame top, facet top
    const sp=xs[1]-xs[0], deg=Math.PI/180;
    const mir=p=>p.map(([x,y])=>[x,D-y]);
    const area=p=>p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0);
    const arc=(fx,a0,a1,R,step=11)=>{
      const n=Math.max(1,Math.ceil(Math.abs(a1-a0)/step)), p=[];
      for(let i=0;i<=n;i++){const a=(a0+(a1-a0)*i/n)*deg;p.push([fx+R*Math.cos(a),cy+R*Math.sin(a)])}
      return p;
    };
    const cusp=R=>Math.atan2(Math.sqrt(R*R-(sp/2)**2),sp/2)/deg;   // angle where neighbour circles meet

    /* raised plate: walls facing the viewer (+x/+y), top face, lit near edges */
    const plate=(p,z0,z1,top,walls,edge)=>{
      const sg=area(p)>0?1:-1;
      let w="", e="";
      p.forEach((a,i)=>{
        const b=p[(i+1)%p.length];
        let nx=(b[1]-a[1])*sg, ny=-(b[0]-a[0])*sg; const n=Math.hypot(nx,ny);
        if(n<1e-6)return; nx/=n; ny/=n;
        if(nx+ny<.08)return;
        const t=Math.min(1,Math.max(0,(nx-ny+1)/2));
        w+=k.poly([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],
                  `fill="${walls[t<.34?0:t<.67?1:2]}" stroke="${walls[t<.34?0:t<.67?1:2]}" stroke-width=".25"`);
        e+=k.L([a[0],a[1],z1],[b[0],b[1],z1],`stroke="${edge}" stroke-width=".5" stroke-linecap="round" opacity="${t<.5?.8:.45}"`);
      });
      return w+k.poly(k.at(p,z1),top)+e;
    };

    /* ---- top: scalloped graphite frame (front and back halves) ---- */
    const tc=cusp(Rt), m=3, ch=8, last=xs.length-1;
    const inner=[...arc(xs[0],180,tc,Rt)];
    for(let i=1;i<last;i++)inner.push(...arc(xs[i],180-tc,tc,Rt).slice(1));
    inner.push(...arc(xs[last],180-tc,0,Rt).slice(1));
    const frontHalf=[[W-m,cy],[W-m,D-m-ch],[W-m-ch,D-m],[m+ch,D-m],[m,D-m-ch],[m,cy],...inner];
    const gWalls=["#4a463e","#34312b","#24221e"];
    let top="";
    top+=plate(mir(frontHalf),H,zF,`fill="${k.url("gph")}"`,gWalls,"#a39b88");
    top+=plate(frontHalf,H,zF,`fill="${k.url("gph")}"`,gWalls,"#a39b88");
    top+=k.poly(k.at(mir(frontHalf),zF),`fill="${k.url("brush")}" opacity=".25"`)+
         k.poly(k.at(frontHalf,zF),`fill="${k.url("brush")}" opacity=".25"`);

    /* ---- silver facets: spandrels between fans, corner caps ---- */
    const ta=cusp(Ra), aWalls=["#8d8676","#615c51","#3c3933"], aTop=`fill="${k.url("alu")}"`;
    const facets=[];               // [outline, the half that turns away from the light]
    for(let i=0;i<last;i++){
      const R=arc(xs[i+1],180-ta,180-ta-30,Ra), Lf=arc(xs[i],ta+30,ta,Ra);
      const yb=Math.max(R[R.length-1][1],Lf[0][1])+3, gx=(xs[i]+xs[i+1])/2;
      const rb=[R[R.length-1][0]-1.5,yb], lb=[Lf[0][0]+1.5,yb];
      facets.push([[...R,rb,lb,...Lf],[...R,rb,[gx,yb]]]);
    }
    // corner caps: follow the end fans' arcs into the shell corners
    const e0=arc(xs[last],22,62,Ra), y0=e0[0][1], x1=e0[e0.length-1][0];
    facets.push([[...e0,[x1-2,D-5],[W-11,D-5],[W-5,D-11],[W-5,y0]],[...e0.slice(2),[x1-2,D-5],[W-11,D-5],[W-5,D-11]]]);
    const s0=arc(xs[0],118,158,Ra), y2=s0[s0.length-1][1], x3=s0[0][0];
    facets.push([[...s0,[5,y2],[5,D-11],[11,D-5],[x3+2,D-5]],[...s0.slice(0,3),[11,D-5],[x3+2,D-5]]]);
    for(const [p,sh] of facets)for(const q of [p,mir(p)]){
      top+=plate(q,zF,zA,aTop,aWalls,"#f4ecd8")+k.poly(k.at(q,zA),`fill="${k.url("brush")}" opacity=".3"`);
      top+=k.poly(k.at(q===p?sh:mir(sh),zA),'fill="#000" opacity=".22"');
    }

    /* ---- fan collars: raised rings around each opening ---- */
    const ring=(fx,z,r,attrs)=>{const q=k.P(fx,cy,z);
      return `<g transform="translate(${f(q[0])},${f(q[1])}) scale(1,0.5774)"><circle r="${f(r*S)}" fill="none" ${attrs}/></g>`};
    for(const fx of xs){
      top+=ring(fx,H+.6,(Ro+Rc)/2,`stroke="#0a0a09" stroke-width="${f((Rc-Ro)*S+.8)}"`);
      top+=ring(fx,H+2.4,(Ro+Rc)/2,`stroke="${k.url("col")}" stroke-width="${f((Rc-Ro)*S)}"`);
      top+=ring(fx,H+2.4,Rc,'stroke="#d8cfba" stroke-width=".45" opacity=".55"');
    }

    /* ---- front edge: shroud skirt, heatpipes, flow-through window ---- */
    const finTop=H-shroud.skirt, bpT=backplate.t, gap=fins.gap, x0=pcb.x0, pipes=[finTop-4.5,finTop-9.5];
    let front="";
    // bevel along the top of the skirt and a faceted groove
    front+=k.poly([[2,D,H-1.6],[W,D,H-1.6],[W,D,H],[2,D,H]],`fill="${k.url("bev")}"`);
    front+=k.L([4,D,H-5.2],[W-74,D,H-5.2],'stroke="#050505" stroke-width=".9"')+
           k.L([4,D,H-4.6],[W-74,D,H-4.6],'stroke="#5e584d" stroke-width=".4" opacity=".5"');
    // amber light blade in the skirt near the bracket end
    const lb=[[W-70,D,H-6.8],[W-12,D,H-6.8],[W-9,D,H-3.6],[W-67,D,H-3.6]];
    front+=k.poly(lb.map(([x,y,z])=>[x-.8,y,z+(z>H-5?.8:-.8)]),'fill="#050505"');
    front+=`<polygon class="ledbar" points="${lb.map(k.pt).join(" ")}" fill="${k.url("led")}" opacity=".55"/>`;
    // heatpipes between the fins: dashes fall in the gaps of the renderer's fins (x = 5.5 + i*gap)
    const hp=(a,b,z,attrs)=>k.L([a,D,z],[b,D,z],
      `stroke-dasharray="${f(gap-2.2)} 2.2" stroke-dashoffset="${f(a-6.6)}" ${attrs}`);
    for(const z of pipes)front+=hp(x0+1,W-8,z,'stroke="#6e695e" stroke-width="1.6" opacity=".55"');
    // flow-through: backplate cut-out, fins run down through it, light behind them
    front+=k.poly([[0,D,-bpT],[5,D,-bpT],[5,D,0],[0,D,0]],'fill="#2b2924"')+
           k.L([.5,D,-bpT+.6],[4.5,D,-bpT+.6],'stroke="#8a8476" stroke-width=".5" opacity=".35"');
    front+=k.poly([[5,D,-bpT+.2],[x0,D,-bpT+.2],[x0,D,-.4],[5,D,-.4]],'fill="#0a0a09"');
    let glow="", ext="";
    for(let x=4+1.5;x<x0-1;x+=gap){
      if(x>5.6)ext+=k.L([x,D,.9],[x,D,-bpT+.5],'stroke="#040404" stroke-width="1.9"');
      const gx=x+gap/2;
      if(gx<x0-1&&gx>6)glow+=k.poly([[gx-.45,D,-bpT+.6],[gx+.45,D,-bpT+.6],[gx+.45,D,finTop-1.5],[gx-.45,D,finTop-1.5]],`fill="${k.url("ft")}"`);
    }
    front+=ext+`<g class="ledbar" opacity=".55">${glow}</g>`;
    // the heatpipes cross the window as dark silhouettes against that light
    for(const z of pipes)front+=hp(6,x0-1,z,'stroke="#14130f" stroke-width="2.1"');
    // near corner: a sloped facet cuts the box corner under the chamfered top
    const cc=shroud.corner;
    front+=k.poly([[W-cc,D,H],[W,D-cc,H],[W,D,H-5]],`fill="${k.url("bev")}" stroke="#2a2824" stroke-width=".3"`)+
           k.L([W-cc,D,H],[W,D-cc,H],'stroke="#d8cfba" stroke-width=".5" opacity=".6"');
    // circuit board edge, redrawn square (the fin backdrop slants over it)
    front+=k.poly([[x0,D,0],[W,D,0],[W,D,3],[x0,D,3]],'fill="#07130e"')+
           k.L([x0+3,D,1.5],[W-3,D,1.5],'stroke="#1f4a36" stroke-width=".6" opacity=".6"');

    /* ---- I/O bracket: fixing screws along the bottom edge ---- */
    let bracket="";
    for(const y of [12,cy,D-12]){
      const q=k.P(W+2.1,y,-bpT+1.2);
      bracket+=`<ellipse cx="${f(q[0])}" cy="${f(q[1])}" rx="1.1" ry="1.3" fill="#2a2823" stroke="#8a8476" stroke-width=".4"/>`;
    }

    const defs=`
      <linearGradient id="${k.id("gph")}" x1="0" y1="0" x2=".7" y2="1">
        <stop offset="0" stop-color="#3a3731"/><stop offset=".45" stop-color="#1f1e1b"/>
        <stop offset="1" stop-color="#0d0d0c"/></linearGradient>
      <linearGradient id="${k.id("alu")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#dedbd3"/><stop offset=".35" stop-color="#a19d94"/>
        <stop offset=".7" stop-color="#67645d"/><stop offset="1" stop-color="#3b3935"/></linearGradient>
      <linearGradient id="${k.id("col")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#cbc5b8"/><stop offset=".45" stop-color="#5f5b52"/>
        <stop offset="1" stop-color="#26241f"/></linearGradient>
      <linearGradient id="${k.id("bev")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#8a8373"/><stop offset="1" stop-color="#2e2b27"/></linearGradient>
      <linearGradient id="${k.id("ft")}" x1="0" y1="1" x2="0" y2="0">
        <stop offset="0" stop-color="#ffb340" stop-opacity=".75"/>
        <stop offset=".55" stop-color="#ffb340" stop-opacity=".18"/>
        <stop offset="1" stop-color="#ffb340" stop-opacity="0"/></linearGradient>`;
    return {top, front, bracket, defs};
  },
};
