/* GPU cards, however many the machine has (none included).

   Two views share one card body (figures, VRAM, trace, power with an inline
   cap input): "detailed" cards with the isometric illustration (the default)
   and "compact" tiles that fit many GPUs per row. The choice is remembered
   per browser. */
import {$,set,esc,gpuShort} from "./util.js";
import {gpuISO} from "./gpu-art.js";
import {traceMarkup,drawTrace} from "./trace.js";

const KEY="rig.gpuview";
const DENSE_FROM=3;          // this many GPUs or more: smaller cards, more per row
let view=null;               // "compact" | "detailed" | null (not chosen yet)
let rerender=()=>{};

const gb=mib=>mib==null?"--":(mib/1024).toFixed(mib>=10240?0:1);

function storedView(){try{return localStorage.getItem(KEY)}catch(e){return null}}

export function currentView(){
  return view||storedView()||"detailed";
}

export function setView(v){
  view=v;
  try{localStorage.setItem(KEY,v)}catch(e){}
  rerender();
}

function figure(slot,key,label,unit){
  return `<div class="fig"><b><span id="${slot}-${key}">--</span><s>${unit}</s></b><span>${label}</span></div>`;
}

function body(g,slot,canCap){
  const cap=canCap
    ?`<label class="cap" title="Power cap for GPU ${esc(g.index)}">
        <input class="cap-input" id="pl-${esc(g.index)}" data-gpu="${esc(g.index)}" type="number"
          inputmode="numeric" step="5" aria-label="Power cap for GPU ${esc(g.index)} in watts"><em>W cap</em></label>`
    :`<span class="cap-ro"><span id="${slot}-cap">--</span> W cap</span>`;
  return `
    <div class="figures">
      ${figure(slot,"util","load","%")}
      ${figure(slot,"temp","temp","°C")}
      ${figure(slot,"fan","fan","%")}
      ${figure(slot,"clk","clock","MHz")}
    </div>
    <div class="bar-row">
      <div class="bar-top"><span>VRAM</span><span><b id="${slot}-vram">--</b> / ${gb(g.mem_total)} GB</span></div>
      <div class="meter"><i id="${slot}-vbar"></i></div>
    </div>
    ${traceMarkup(slot)}
    <div class="bar-row power-row">
      <div class="bar-top"><span>Power <b id="${slot}-pw">--</b> W</span>${cap}</div>
      <div class="meter thin"><i id="${slot}-pbar"></i></div>
    </div>`;
}

function build(el,g,slot,mode,canCap){
  el.dataset.key=cardKey(g,mode,canCap);
  el.className="gpu "+mode;
  el.innerHTML=`
    <div class="gpu-head">
      <span class="name"><em>${esc(g.index)}</em><span class="nm">${esc(gpuShort(g.name))}</span><span class="m">${g.mem_total?Math.round(g.mem_total/1024)+" GB":""}${g.vendor&&g.vendor!=="nvidia"?" · "+esc(g.vendor):""}</span></span>
      <span class="badge" id="${slot}-badge">--</span>
    </div>
    <div class="gpu-main">
      ${mode==="detailed"?`<div class="gpu-art">${gpuISO(slot,g.name)}</div>`:""}
      <div class="gpu-side">${body(g,slot,canCap)}</div>
    </div>`;
}

const cardKey=(g,mode,canCap)=>`${g.uuid||g.index}|${mode}|${canCap?1:0}`;

