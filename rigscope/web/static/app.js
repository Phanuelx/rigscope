const $=id=>document.getElementById(id);
const RIG_HOME=(window.RIGSCOPE||{}).home||"~/llm";
let LAST_ENDPOINT="";
const HARNESS_LABEL=(window.RIGSCOPE||{}).label||"harness";
const fmtB=b=>{if(b==null)return"--";const u=["B","KB","MB","GB","TB"];let i=0;
  while(b>=1024&&i<u.length-1){b/=1024;i++}return b.toFixed(i?1:0)+" "+u[i]};
const fmtR=b=>{if(b==null)return"--";const k=b*8;return k>=1e9?(k/1e9).toFixed(1)+" Gb/s"
  :k>=1e6?(k/1e6).toFixed(1)+" Mb/s":(k/1e3).toFixed(0)+" kb/s"};
const set=(id,v)=>{const e=$(id);if(e)e.textContent=v};

/* ---------- GPU illustration ---------- */
function gpuISO(slot){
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

function gpuCard(g,slot,hist){
  const el=$(slot); if(!el) return;
  if(!g){el.innerHTML='<div class="gpu-head"><span class="name">Not detected</span></div>';return}
  el.classList.add("gpu");
  if(el.dataset.built!=="1"){
    el.dataset.built="1";
    el.innerHTML=`
      <div class="gpu-head">
        <span class="name"><em>${g.index}</em>${g.name.replace("NVIDIA GeForce ","")}<span class="m">${g.mem_total?Math.round(g.mem_total/1024)+" GB":""}</span></span>
        <span class="badge" id="${slot}-badge">--</span>
      </div>
      <div class="gpu-main">
        <div class="gpu-art">${gpuISO(slot)}</div>
        <div class="gpu-side">
          <div class="figures">
            <div class="fig"><b><span id="${slot}-util">0</span><s>%</s></b><span>load</span></div>
            <div class="fig"><b><span id="${slot}-temp">--</span><s>&deg;C</s></b><span>core temp</span></div>
            <div class="fig"><b><span id="${slot}-fan">--</span><s>%</s></b><span>fan</span></div>
            <div class="fig"><b><span id="${slot}-pw">--</span><s>W</s></b><span>of <span id="${slot}-cap">--</span> W</span></div>
          </div>
          <div class="trace">
            <div class="legend">
              <span><i style="background:#ffb340"></i>load</span>
              <span><i style="background:#ece9e2"></i>temp</span>
              <em id="${slot}-peak">peak 0%</em>
            </div>
            <svg viewBox="0 0 240 56" preserveAspectRatio="none" aria-hidden="true">
              <g stroke="#111a22" stroke-width="1">
                <line x1="0" y1="14" x2="240" y2="14"/><line x1="0" y1="28" x2="240" y2="28"/>
                <line x1="0" y1="42" x2="240" y2="42"/>
                <line x1="60" y1="0" x2="60" y2="56" stroke="#1a1a1a"/>
                <line x1="120" y1="0" x2="120" y2="56" stroke="#1a1a1a"/>
                <line x1="180" y1="0" x2="180" y2="56" stroke="#1a1a1a"/>
              </g>
              <path id="${slot}-area" fill="#ffb340" fill-opacity=".14" d=""/>
              <polyline id="${slot}-uline" fill="none" stroke="#ffb340" stroke-width="1.2"
                vector-effect="non-scaling-stroke"/>
              <polyline id="${slot}-tline" fill="none" stroke="#ece9e2" stroke-width="1.2"
                vector-effect="non-scaling-stroke" stroke-dasharray="3 3"/>
              <circle id="${slot}-udot" r="2.2" fill="#ffb340"/>
              <circle id="${slot}-tdot" r="2.2" fill="#ece9e2"/>
            </svg>
          </div>
        </div>
      </div>`;
  }

  const util=g.util??0, temp=g.temp_c??30;
  const h=(hist&&hist.length>1?hist:Array(48).fill([util,temp]));
  const n=h.length, W=240, H=56, SLOTS=48;
  const xs=i=>n>1?Math.min(W-2,Math.max(2,i/(n-1)*W)):W;  // stretch to full width as history grows
  const yU=v=>H-v/100*H;
  const yT=t=>H-Math.max(0,Math.min(1,(t-25)/(95-25)))*H;
  const up=h.map((d,i)=>`${xs(i).toFixed(1)},${yU(d[0]).toFixed(1)}`).join(" ");
  const tp=h.map((d,i)=>`${xs(i).toFixed(1)},${yT(d[1]).toFixed(1)}`).join(" ");
  $(slot+"-uline").setAttribute("points",up);
  $(slot+"-tline").setAttribute("points",tp);
  $(slot+"-area").setAttribute("d",
    `M${xs(0).toFixed(1)},${H} L${up.replace(/ /g," L")} L${W},${H} Z`);
  set(slot+"-peak","peak "+Math.round(Math.max(...h.map(d=>d[0])))+"%");
  const lastX=W;
  $(slot+"-udot").setAttribute("cx",lastX); $(slot+"-udot").setAttribute("cy",yU(h[n-1][0]));
  $(slot+"-tdot").setAttribute("cx",lastX); $(slot+"-tdot").setAttribute("cy",yT(h[n-1][1]));

  set(slot+"-util",Math.round(util));
  set(slot+"-temp",g.temp_c??"--");
  set(slot+"-fan",g.fan??"--");
  set(slot+"-pw",g.power_w!=null?g.power_w.toFixed(0):"--");
  set(slot+"-cap",g.power_limit??"--");

  const fan=g.fan??0, spinVal=Math.max(fan,util>20?util:0), spinning=spinVal>0;
  el.querySelectorAll(".blades").forEach(b=>
    b.classList.toggle("paused",!spinning));
  el.style.setProperty("--dur",(2.6-Math.min(100,spinVal)/75).toFixed(2)+"s");
  el.querySelectorAll(".ledbar").forEach(n=>
    n.setAttribute("opacity",(0.22+util/100*0.78).toFixed(2)));
  el.querySelectorAll(".rim").forEach(n=>
    n.setAttribute("opacity",(0.18+util/100*0.62).toFixed(2)));
  const heat=Math.max(0,Math.min(1,(temp-48)/42));
  el.querySelectorAll(".haze").forEach(n=>
    n.setAttribute("opacity",(0.04+heat*0.30).toFixed(2)));
  const t=g.temp_c??0;
  const rgb=t>=80?"232,92,92":t>=68?"240,160,60":"90,169,255";
  el.style.setProperty("--glow",`rgba(${rgb},${(0.05+util/100*0.30).toFixed(3)})`);
  const bd=$(slot+"-badge");
  if(fan===0&&util<8){bd.className="badge quiet";bd.textContent="fan stop"}
  else if(util>80){bd.className="badge hot";bd.textContent="full load"}
  else if(util>20){bd.className="badge work";bd.textContent="working"}
  else{bd.className="badge";bd.textContent="idle"}
}

/* ---------- system ---------- */
function spectrum(per){
  const el=$("spectrum");
  if(el.children.length!==per.length)
    el.innerHTML=per.map(()=>"<i></i>").join("");
  per.forEach((p,i)=>{const c=el.children[i];if(!c)return;
    const v=Math.max(3,p||0);
    c.style.height=v+"%";
    c.classList.toggle("hi",v>55);
  });
}

function toastAction(a){
  const n=$("action-out");
  n.className="note "+(a.ok?"ok":"bad");
  n.textContent=(a.ok?"":"Failed. ")+a.detail;
}

const FKEY="rig.fx";
function fxOn(){ try{return localStorage.getItem(FKEY)!=="0"}catch(e){return true} }
function applyFx(on){
  document.body.classList.toggle("nofx",!on);
  const b=$("fx-toggle");
  if(b){b.textContent=on?"FX on":"FX off";b.title="Animations: "+(on?"on":"off")}
  try{localStorage.setItem(FKEY,on?"1":"0")}catch(e){}
}
applyFx(fxOn());
$("fx-toggle").addEventListener("click",()=>
  applyFx(document.body.classList.contains("nofx")));

$("copy-ep").addEventListener("click",async()=>{
  const b=$("copy-ep");
  try{if(!LAST_ENDPOINT)throw new Error("no endpoint");
    await navigator.clipboard.writeText(LAST_ENDPOINT+"/");
    b.textContent="copied";setTimeout(()=>{b.textContent="copy"},1200);
  }catch(e){b.textContent="n/a"}
});

let BUILD=String((window.RIGSCOPE||{}).build||"");
async function buildWatch(){
  try{
    const r=await fetch("/api/build",{cache:"no-store"});
    const b=await r.json();
    if(String(b.build)!==BUILD) location.reload();
  }catch(e){}
}
setInterval(buildWatch,15000);

/* ---------- GPU power caps ---------- */
const PL={busy:false,gpus:[],installed:null};
function plMsg(kind,text){
  const n=$("pl-note"); if(!n)return;
  n.className="note pl-note"+(kind===true?" ok":kind===false?" bad":"");
  n.textContent=text;
}
function plFill(gpus,installed){
  PL.gpus=gpus||[];
  const first=PL.installed!==installed; PL.installed=!!installed;
  PL.gpus.forEach(g=>{
    const i=$("pl-"+g.index); if(!i)return;
    if(g.power_min!=null)i.min=Math.round(g.power_min);
    if(g.power_max!=null)i.max=Math.round(g.power_max);
    i.step=5;
    i.title=`${g.power_min??"?"}-${g.power_max??"?"} W supported · factory ${g.power_default??"?"} W`;
    if(document.activeElement!==i){
      const v=g.target_w!=null?g.target_w:g.power_limit;
      i.value=v!=null?Math.round(v):"";
    }
    i.classList.toggle("unsaved",
      g.target_w!=null&&g.power_limit!=null&&Math.abs(g.target_w-g.power_limit)>0.5);
  });
  $("pl-apply").disabled=!installed; $("pl-reset").disabled=!installed;
  if(!installed){
    plMsg(false,`Power control isn't installed - run: sudo ${RIG_HOME}/tools/install-power-control.sh`);
  }else if(first){
    plMsg(null,"Saved automatically; re-applied on every boot.");
  }
}
async function plSend(payload){
  if(PL.busy)return;
  PL.busy=true; plMsg(null,"applying...");
  try{
    const r=await (await fetch("/api/power",{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify(payload)})).json();
    plMsg(!!r.ok,r.ok?("Applied · "+r.detail):(r.detail||"failed"));
    if(r.gpus)plFill(r.gpus,true);
  }catch(e){plMsg(false,"request failed")}
  PL.busy=false;
}
$("pl-apply").addEventListener("click",()=>{
  const limits={};
  document.querySelectorAll("#pl-box input").forEach(i=>{
    const v=i.value.trim(); if(v!=="")limits[i.id.slice(3)]=Number(v);
  });
  if(!Object.keys(limits).length)return plMsg(false,"enter a wattage first");
  plSend({limits});
});
$("pl-reset").addEventListener("click",()=>{
  if(!confirm("Restore the factory power limits?\n\nThis can raise power draw and temperatures."))return;
  plSend({reset:PL.gpus.map(g=>g.index)});
});

async function tick(){
  let s; try{ s=await (await fetch("/api/stats")).json() }catch(e){ return }
  // header
  const up=$("s-model"), dp=$("s-dsh");
  const hz=s.services.harness||{};
  const llmUp=(s.services.llm&&s.services.llm.active)||(s.services.model&&s.services.model.active);
  up.querySelector(".dot").className="dot "+(llmUp?"up":"down");
  up.querySelector("span").textContent="model "+(llmUp?"up":"down");
  dp.querySelector(".dot").className="dot "+(hz.active?"up":"down");
  dp.querySelector("span").textContent=HARNESS_LABEL+" "+(hz.active?"up":"down");
  const d=Math.floor(s.uptime);
  set("s-uptime",`up ${Math.floor(d/86400)}d ${Math.floor(d%86400/3600)}h ${Math.floor(d%3600/60)}m`);
  const busy=(s.llm.metrics?.requests_processing||0)>0;
  $("s-gen").className="gen"+(busy?" on":"");
  // gpus
  const gh=s.gpu_hist||[];
  gpuCard(s.gpus[0],"gpu0",gh[0]); gpuCard(s.gpus[1],"gpu1",gh[1]);
  plFill(s.gpus||[],!!s.power_installed);
  // cpu
  set("cpu-util",s.cpu.usage??"--");
  $("cpu-bar").style.width=(s.cpu.usage||0)+"%";
  set("cpu-name",s.cpu.name.replace("Intel(R) Core(TM) ",""));
  set("cpu-temp",s.cpu.temp_c!=null?s.cpu.temp_c+" °C":"--");
  set("cpu-load","load "+s.cpu.load.join(" "));
  set("cpu-freq",s.cpu.freq_mhz?Math.round(s.cpu.freq_mhz)+" MHz":"");
  spectrum(s.cpu.per_core);
  // memory
  set("mem-pct",s.mem.percent);
  $("mem-bar").style.width=s.mem.percent+"%";
  set("mem-used",fmtB(s.mem.used)+" of "+fmtB(s.mem.total));
  set("mem-avail",fmtB(s.mem.available)+" free");
  set("swap-txt",s.mem.swap_total?fmtB(s.mem.swap_used)+" of "+fmtB(s.mem.swap_total):"none");
  $("swap-bar").style.width=(s.mem.swap_percent||0)+"%";
  set("swap-note",(s.mem.swap_percent||0)<1?"idle":fmtB(s.mem.swap_used));
  // storage
  set("disk-pct",s.disk.percent);
  $("disk-bar").style.width=s.disk.percent+"%";
  set("disk-free",fmtB(s.disk.free)+" free");
  set("disk-io",`r ${fmtB(s.disk.read_bps)}/s, w ${fmtB(s.disk.write_bps)}/s`);
  // network
  set("net-down",fmtR(s.disk.rx_bps));
  set("net-up","up "+fmtR(s.disk.tx_bps));
  set("net-if",s.disk.iface||"no link");
  // model
  set("m-health",s.llm.health?"online":"offline");
  const st=$("m-state");
  if(st){st.textContent=s.llm.health?"online":"offline";st.classList.toggle("on",!!s.llm.health)}
  set("net-req",(s.llm.metrics?.requests_processing||0)+" req");
  set("m-ctx",s.llm.ctx?Number(s.llm.ctx).toLocaleString():"--");
  set("m-ctx2",s.llm.ctx?Number(s.llm.ctx).toLocaleString()+" tokens":"--");
  set("m-mode",s.llm.mode||"--");
  set("m-name",s.llm.model||"--");
  LAST_ENDPOINT=s.llm.endpoint||LAST_ENDPOINT;
  const ep=$("m-endpoint");
  if(LAST_ENDPOINT){ep.href=LAST_ENDPOINT+"/";ep.textContent=LAST_ENDPOINT.replace(/^https?:\/\//,"");}
  else{ep.removeAttribute("href");ep.textContent="--";}

  $("btn-fast").classList.toggle("sel",s.llm.mode==="tensor");
  $("btn-long").classList.toggle("sel",s.llm.mode==="layer");
  // action state
  const a=s.action;
  document.querySelectorAll("button[data-a]").forEach(b=>{
    if(b.dataset.a==="open_harness"||b.dataset.a==="open_llama")return;
    b.disabled=a.running;
  });
  if(a.running)$("action-out").textContent="Working: "+a.label.replace(/_/g," ")+"…";
  else if(a.detail&&window._last!==a.at){window._last=a.at;toastAction(a)}
  set("f-left",new Date(s.time*1000).toLocaleString());
}

document.addEventListener("click",async e=>{
  const b=e.target.closest("button[data-a]"); if(!b) return;
  const a=b.dataset.a;
  if(a==="open_harness"){
    const r=await (await fetch("/api/action",{method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action:"harness_url"})})).json();
    window.open(r.url,"_blank"); return;
  }
  if(a==="open_llama"){
    if(LAST_ENDPOINT)window.open(LAST_ENDPOINT+"/","_blank");
    return;
  }
  if(a==="stop_all" && !confirm("Stop every local AI service?\n\nComfyUI, llama.cpp, the model server and the harness will be shut down. The dashboard itself stays up."))return;
  const r=await (await fetch("/api/action",{method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({action:a})})).json();
  if(!r.ok){$("action-out").className="note bad";$("action-out").textContent=r.detail}
  tick();
});

/* ---------- model manager ---------- */
let PM={models:[],mmproj:null};
const pmVal=id=>$(id).value;
function pmFill(sel,items,val){const e=$(sel);
  e.innerHTML=items.map(x=>`<option>${x}</option>`).join("");
  if(val!=null)e.value=val}
async function pmLoad(){
  let d; try{ d=await (await fetch("/api/models")).json() }catch(e){ return }
  PM=d;
  const weights=d.models.filter(m=>!m.mmproj&&!m.draft).map(m=>m.path);
  $("pm-model").innerHTML=weights.map(p=>`<option value="${p}">${p.split("/").pop()}</option>`).join("");
  const mm=d.models.filter(m=>m.mmproj).map(m=>m.path);
  $("pm-mmproj").innerHTML='<option value="">none</option>'+
    mm.map(p=>`<option value="${p}">${p.split("/").pop()}</option>`).join("");
  if(d.mmproj)$("pm-mmproj").value=d.mmproj;
  pmFill("pm-mode",d.modes);pmFill("pm-ck",d.cache_types,"q8_0");
  pmFill("pm-cv",d.cache_types,"q8_0");
  pmFill("pm-spec",d.spec_types);pmFill("pm-reason",d.reasoning);
  const p=await (await fetch("/api/presets")).json();
  $("pm-preset").innerHTML='<option value="">— new —</option>'+
    p.presets.map(x=>`<option value="${x.name}">${x.name}</option>`).join("");
  if(p.active){$("pm-preset").value=p.active;await pmSelect(p.active)}
}
async function pmSelect(name){
  if(!name)return;
  const c=await (await fetch("/api/preset?name="+encodeURIComponent(name))).json();
  if(c.error){pmNote(c.error,false);return}
  $("pm-name").value=c.name||"";$("pm-alias").value=c.alias||"";
  $("pm-port").value=c.port;$("pm-ctx").value=c.ctx;
  $("pm-mode").value=c.mode;$("pm-ngl").value=c.ngl??"all";
  $("pm-tsplit").value=c.tensor_split||"";$("pm-fit").value=c.fit_target;
  $("pm-ck").value=c.cache_k;$("pm-cv").value=c.cache_v;
  $("pm-spec").value=c.spec;$("pm-specn").value=c.spec_n_max;
  $("pm-par").value=c.parallel;$("pm-threads").value=c.threads;
  $("pm-reason").value=c.reasoning;
  if(c.model)$("pm-model").value=c.model;
  $("pm-mmproj").value=c.mmproj||"";
}
function pmCfg(){return {
  name:pmVal("pm-name"),model:pmVal("pm-model"),mmproj:pmVal("pm-mmproj"),
  alias:pmVal("pm-alias"),port:+pmVal("pm-port"),ctx:+pmVal("pm-ctx"),
  mode:pmVal("pm-mode"),ngl:pmVal("pm-ngl"),tensor_split:pmVal("pm-tsplit"),
  fit_target:+pmVal("pm-fit"),cache_k:pmVal("pm-ck"),cache_v:pmVal("pm-cv"),
  spec:pmVal("pm-spec"),spec_n_max:+pmVal("pm-specn"),
  parallel:+pmVal("pm-par"),threads:+pmVal("pm-threads"),reasoning:pmVal("pm-reason")
}}
function pmNote(txt,ok){const n=$("pm-note");n.className="note "+(ok?"ok":"bad");
  n.textContent=txt}
async function pmPost(path,body){
  return await (await fetch(path,{method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify(body)})).json()}
async function pmLog(){
  const cur=$("pm-preset").value;
  let d; try{ d=await (await fetch("/api/logs"+
    (cur?"?name="+encodeURIComponent(cur):""))).json() }catch(e){ return }
  const el=$("pm-log"),stick=el.scrollTop+el.clientHeight>=el.scrollHeight-40;
  el.textContent=d.log||"waiting for output\u2026";
  el.classList.toggle("empty",!d.log);
  if(stick)el.scrollTop=el.scrollHeight;
}
$("pm-preset").addEventListener("change",e=>pmSelect(e.target.value));
$("pm-model").addEventListener("change",e=>{
  const m=PM.models.find(x=>x.path===e.target.value);
  if(m&&m.ctx_train)$("pm-ctx").value=m.ctx_train;
  if(m&&!$("pm-name").value)
    $("pm-name").value=m.name.replace(/\.gguf$/i,"").toLowerCase()
      .replace(/[^a-z0-9._-]+/g,"-");
});
$("pm-save").addEventListener("click",async()=>{
  const r=await pmPost("/api/preset",pmCfg());
  pmNote(r.ok?"Saved preset "+r.preset.name:r.detail,r.ok); if(r.ok)pmLoad();
});
$("pm-launch").addEventListener("click",async()=>{
  const r=await pmPost("/api/launch",{cfg:pmCfg(),force:$("pm-force").checked});
  if(r.conflicts){
    pmNote("VRAM busy: "+r.conflicts.map(c=>c.process+" ("+c.mem_mb+" MB)").join(", ")+
      ". Stop it or tick the force box.",false);
  }else pmNote(r.ok?"Started "+r.preset:r.detail,r.ok);
  pmLog(); tick();
});
$("pm-stop").addEventListener("click",async()=>{
  const r=await pmPost("/api/stop",{});
  pmNote(r.ok?"Stopped":r.detail,r.ok); pmLog();
});
pmLoad().then(pmLog);
setInterval(pmLog,3000);

tick(); setInterval(tick,2000);
