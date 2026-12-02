/* Isometric GPU illustrations.

   One design per known model (RTX 3090, RTX 3060, RTX 5060 Ti) plus a generic
   card for everything else. All are drawn by one renderer from a small spec,
   at one shared scale, so a 3-slot 3090 looks bigger than a compact 5060 Ti.
   Original stylised drawings: no vendor logos or marks.

   gpus.js animates these classes from live readings: .blades (fan spin),
   .ledbar (light strips and fan halos), .rim (floor glow), .haze (heat) and
   .part (air). `slot` keeps SVG ids unique per card.

   Designs add their own gradients/masks through decorate().defs with k.id();
   those names must not reuse the renderer's: top plate rib sf sr bp sheen bl bs
   ring hub br cn led sh glow hz soft brush fv fm (a duplicate silently wins). */

import rtx3090 from "./designs/rtx3090.js";
import rtx3060 from "./designs/rtx3060.js";
import rtx5060ti from "./designs/rtx5060ti.js";
import GENERIC from "./designs/generic.js";

const U=0.866, V=0.5;                 // isometric projection
const VB={w:320,h:226};               // shared view box = shared scale
const f=n=>n.toFixed(1);

/* Blade outlines in unit space (tip radius ~1), pointing up. */
const BLADE={
  narrow:"M.09 -.15C.28 -.2 .5 -.42 .62 -.76C.64 -.86 .52 -.92 .42 -.88C.22 -.74 .08 -.5 .03 -.2Z",
  wide:"M.1 -.12C.4 -.16 .72 -.4 .86 -.62C.9 -.72 .76 -.84 .62 -.86C.4 -.84 .14 -.52 .03 -.18Z",
};
const BLADE_HI={
  narrow:"M.12 -.2C.3 -.28 .48 -.5 .56 -.74",
  wide:"M.14 -.17C.42 -.24 .66 -.44 .78 -.64",
};

/* Known models, first match wins. Each file in designs/ owns one design. */
export const DESIGNS=[rtx3090,rtx5060ti,rtx3060,GENERIC];
const byKey=Object.fromEntries(DESIGNS.map(d=>[d.key,d]));

/* Which design draws a card, from its name (nvidia-smi or sysfs). */
export function designFor(name){
  const n=String(name||"");
  return (DESIGNS.find(d=>d.match&&d.match.test(n))||GENERIC).key;
}

export const cham=(x0,y0,x1,y1,c)=>[[x0+c,y0],[x1-c,y0],[x1,y0+c],[x1,y1-c],[x1-c,y1],[x0+c,y1],[x0,y1-c],[x0,y0+c]];
export function rounded(x0,y0,x1,y1,r,n=5){
  const pts=[];
  for(const [cx,cy,a0] of [[x1-r,y0+r,-90],[x1-r,y1-r,0],[x0+r,y1-r,90],[x0+r,y0+r,180]])
    for(let i=0;i<=n;i++){const a=(a0+90*i/n)*Math.PI/180;pts.push([cx+r*Math.cos(a),cy+r*Math.sin(a)])}
  return pts;
}

