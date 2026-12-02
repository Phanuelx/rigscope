/* Isometric graphics-card illustration. `slot` keeps SVG ids unique per card;
   fans, LEDs and haze are animated by CSS and by gpus.js from live load. */
export function gpuISO(slot){
  const U=0.866, V=0.5, ox=190, oy=58;
  const P=(x,y,z=0)=>[ox+(x-y)*U, oy+(x+y)*V-z];
  const f=n=>n.toFixed(1);
  const pt=a=>{const q=P(a[0],a[1],a[2]||0);return f(q[0])+","+f(q[1])};
  const poly=(pts,attr)=>`<polygon points="${pts.map(pt).join(" ")}" ${attr}/>`;
  const L=(a,b,attr)=>{const p=P(a[0],a[1],a[2]||0),q=P(b[0],b[1],b[2]||0);
    return `<line x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(q[0])}" y2="${f(q[1])}" ${attr}/>`};

  const W=188, D=94, H=24, C=7;
  const cham=(x0,y0,x1,y1,c)=>[
    [x0+c,y0],[x1-c,y0],[x1,y0+c],[x1,y1-c],[x1-c,y1],[x0+c,y1],[x0,y1-c],[x0,y0+c]];

  const fan=(cx,cy,r)=>{
    const c=P(cx,cy,H+3);
    const blades=Array.from({length:11},(_,i)=>`
      <g transform="rotate(${f(i*360/11)})">
        <path d="M2.6 -5.6 C10.6 -7.4 20.2 -14.8 24.8 -25 C25.9 -27.7 22.4 -29.2 19 -27.4
                 C10.2 -22.6 3.6 -14.8 1.4 -7.4 Z"
          fill="url(#bl-${slot})" stroke="#070b0f" stroke-width=".4"/>
        <path d="M3.4 -7.2 C10.4 -9.4 17.6 -15.4 21.6 -24"
          fill="none" stroke="url(#bs-${slot})" stroke-width=".6" opacity=".45"/>
      </g>`).join("");
    return `<g transform="translate(${f(c[0])},${f(c[1])}) scale(1,0.5774)">
      <circle r="${(r+4).toFixed(1)}" fill="#05090d"/>
      <circle r="${(r+4).toFixed(1)}" fill="none" stroke="#312e28" stroke-width="1.1"/>
      <circle r="${(r+2.6).toFixed(1)}" fill="none" stroke="url(#ring-${slot})" stroke-width="1.6"/>
      <circle r="${r}" fill="#080808"/>
      <circle r="${r}" fill="none" stroke="#000" stroke-width="7" opacity=".7"/>
      <g class="blades">${blades}
        <circle r="8.8" fill="url(#hub-${slot})" stroke="#534e45" stroke-width=".8"/>
        <circle r="8.8" fill="none" stroke="#000" stroke-width=".5" opacity=".55"/>
        <circle r="3.2" fill="#0d0c0b"/>
        <circle r="3.2" fill="none" stroke="#756e61" stroke-width=".5"/>
      </g>
      ${[45,135,225,315].map(a=>{
        const rad=a*Math.PI/180, sx=Math.cos(rad)*(r+1.8), sy=Math.sin(rad)*(r+1.8);
        return `<circle cx="${f(sx)}" cy="${f(sy)}" r="1.5" fill="#131210"
          stroke="#59544a" stroke-width=".55"/>`;
      }).join("")}
      <circle r="${r}" fill="none" stroke="#afa591" stroke-width=".55" opacity=".22"/>
    </g>`;
  };

  const grid=[];
  for(let x=-28;x<=W+28;x+=28) grid.push(L([x,-28,0],[x,D+28,0],'stroke="#1a1916" stroke-width=".7"'));
  for(let y=-28;y<=D+28;y+=28) grid.push(L([-28,y,0],[W+28,y,0],'stroke="#1a1916" stroke-width=".7"'));

  const fins=[];
  for(let x=26;x<=W-16;x+=6.4){
    fins.push(L([x,D,H-4],[x,D,5],'stroke="#080808" stroke-width="2.3"'));
    fins.push(L([x+1.1,D,H-5],[x+1.1,D,6],'stroke="#47433b" stroke-width=".6" opacity=".45"'));
  }

  const screws=[[13,13],[W-13,13],[13,D-13],[W-13,D-13]].map(([x,y])=>{
    const c=P(x,y,H+1);
    return `<g transform="translate(${f(c[0])},${f(c[1])}) scale(1,0.5774)">
      <circle r="2.7" fill="#131210" stroke="#59544a" stroke-width=".7"/>
      <line x1="-1.5" y1="0" x2="1.5" y2="0" stroke="#686256" stroke-width=".7"/>
    </g>`;
  }).join("");

  const connX=W-62, connY=13;
  const connector=`
    ${poly([[connX,connY,H],[connX+34,connY,H],[connX+34,connY+15,H],[connX,connY+15,H]],
      'fill="#151411" stroke="#433f38" stroke-width=".8"')}
    ${poly([[connX,connY,H+5],[connX+34,connY,H+5],[connX+34,connY+15,H+5],[connX,connY+15,H+5]],
      'fill="url(#cn-'+slot+')"')}
    ${poly([[connX,connY+15,H],[connX+34,connY+15,H],[connX+34,connY+15,H+5],[connX,connY+15,H+5]],
      'fill="#0b0a09"')}
    ${Array.from({length:8},(_,i)=>{
      const x=connX+4+i*3.7;
      return L([x,connY+2,H+5.2],[x,connY+13,H+5.2],'stroke="#04070b" stroke-width="1.6"');
    }).join("")}`;

  const ledPts=[[9,D-1,H+1.2],[W-9,D-1,H+1.2],[W-9,D+1.4,H+1.2],[9,D+1.4,H+1.2]];

  const particles=(x,y,n)=>Array.from({length:n},(_,i)=>{
    const q=P(x+((i%3)-1)*10, y+(Math.floor(i/3)-0.5)*8, H+9);
    return `<circle class="part" cx="${f(q[0])}" cy="${f(q[1])}" r="1.1"
      fill="#ffb340" opacity="0" style="animation-delay:${(i*0.29).toFixed(2)}s"/>`;
  }).join("");

  const haze=Array.from({length:3},(_,i)=>{
    const q=P(44+i*54, D-26, H+11);
    return `<ellipse class="haze" cx="${f(q[0])}" cy="${f(q[1])}" rx="22" ry="6"
      fill="#ece9e2" filter="url(#hz-${slot})" opacity="0"
      style="animation-delay:${(i*0.7).toFixed(1)}s"/>`;
  }).join("");

  const leds=[0,1,2].map(i=>{
    const q=P(W+6, 30+i*14, 11);
    return `<circle class="pled" cx="${f(q[0])}" cy="${f(q[1])}" r="1.4" fill="#ffb340"
      style="animation-delay:${(i*0.45).toFixed(1)}s"/>`;
  }).join("");

  return `<svg class="iso" viewBox="90 22 290 190" role="img"
      aria-label="Isometric graphics card, fans and lighting driven by live load">
    <defs>
      <linearGradient id="top-${slot}" x1="0" y1="0" x2=".75" y2="1">
        <stop offset="0" stop-color="#6a6458"/><stop offset=".22" stop-color="#444038"/>
        <stop offset=".55" stop-color="#2c2924"/><stop offset=".82" stop-color="#1c1b18"/>
        <stop offset="1" stop-color="#141311"/></linearGradient>
      <linearGradient id="plate-${slot}" x1="0" y1="0" x2=".6" y2="1">
        <stop offset="0" stop-color="#2f2c27"/><stop offset=".5" stop-color="#1d1c18"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="sf-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#262420"/><stop offset=".45" stop-color="#151411"/>
        <stop offset="1" stop-color="#05090d"/></linearGradient>
      <linearGradient id="sr-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#1f1d1a"/><stop offset=".5" stop-color="#11100e"/>
        <stop offset="1" stop-color="#040709"/></linearGradient>
      <linearGradient id="sheen-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#f3f0e9" stop-opacity=".16"/>
        <stop offset=".35" stop-color="#f3f0e9" stop-opacity=".04"/>
        <stop offset=".6" stop-color="#000" stop-opacity="0"/>
        <stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient>
      <linearGradient id="bl-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#534e45"/><stop offset=".55" stop-color="#272521"/>
        <stop offset="1" stop-color="#0b0b0b"/></linearGradient>
      <linearGradient id="bs-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#b3aea4" stop-opacity=".75"/>
        <stop offset="1" stop-color="#b3aea4" stop-opacity="0"/></linearGradient>
      <linearGradient id="ring-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#c9bea7"/><stop offset=".45" stop-color="#7d7668"/>
        <stop offset="1" stop-color="#48443c"/></linearGradient>
      <radialGradient id="hub-${slot}" cx=".35" cy=".3">
        <stop offset="0" stop-color="#5c574d"/><stop offset=".6" stop-color="#2a2823"/>
        <stop offset="1" stop-color="#0b0b0b"/></radialGradient>
      <linearGradient id="br-${slot}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#4e4941"/><stop offset=".5" stop-color="#26231f"/>
        <stop offset="1" stop-color="#0f0f0f"/></linearGradient>
      <linearGradient id="cn-${slot}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#35322c"/><stop offset="1" stop-color="#0d0d0d"/></linearGradient>
      <linearGradient id="pcb-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#0b1712"/><stop offset=".5" stop-color="#07100c"/>
        <stop offset="1" stop-color="#040a08"/></linearGradient>
      <linearGradient id="led-${slot}" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#ffb340"/><stop offset=".45" stop-color="#ffd88f"/>
        <stop offset="1" stop-color="#ffb340"/></linearGradient>
      <radialGradient id="sh-${slot}">
        <stop offset="0" stop-color="#000" stop-opacity=".72"/>
        <stop offset=".65" stop-color="#000" stop-opacity=".28"/>
        <stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
      <radialGradient id="glow-${slot}">
        <stop offset="0" stop-color="var(--glowc,#ffb340)" stop-opacity=".5"/>
        <stop offset="1" stop-color="var(--glowc,#ffb340)" stop-opacity="0"/></radialGradient>
      <filter id="hz-${slot}" x="-60%" y="-60%" width="220%" height="220%">
        <feGaussianBlur stdDeviation="3.2"/></filter>
      <filter id="soft-${slot}" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="5"/></filter>
      <pattern id="brush-${slot}" width="6" height="6" patternUnits="userSpaceOnUse"
        patternTransform="rotate(28)">
        <line x1="0" y1="0" x2="0" y2="6" stroke="#bdb29d" stroke-width=".45" opacity=".35"/>
      </pattern>
    </defs>

    <g class="scene">
      <polygon points="${[[-30,-30],[W+30,-30],[W+30,D+30],[-30,D+30]].map(pt).join(" ")}"
        fill="#0d0c0b" stroke="#1e1c19"/>
      <g>${grid.join("")}</g>

      <ellipse cx="${f(P(W/2+6,D/2+14,-8)[0])}" cy="${f(P(W/2+6,D/2+14,-8)[1])}"
        rx="152" ry="54" fill="url(#sh-${slot})"/>
      <polygon points="${[[4,4,0],[W-4,4,0],[W-4,D-4,0],[4,D-4,0]].map(pt).join(" ")}"
        fill="#080808" opacity=".7" filter="url(#soft-${slot})"/>
      <ellipse class="rim" cx="${f(P(W/2,D/2,-4)[0])}" cy="${f(P(W/2,D/2,-4)[1])}"
        rx="126" ry="50" fill="url(#glow-${slot})" opacity=".3"/>

      ${poly([[-4,-4,0],[W+4,-4,0],[W+4,D+4,0],[-4,D+4,0]],
        'fill="url(#pcb-'+slot+')" stroke="#08120d" stroke-width=".6"')}
      ${poly([[-4,D+4,0],[W+4,D+4,0],[W+4,D+4,4],[-4,D+4,4]],'fill="#060f0b"')}
      ${poly([[W+4,-4,0],[W+4,D+4,0],[W+4,D+4,4],[W+4,-4,4]],'fill="#050c09"')}

      ${poly([[0,D,4],[W,D,4],[W,D,H],[0,D,H]],'fill="url(#sf-'+slot+')"')}
      ${poly([[W,0,4],[W,D,4],[W,D,H],[W,0,H]],'fill="url(#sr-'+slot+')"')}
      ${fins.join("")}

      ${poly([[W+2,7,0],[W+2,7,H+8],[W+2,D-7,H+8],[W+2,D-7,0]],'fill="url(#br-'+slot+')" stroke="#5b564c" stroke-width=".6"')}
      ${[0,1,2].map(k=>poly([[W+2,20+k*16,H-1],[W+2,20+k*16,7],[W+2,30+k*16,7],[W+2,30+k*16,H-1]],'fill="#04080b"')).join("")}
      ${poly([[W+2,7,H+8],[W+2,D-7,H+8],[W+3.6,D-9,H+8],[W+3.6,9,H+8]],'fill="#6c665a" opacity=".55"')}

      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),
        'fill="url(#top-'+slot+')" stroke="#777163" stroke-width=".8"')}
      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),'fill="url(#brush-'+slot+')" opacity=".5"')}
      ${poly(cham(0,0,W,D,C).map(([x,y])=>[x,y,H]),'fill="url(#sheen-'+slot+')" opacity=".9"')}

      ${poly(cham(8,8,W-8,D-8,6).map(([x,y])=>[x,y,H+0.8]),
        'fill="url(#plate-'+slot+')" stroke="#4f4a41" stroke-width=".7"')}
      ${poly(cham(8,8,W-8,D-8,6).map(([x,y])=>[x,y,H+0.8]),
        'fill="url(#brush-'+slot+')" opacity=".35"')}

      ${fan(W*0.30,D*0.5,31)}
      ${fan(W*0.70,D*0.5,31)}

      ${connector}
      ${screws}

      <polygon class="ledbar" points="${ledPts.map(pt).join(" ")}" fill="url(#led-${slot})"
        opacity=".55" stroke="#0b0b0b" stroke-width=".4"/>
      ${leds}
      ${particles(W*0.30,D*0.5,5)}
      ${particles(W*0.70,D*0.5,5)}
      ${haze}
    </g>
  </svg>`;
}