function update(el,g,slot,hist,mode){
  const util=g.util??0, temp=g.temp_c??30;
  drawTrace(slot,hist,util,temp);

  set(slot+"-util",g.util!=null?Math.round(util):"--");
  set(slot+"-temp",g.temp_c!=null?Math.round(g.temp_c):"--");
  set(slot+"-fan",g.fan!=null?Math.round(g.fan):"--");
  set(slot+"-clk",g.clock_sm!=null?Math.round(g.clock_sm):"--");
  set(slot+"-vram",gb(g.mem_used));
  const vp=g.mem_used!=null&&g.mem_total?Math.min(100,100*g.mem_used/g.mem_total):0;
  $(slot+"-vbar").style.width=vp+"%";
  set(slot+"-pw",g.power_w!=null?g.power_w.toFixed(0):"--");
  set(slot+"-cap",g.power_limit!=null?Math.round(g.power_limit):"--");
  const pp=g.power_w!=null&&g.power_limit?Math.min(100,100*g.power_w/g.power_limit):0;
  $(slot+"-pbar").style.width=pp+"%";

  const fan=g.fan??0, spinVal=Math.max(fan,util>20?util:0);
  if(mode==="detailed"){
    el.querySelectorAll(".blades").forEach(b=>b.classList.toggle("paused",spinVal<=0));
    el.style.setProperty("--dur",(2.6-Math.min(100,spinVal)/75).toFixed(2)+"s");
    el.querySelectorAll(".ledbar").forEach(x=>x.setAttribute("opacity",(0.22+util/100*0.78).toFixed(2)));
    el.querySelectorAll(".rim").forEach(x=>x.setAttribute("opacity",(0.18+util/100*0.62).toFixed(2)));
    const heat=Math.max(0,Math.min(1,(temp-48)/42));
    el.querySelectorAll(".haze").forEach(x=>x.setAttribute("opacity",(0.04+heat*0.30).toFixed(2)));
  }
  const t=g.temp_c??0;
  const rgb=t>=80?"232,92,92":t>=68?"240,160,60":"90,169,255";
  el.style.setProperty("--glow",`rgba(${rgb},${(0.05+util/100*0.30).toFixed(3)})`);
  el.style.setProperty("--load",(util/100).toFixed(3));
  const bd=$(slot+"-badge");
  if(t>=85){bd.className="badge hot";bd.textContent="hot"}
  else if(util>80){bd.className="badge hot";bd.textContent="full load"}
  else if(util>20){bd.className="badge work";bd.textContent="working"}
  else if(fan===0&&util<8){bd.className="badge quiet";bd.textContent="fan stop"}
  else{bd.className="badge";bd.textContent="idle"}
}

export function renderGpus(gpus,hist,powerInstalled){
  const stage=$("gpus"); if(!stage)return;
  gpus=gpus||[];
  const mode=currentView();
  stage.dataset.view=mode;
  stage.classList.toggle("single",gpus.length===1);
  stage.classList.toggle("dense",gpus.length>=DENSE_FROM);    // bigger rigs: smaller cards
  set("gpu-count",gpus.length?String(gpus.length):"");
  const seg=document.querySelector(".gpus-panel .seg"); if(seg)seg.hidden=!gpus.length;
  for(const [id,v] of [["view-detailed","detailed"],["view-compact","compact"]]){
    const b=$(id); if(b)b.setAttribute("aria-pressed",String(mode===v));
  }
  if(!gpus.length){
    if(!stage.querySelector(".gpu-none"))
      stage.innerHTML='<article class="gpu gpu-none"><div class="gpu-head"><span class="name">No GPU detected</span>'+
        '<span class="badge">cpu only</span></div><p>The panel reads NVIDIA cards through <code>nvidia-smi</code> '+
        'and AMD cards through the amdgpu driver. CPU, memory, disk and network keep working without one.</p></article>';
    return;
  }
  stage.querySelector(".gpu-none")?.remove();
  const keep=new Set();
  gpus.forEach((g,i)=>{
    const slot="gpu-"+g.index; keep.add(slot);
    const canCap=!!powerInstalled&&g.power_settable!==false;
    let el=$(slot);
    if(!el){
      el=document.createElement("article"); el.id=slot;
      el.setAttribute("aria-label",`GPU ${g.index}`);
    }
    if(el.parentNode!==stage||stage.children[i]!==el)stage.insertBefore(el,stage.children[i]||null);
    if(el.dataset.key!==cardKey(g,mode,canCap))build(el,g,slot,mode,canCap);
    update(el,g,slot,(hist||[])[i],mode);
  });
  [...stage.children].forEach(c=>{if(!keep.has(c.id))c.remove()});
}

export function initGpus(opts={}){
  rerender=opts.rerender||rerender;
  $("view-compact")?.addEventListener("click",()=>setView("compact"));
  $("view-detailed")?.addEventListener("click",()=>setView("detailed"));
}

/* "1x RTX 3090 · 8x RTX 5060 Ti · 151 GB" from the detected cards. */
export function gpuSummary(gpus){
  if(!gpus||!gpus.length)return "";
  const counts=new Map();
  gpus.forEach(g=>{const n=gpuShort(g.name);counts.set(n,(counts.get(n)||0)+1)});
  const vram=gpus.reduce((a,g)=>a+(g.mem_total||0),0);
  const parts=[...counts].map(([n,c])=>`${c}× ${n}`);
  if(vram)parts.push(Math.round(vram/1024)+" GB");
  return parts.join(" · ");
}
