/* One card per GPU, however many the machine has (none included). */
import {$,set,esc,gpuShort} from "./util.js";
import {gpuISO} from "./gpu-art.js";

const SLOTS=48;

function build(el,g,slot){
  el.dataset.uuid=g.uuid||"";
  el.innerHTML=`
    <div class="gpu-head">
      <span class="name"><em>${esc(g.index)}</em>${esc(gpuShort(g.name))}<span class="m">${g.mem_total?Math.round(g.mem_total/1024)+" GB":""}</span></span>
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

function update(el,g,slot,hist){
  const util=g.util??0, temp=g.temp_c??30;
  const h=(hist&&hist.length>1?hist:Array(SLOTS).fill([util,temp]));
  const n=h.length, W=240, H=56;
  const xs=i=>n>1?Math.min(W-2,Math.max(2,i/(n-1)*W)):W;  // stretch to full width as history grows
  const yU=v=>H-v/100*H;
  const yT=t=>H-Math.max(0,Math.min(1,(t-25)/(95-25)))*H;
  const up=h.map((d,i)=>`${xs(i).toFixed(1)},${yU(d[0]).toFixed(1)}`).join(" ");
  const tp=h.map((d,i)=>`${xs(i).toFixed(1)},${yT(d[1]).toFixed(1)}`).join(" ");
  $(slot+"-uline").setAttribute("points",up);
  $(slot+"-tline").setAttribute("points",tp);
  $(slot+"-area").setAttribute("d",`M${xs(0).toFixed(1)},${H} L${up.replace(/ /g," L")} L${W},${H} Z`);
  set(slot+"-peak","peak "+Math.round(Math.max(...h.map(d=>d[0])))+"%");
  $(slot+"-udot").setAttribute("cx",W); $(slot+"-udot").setAttribute("cy",yU(h[n-1][0]));
  $(slot+"-tdot").setAttribute("cx",W); $(slot+"-tdot").setAttribute("cy",yT(h[n-1][1]));

  set(slot+"-util",Math.round(util));
  set(slot+"-temp",g.temp_c??"--");
  set(slot+"-fan",g.fan??"--");
  set(slot+"-pw",g.power_w!=null?g.power_w.toFixed(0):"--");
  set(slot+"-cap",g.power_limit!=null?Math.round(g.power_limit):"--");

  const fan=g.fan??0, spinVal=Math.max(fan,util>20?util:0), spinning=spinVal>0;
  el.querySelectorAll(".blades").forEach(b=>b.classList.toggle("paused",!spinning));
  el.style.setProperty("--dur",(2.6-Math.min(100,spinVal)/75).toFixed(2)+"s");
  el.querySelectorAll(".ledbar").forEach(x=>x.setAttribute("opacity",(0.22+util/100*0.78).toFixed(2)));
  el.querySelectorAll(".rim").forEach(x=>x.setAttribute("opacity",(0.18+util/100*0.62).toFixed(2)));
  const heat=Math.max(0,Math.min(1,(temp-48)/42));
  el.querySelectorAll(".haze").forEach(x=>x.setAttribute("opacity",(0.04+heat*0.30).toFixed(2)));
  const t=g.temp_c??0;
  const rgb=t>=80?"232,92,92":t>=68?"240,160,60":"90,169,255";
  el.style.setProperty("--glow",`rgba(${rgb},${(0.05+util/100*0.30).toFixed(3)})`);
  const bd=$(slot+"-badge");
  if(fan===0&&util<8){bd.className="badge quiet";bd.textContent="fan stop"}
  else if(util>80){bd.className="badge hot";bd.textContent="full load"}
  else if(util>20){bd.className="badge work";bd.textContent="working"}
  else{bd.className="badge";bd.textContent="idle"}
}

export function renderGpus(gpus,hist){
  const stage=$("gpus"); if(!stage)return;
  gpus=gpus||[];
  stage.classList.toggle("single",gpus.length===1);
  if(!gpus.length){
    if(!stage.querySelector(".gpu-none"))
      stage.innerHTML='<article class="gpu gpu-none"><div class="gpu-head"><span class="name">No GPU detected</span>'+
        '<span class="badge">cpu only</span></div></article>';
    return;
  }
  stage.querySelector(".gpu-none")?.remove();
  const keep=new Set();
  gpus.forEach((g,i)=>{
    const slot="gpu-"+g.index; keep.add(slot);
    let el=$(slot);
    if(!el){
      el=document.createElement("article"); el.className="gpu"; el.id=slot;
      el.setAttribute("aria-label",`GPU ${g.index}`);
    }
    if(el.parentNode!==stage||stage.children[i]!==el)stage.insertBefore(el,stage.children[i]||null);
    if(el.dataset.uuid!==(g.uuid||"")||!el.firstElementChild)build(el,g,slot);
    update(el,g,slot,(hist||[])[i]);
  });
  [...stage.children].forEach(c=>{if(!keep.has(c.id))c.remove()});
}

/* "1x RTX 3090 · 8x RTX 5060 Ti · 152 GB" from the detected cards. */
export function gpuSummary(gpus){
  if(!gpus||!gpus.length)return "";
  const counts=new Map();
  gpus.forEach(g=>{const n=gpuShort(g.name);counts.set(n,(counts.get(n)||0)+1)});
  const vram=gpus.reduce((a,g)=>a+(g.mem_total||0),0);
  const parts=[...counts].map(([n,c])=>`${c}× ${n}`);
  if(vram)parts.push(Math.round(vram/1024)+" GB");
  return parts.join(" · ");
}