export function gpuISO(slot,name,designKey){
  const key=designKey||designFor(name);
  const s=byKey[key]||GENERIC;
  const {W,D,H}=s, sh=s.shroud, fan=s.fan;
  const cx=W/2, cy=D/2;
  const ox=VB.w/2-(cx-cy)*U, oy=VB.h/2-(cx+cy)*V+H/2+4;
  const P=(x,y,z=0)=>[ox+(x-y)*U, oy+(x+y)*V-z];
  const pt=a=>{const q=P(a[0],a[1],a[2]||0);return f(q[0])+","+f(q[1])};
  const poly=(pts,attr)=>`<polygon points="${pts.map(pt).join(" ")}" ${attr}/>`;
  const L=(a,b,attr)=>{const p=P(...a),q=P(...b);
    return `<line x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(q[0])}" y2="${f(q[1])}" ${attr}/>`};
  const id=n=>`${n}-${slot}`, url=n=>`url(#${id(n)})`;
  const at=(pts,z)=>pts.map(([x,y])=>[x,y,z]);
  const outline=(x0,y0,x1,y1,c)=>sh.rounded?rounded(x0,y0,x1,y1,c):cham(x0,y0,x1,y1,c);
  const bpT=s.backplate?s.backplate.t:0;
  const kit={spec:s, P, pt, poly, L, at, id, url, cham, rounded, outline, f, cx, cy};
  const deco=(s.decorate&&s.decorate(kit))||{};
  const pcbX0=s.pcb.x0;

  /* ---- floor, shadow, glow ---- */
  const grid=[];
  const gx0=cx-280, gx1=cx+280, gy0=cy-210, gy1=cy+210;   // floor covers the whole view box
  for(let x=gx0;x<=gx1;x+=28)grid.push(L([x,gy0,0],[x,gy1,0],'stroke="#1a1916" stroke-width=".7"'));
  for(let y=gy0;y<=gy1;y+=28)grid.push(L([gx0,y,0],[gx1,y,0],'stroke="#1a1916" stroke-width=".7"'));
  const span=W+D;
  const sc=P(cx+6,cy+14,-8-bpT), rc=P(cx,cy,-4-bpT);
  const floor=`
    <g mask="${url("fm")}">
      ${poly([[gx0,gy0],[gx1,gy0],[gx1,gy1],[gx0,gy1]],'fill="#0d0c0b"')}
      <g>${grid.join("")}</g>
    </g>
    <ellipse cx="${f(sc[0])}" cy="${f(sc[1])}" rx="${f(span*.56)}" ry="${f(span*.2)}" fill="${url("sh")}"/>
    ${poly(at([[4,4],[W-4,4],[W-4,D-4],[4,D-4]],-bpT),`fill="#080808" opacity=".7" filter="${url("soft")}"`)}
    <ellipse class="rim" cx="${f(rc[0])}" cy="${f(rc[1])}" rx="${f(span*.47)}" ry="${f(span*.18)}"
      fill="${url("glow")}" opacity=".3"/>`;

  /* ---- backplate + circuit board (only the visible front and right faces) ---- */
  const slab=(x0,x1,z0,z1,front,right)=>
    poly([[x0,D,z0],[x1,D,z0],[x1,D,z1],[x0,D,z1]],front)+
    poly([[x1,0,z0],[x1,D,z0],[x1,D,z1],[x1,0,z1]],right);
  let base="";
  if(s.backplate)base+=slab(pcbX0,W,-bpT,0,`fill="${url("bp")}"`,'fill="#1b1a18"')+
    L([pcbX0+2,D,-bpT+.6],[W-2,D,-bpT+.6],'stroke="#8a8476" stroke-width=".5" opacity=".35"');
  base+=slab(pcbX0,W,0,3,'fill="#07130e"','fill="#06100b"')+
    L([pcbX0+3,D,1.5],[W-3,D,1.5],'stroke="#1f4a36" stroke-width=".6" opacity=".6"');

  /* ---- shroud sides, fin stack, power sockets ---- */
  const finTop=H-sh.skirt;
  let sides=poly([[0,D,3],[W,D,3],[W,D,H],[0,D,H]],`fill="${url("sf")}"`)+
            poly([[W,0,3],[W,D,3],[W,D,H],[W,0,H]],`fill="${url("sr")}"`);
  if(pcbX0>0)   // short board: the heatsink is open underneath at the far end
    sides+=poly([[0,D,-.5],[pcbX0,D,-.5],[pcbX0,D,3],[0,D,3]],'fill="#0a0a09"');
  const fx0=4, fx1=W-4;
  // fin backdrop: down to the board, and to the bottom where a short board leaves it open
  sides+=poly(pcbX0>0
    ?[[fx0,D,.5],[pcbX0,D,.5],[pcbX0,D,4.5],[fx1,D,4.5],[fx1,D,finTop],[fx0,D,finTop]]
    :[[fx0,D,4.5],[fx1,D,4.5],[fx1,D,finTop],[fx0,D,finTop]],'fill="#0a0a09"');
  const fins=[];
  for(let x=fx0+1.5;x<=fx1-1;x+=s.fins.gap){
    const zb=x<pcbX0?.8:4.8;
    fins.push(L([x,D,finTop-.4],[x,D,zb],'stroke="#040404" stroke-width="1.9"'));
    fins.push(L([x+1,D,finTop-1.2],[x+1,D,zb+.8],'stroke="#4a463e" stroke-width=".6" opacity=".45"'));
  }
  if(sh.skirt){
    sides+=L([0,D,finTop],[W,D,finTop],`stroke="${sh.edge}" stroke-width=".5" opacity=".35"`);
  }
  let sockets="";
  for(let i=0;i<(s.power.n||0);i++){
    const x=s.power.x+i*15, w=12, z0=4.6, z1=11.8;
    sockets+=poly([[x-2,D+.05,z0-1.6],[x+w+2,D+.05,z0-1.6],[x+w+2,D+.05,z1+1.6],[x-2,D+.05,z1+1.6]],'fill="#030303"');
    sockets+=poly([[x,D,z1],[x+w,D,z1],[x+w,D+3,z1],[x,D+3,z1]],'fill="#2c2a26"');
    sockets+=poly([[x,D+3,z0],[x+w,D+3,z0],[x+w,D+3,z1],[x,D+3,z1]],'fill="#171614" stroke="#3f3c35" stroke-width=".5"');
    for(let r=0;r<2;r++)for(let c=0;c<4;c++){
      const px=x+1.1+c*2.6, pz=z0+1+r*3.3;
      sockets+=poly([[px,D+3.05,pz],[px+1.8,D+3.05,pz],[px+1.8,D+3.05,pz+2.2],[px,D+3.05,pz+2.2]],'fill="#050505"');
    }
    sockets+=poly([[x+4,D+3,z1],[x+8,D+3,z1],[x+8,D+3,z1+1.3],[x+4,D+3,z1+1.3]],'fill="#3a3732"');
  }

  /* ---- I/O bracket at the right end ---- */
  const bx=W+2, by0=5, by1=D-5, bz0=-bpT-1, bz1=H+5;
  let bracket=poly([[bx,by0,bz0],[bx,by1,bz0],[bx,by1,bz1],[bx,by0,bz1]],
    `fill="${url("br")}" stroke="#5b564c" stroke-width=".6"`);
  if(s.bracket.ports){
    const n=s.bracket.ports, pw=(by1-by0-10)/n-3;
    for(let i=0;i<n;i++){
      const y=by0+5+i*(pw+3), z0=1.2, z1=i===n-1?7.4:8.6;     // last port: HDMI (lower)
      bracket+=poly([[bx+.1,y,z0],[bx+.1,y+pw,z0],[bx+.1,y+pw,z1],[bx+.1,y,z1]],'fill="#030303" stroke="#3b3934" stroke-width=".4"');
      bracket+=L([bx+.15,y+2,(z0+z1)/2],[bx+.15,y+pw-2,(z0+z1)/2],'stroke="#3a3833" stroke-width=".8"');
    }
    for(let z=12.5;z<=bz1-4;z+=6.2)
      for(let y=by0+4;y<=by1-9;y+=8.5)
        bracket+=poly([[bx+.1,y,z],[bx+.1,y+6,z],[bx+.1,y+6,z+3],[bx+.1,y,z+3]],'fill="#04070b"');
  }else{
    for(let k=0;k<3;k++)
      bracket+=poly([[bx,20+k*16,H-1],[bx,20+k*16,7],[bx,30+k*16,7],[bx,30+k*16,H-1]],'fill="#04080b"');
  }
  bracket+=poly([[bx,by0+2,bz1],[bx,by1-2,bz1],[bx+1.6,by1-4,bz1],[bx+1.6,by0+4,bz1]],'fill="#6c665a" opacity=".55"');
  const leds=[0,1,2].map(i=>{
    const q=P(bx+3.5,by0+8+i*5,bz1-4);
    return `<circle class="pled" cx="${f(q[0])}" cy="${f(q[1])}" r="1.2" fill="#ffb340"
      style="animation-delay:${(i*.45).toFixed(1)}s"/>`;
  }).join("");

  /* ---- top face: shell, plate and the model's shroud details ---- */
  const c=sh.corner;
  const shell=outline(0,0,W,D,c);
  let top=poly(at(shell,H),`fill="${url("top")}" stroke="${sh.edge}" stroke-width=".8"`)+
          poly(at(shell,H),`fill="${url("brush")}" opacity=".45"`)+
          poly(at(shell,H),`fill="${url("sheen")}" opacity=".9"`);
  if(s.topPlug){
    const kx=W-62, ky=13;
    top+=poly([[kx,ky,H],[kx+34,ky,H],[kx+34,ky+15,H],[kx,ky+15,H]],'fill="#151411" stroke="#433f38" stroke-width=".8"')+
         poly([[kx,ky,H+5],[kx+34,ky,H+5],[kx+34,ky+15,H+5],[kx,ky+15,H+5]],`fill="${url("cn")}"`)+
         poly([[kx,ky+15,H],[kx+34,ky+15,H],[kx+34,ky+15,H+5],[kx,ky+15,H+5]],'fill="#0b0a09"')+
         Array.from({length:8},(_,i)=>L([kx+4+i*3.7,ky+2,H+5.2],[kx+4+i*3.7,ky+13,H+5.2],'stroke="#04070b" stroke-width="1.6"')).join("");
  }

  /* ---- fans ---- */
  const R=fan.r, tip=R-2.6;
  const fans=fan.xs.map(fx=>{
    const q=P(fx,cy,H+2.4);
    const blades=Array.from({length:fan.blades},(_,i)=>`
      <g transform="rotate(${f(i*360/fan.blades)})">
        <path d="${BLADE[fan.shape]}" fill="${url("bl")}" stroke="#070707" stroke-width=".012"/>
        <path d="${BLADE_HI[fan.shape]}" fill="none" stroke="${url("bs")}" stroke-width=".022" opacity=".45"/>
      </g>`).join("");
    const screws=fan.ring?"":[45,135,225,315].map(a=>{
      const r=a*Math.PI/180;
      return `<circle cx="${f(Math.cos(r)*(R+1.8))}" cy="${f(Math.sin(r)*(R+1.8))}" r="1.5" fill="#131210"
        stroke="#59544a" stroke-width=".55"/>`}).join("");
    return `<g transform="translate(${f(q[0])},${f(q[1])}) scale(1,0.5774)">
      ${fan.halo?`<circle class="ledbar" r="${f(R+6.6)}" fill="none" stroke="${url("led")}" stroke-width="1.3" opacity=".5"/>`:""}
      <circle r="${f(R+4)}" fill="#050505"/>
      <circle r="${f(R+4)}" fill="none" stroke="#312e28" stroke-width="1.1"/>
      <circle r="${f(R+2.5)}" fill="none" stroke="${url("ring")}" stroke-width="1.6"/>
      <circle r="${f(R)}" fill="#080808"/>
      <circle r="${f(R)}" fill="none" stroke="#000" stroke-width="7" opacity=".7"/>
      <g class="blades">
        <g transform="scale(${f(tip)})">${blades}</g>
        ${fan.ring?`<circle r="${f(tip+.4)}" fill="none" stroke="${url("ring")}" stroke-width="1.5" opacity=".85"/>`:""}
        <circle r="${fan.hub}" fill="${url("hub")}" stroke="#534e45" stroke-width=".8"/>
        <circle r="${fan.hub}" fill="none" stroke="#000" stroke-width=".5" opacity=".55"/>
        <circle r="${f(fan.hub*.36)}" fill="#0d0c0b" stroke="#756e61" stroke-width=".5"/>
      </g>
      ${screws}
      <circle r="${f(R)}" fill="none" stroke="#afa591" stroke-width=".55" opacity=".22"/>
    </g>`;
  }).join("");

  /* ---- light strip on the front edge, air and heat ---- */
  const lz=H+.7;
  const ledbar=`<polygon class="ledbar" points="${[[s.led.x0,D-1,lz],[s.led.x1,D-1,lz],[s.led.x1,D+.6,lz],[s.led.x0,D+.6,lz]].map(pt).join(" ")}"
    fill="${url("led")}" opacity=".55" stroke="#0b0b0b" stroke-width=".4"/>`;
  const particles=fan.xs.map(fx=>Array.from({length:4},(_,i)=>{
    const q=P(fx+((i%2)-.5)*14,cy+(Math.floor(i/2)-.5)*10,H+9);
    return `<circle class="part" cx="${f(q[0])}" cy="${f(q[1])}" r="1.1" fill="#ffb340" opacity="0"
      style="animation-delay:${(i*.37+fx*.01).toFixed(2)}s"/>`}).join("")).join("");
  const haze=fan.xs.map((fx,i)=>{
    const q=P(fx,D-22,H+11);
    return `<ellipse class="haze" cx="${f(q[0])}" cy="${f(q[1])}" rx="${f(R*.7)}" ry="6"
      fill="#ece9e2" filter="${url("hz")}" opacity="0" style="animation-delay:${(i*.7).toFixed(1)}s"/>`}).join("");

  const [t0,t1,t2,t3]=sh.top, [f0,f1,f2]=sh.front, [s0,s1,s2]=sh.side;
  const bp=s.backplate?s.backplate.c:["#333","#111"];
  return `<svg class="iso" viewBox="0 0 ${VB.w} ${VB.h}" role="img" data-design="${key}"
      aria-label="Isometric ${s.label} illustration, fans and lighting driven by live load">
    <defs>
      <linearGradient id="${id("top")}" x1="0" y1="0" x2=".75" y2="1">
        <stop offset="0" stop-color="${t0}"/><stop offset=".22" stop-color="${t1}"/>
        <stop offset=".6" stop-color="${t2}"/><stop offset="1" stop-color="${t3}"/></linearGradient>
      <linearGradient id="${id("plate")}" x1="0" y1="0" x2=".6" y2="1">
        <stop offset="0" stop-color="${t1}"/><stop offset=".5" stop-color="${t2}"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="${id("rib")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#8f8774"/><stop offset=".5" stop-color="${t1}"/>
        <stop offset="1" stop-color="${t2}"/></linearGradient>
      <linearGradient id="${id("sf")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="${f0}"/><stop offset=".45" stop-color="${f1}"/>
        <stop offset="1" stop-color="${f2}"/></linearGradient>
      <linearGradient id="${id("sr")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="${s0}"/><stop offset=".5" stop-color="${s1}"/>
        <stop offset="1" stop-color="${s2}"/></linearGradient>
      <linearGradient id="${id("bp")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="${bp[1]}"/><stop offset=".5" stop-color="${bp[0]}"/>
        <stop offset="1" stop-color="${bp[1]}"/></linearGradient>
      <linearGradient id="${id("sheen")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#f3f0e9" stop-opacity=".16"/>
        <stop offset=".35" stop-color="#f3f0e9" stop-opacity=".04"/>
        <stop offset=".6" stop-color="#000" stop-opacity="0"/>
        <stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
      <linearGradient id="${id("bl")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#57524a"/><stop offset=".55" stop-color="#28262222"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="${id("bs")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#b3aea4" stop-opacity=".75"/>
        <stop offset="1" stop-color="#b3aea4" stop-opacity="0"/></linearGradient>
      <linearGradient id="${id("ring")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#c9bea7"/><stop offset=".45" stop-color="#7d7668"/>
        <stop offset="1" stop-color="#48443c"/></linearGradient>
      <radialGradient id="${id("hub")}" cx=".35" cy=".3">
        <stop offset="0" stop-color="#5c574d"/><stop offset=".6" stop-color="#2a2823"/>
        <stop offset="1" stop-color="#0b0b0b"/></radialGradient>
      <linearGradient id="${id("br")}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#58534a"/><stop offset=".5" stop-color="#2a2722"/>
        <stop offset="1" stop-color="#101010"/></linearGradient>
      <linearGradient id="${id("cn")}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#35322c"/><stop offset="1" stop-color="#0d0d0d"/></linearGradient>
      <linearGradient id="${id("led")}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#ffb340"/><stop offset=".45" stop-color="#ffd88f"/>
        <stop offset="1" stop-color="#ffb340"/></linearGradient>
      <radialGradient id="${id("sh")}">
        <stop offset="0" stop-color="#000" stop-opacity=".72"/>
        <stop offset=".65" stop-color="#000" stop-opacity=".28"/>
        <stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
      <radialGradient id="${id("glow")}">
        <stop offset="0" stop-color="var(--glowc,#ffb340)" stop-opacity=".5"/>
        <stop offset="1" stop-color="var(--glowc,#ffb340)" stop-opacity="0"/></radialGradient>
      <radialGradient id="${id("fv")}" cx=".5" cy=".52" r=".62">
        <stop offset=".5" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
      <mask id="${id("fm")}" maskUnits="userSpaceOnUse" x="0" y="0" width="${VB.w}" height="${VB.h}">
        <rect width="${VB.w}" height="${VB.h}" fill="${url("fv")}"/></mask>
      <filter id="${id("hz")}" x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur stdDeviation="3.2"/></filter>
      <filter id="${id("soft")}" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="5"/></filter>
      ${deco.defs||""}
      <pattern id="${id("brush")}" width="6" height="6" patternUnits="userSpaceOnUse"
        patternTransform="rotate(28)">
        <line x1="0" y1="0" x2="0" y2="6" stroke="#bdb29d" stroke-width=".45" opacity=".35"/>
      </pattern>
    </defs>
    ${floor}
    <g class="scene">
      ${base}${deco.under||""}${sides}${fins.join("")}${sockets}${deco.front||""}
      ${top}${deco.top||""}${fans}${deco.over||""}${bracket}${deco.bracket||""}${ledbar}${leds}${particles}${haze}
    </g>
  </svg>`;
}
