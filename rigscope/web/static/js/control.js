/* Masthead status, the runtime console and the allowlisted action buttons. */
import {$,set,config} from "./util.js";
import {postJSON} from "./api.js";
import {gpuSummary} from "./gpus.js";

const MODES={live:["live","up"],poll:["polling","warn"],paused:["paused",""],
  connecting:["connecting",""]};

/* Connection pill in the masthead: live stream, polling fallback or paused. */
export function renderMode(m){
  const el=$("s-live"); if(!el)return;
  const [label,cls]=MODES[m]||[m,""];
  el.querySelector("span").textContent=label;
  el.querySelector(".dot").className="dot "+cls;
  el.title={live:"Live: the panel pushes every update",
    poll:"Polling every 2 s (live stream unavailable)",
    paused:"Paused while the tab is hidden"}[m]||"Connecting to the panel";
}

const HARNESS_LABEL=config.label||"harness";
let endpoint="", lastActionAt=null, refresh=()=>{};

export function renderHeader(s){
  const services=s.services||{}, llm=s.llm||{}, hz=services.harness||{};
  const up=$("s-model"), dp=$("s-dsh");
  const llmUp=(services.llm&&services.llm.active)||(services.model&&services.model.active);
  up.querySelector(".dot").className="dot "+(llmUp?"up":"down");
  up.querySelector("span").textContent="model "+(llmUp?"up":"down");
  dp.querySelector(".dot").className="dot "+(hz.active?"up":"down");
  dp.querySelector("span").textContent=HARNESS_LABEL+" "+(hz.active?"up":"down");
  const d=Math.floor(s.uptime||0);
  set("s-uptime",`up ${Math.floor(d/86400)}d ${Math.floor(d%86400/3600)}h ${Math.floor(d%3600/60)}m`);
  const busy=((llm.metrics||{}).requests_processing||0)>0;
  $("s-gen").className="gen"+(busy?" on":"");
  const cpu=s.cpu||{};
  const sub=[gpuSummary(s.gpus),cpu.short_name].filter(Boolean).join(" · ");
  set("rig-sub",sub||"");
  set("s-host",s.host||"");
  if(s.host)document.title=`${s.host} · rigscope`;
}

export function renderRuntime(s){
  const llm=s.llm||{};
  const st=$("m-state");
  st.textContent=llm.health?"online":"offline"; st.classList.toggle("on",!!llm.health);
  set("net-req",((llm.metrics||{}).requests_processing||0)+" req");
  set("m-ctx2",llm.ctx?Number(llm.ctx).toLocaleString()+" tokens":"--");
  set("m-mode",llm.mode||"--");
  set("m-preset",llm.preset||"--");
  set("m-name",llm.model||"--");
  endpoint=llm.endpoint||endpoint;
  const ep=$("m-endpoint");
  if(endpoint){ep.href=endpoint+"/";ep.textContent=endpoint.replace(/^https?:\/\//,"")}
  else{ep.removeAttribute("href");ep.textContent="--"}
  $("btn-fast").classList.toggle("sel",llm.mode==="tensor");
  $("btn-long").classList.toggle("sel",llm.mode==="layer");

  const a=s.action||{};
  document.querySelectorAll("button[data-a]").forEach(b=>{
    if(b.dataset.a==="open_harness"||b.dataset.a==="open_llama")return;
    b.disabled=!!a.running;
  });
  const out=$("action-out");
  // Baseline from the first snapshot: an old result is not replayed on load,
  // but an action already running when the page opened reports when it ends.
  if(lastActionAt===null)lastActionAt=a.running?-1:(a.at||0);
  if(a.running){out.className="note";out.textContent="Working: "+a.label.replace(/_/g," ")+"…"}
  else if(a.detail&&lastActionAt!==a.at){
    out.className="note "+(a.ok?"ok":"bad");
    out.textContent=(a.ok?"":"Failed. ")+a.detail;
    lastActionAt=a.at;
  }
  set("f-left",new Date((s.time||Date.now()/1000)*1000).toLocaleString());
}

async function onAction(e){
  const b=e.target.closest("button[data-a]"); if(!b)return;
  const a=b.dataset.a;
  if(a==="open_harness"){
    const r=await postJSON("/api/action",{action:"harness_url"});
    window.open(r.url,"_blank","noopener"); return;
  }
  if(a==="open_llama"){
    if(endpoint)window.open(endpoint+"/","_blank","noopener");
    return;
  }
  if(a==="stop_all"&&!confirm("Stop every local AI service?\n\nComfyUI, llama.cpp, the model server and the harness will be shut down. The dashboard itself stays up."))return;
  const r=await postJSON("/api/action",{action:a});
  if(!r.ok){$("action-out").className="note bad";$("action-out").textContent=r.detail}
  refresh();
}

export function initControl(opts){
  refresh=opts.refresh||refresh;
  document.addEventListener("click",onAction);
  $("copy-ep").addEventListener("click",async()=>{
    const b=$("copy-ep");
    try{if(!endpoint)throw new Error("no endpoint");
      await navigator.clipboard.writeText(endpoint+"/");
      b.textContent="copied";setTimeout(()=>{b.textContent="copy"},1200);
    }catch(e){b.textContent="n/a"}
  });
}
