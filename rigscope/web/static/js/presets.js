/* Model manager: GGUF picker, preset editor, launch/stop and the server log. */
import {$,set,options} from "./util.js";
import {getJSON,postJSON} from "./api.js";

let PM={models:[],mmproj:null}, refresh=()=>{};
const val=id=>$(id).value;
const base=p=>p.split("/").pop();

function note(txt,ok){const n=$("pm-note");n.className="note "+(ok?"ok":"bad");n.textContent=txt}

async function load(){
  let d; try{d=await getJSON("/api/models")}catch(e){return}
  PM=d;
  const weights=d.models.filter(m=>!m.mmproj&&!m.draft).map(m=>[m.path,base(m.path)]);
  options("pm-model",weights.length?weights:[["","no .gguf files found"]]);
  const mm=d.models.filter(m=>m.mmproj).map(m=>[m.path,base(m.path)]);
  options("pm-mmproj",[["","none"],...mm],d.mmproj||"");
  options("pm-mode",d.modes);
  options("pm-ck",d.cache_types,"q8_0");
  options("pm-cv",d.cache_types,"q8_0");
  options("pm-spec",d.spec_types);
  options("pm-reason",d.reasoning);
  const p=await getJSON("/api/presets");
  options("pm-preset",[["","— new —"],...p.presets.map(x=>x.name)]);
  if(p.active){$("pm-preset").value=p.active;await select(p.active)}
}

async function select(name){
  if(!name)return;
  const c=await getJSON("/api/preset?name="+encodeURIComponent(name));
  if(c.error){note(c.error,false);return}
  $("pm-name").value=c.name||"";$("pm-alias").value=c.alias||"";
  $("pm-port").value=c.port;$("pm-ctx").value=c.ctx;
  $("pm-mode").value=c.mode;$("pm-ngl").value=c.ngl??"all";
  $("pm-tsplit").value=c.tensor_split||"";$("pm-fit").value=c.fit_target;
  $("pm-ck").value=c.cache_k;$("pm-cv").value=c.cache_v;
  $("pm-spec").value=c.spec;$("pm-specn").value=c.spec_n_max;
  $("pm-par").value=c.parallel;$("pm-threads").value=c.threads||"";
  $("pm-reason").value=c.reasoning;
  if(c.model)$("pm-model").value=c.model;
  $("pm-mmproj").value=c.mmproj||"";
}

function cfg(){return {
  name:val("pm-name"),model:val("pm-model"),mmproj:val("pm-mmproj"),
  alias:val("pm-alias"),port:+val("pm-port"),ctx:+val("pm-ctx"),
  mode:val("pm-mode"),ngl:val("pm-ngl"),tensor_split:val("pm-tsplit"),
  fit_target:+val("pm-fit"),cache_k:val("pm-ck"),cache_v:val("pm-cv"),
  spec:val("pm-spec"),spec_n_max:+val("pm-specn"),
  parallel:+val("pm-par"),threads:+val("pm-threads")||0,reasoning:val("pm-reason")
}}

async function log(){
  if(document.hidden)return;
  const cur=$("pm-preset").value;
  let d; try{d=await getJSON("/api/logs"+(cur?"?name="+encodeURIComponent(cur):""))}catch(e){return}
  set("pm-log-name",cur||"");
  const el=$("pm-log"),stick=el.scrollTop+el.clientHeight>=el.scrollHeight-40;
  el.textContent=d.log||"waiting for output…";
  el.classList.toggle("empty",!d.log);
  if(stick)el.scrollTop=el.scrollHeight;
}

export function initPresets(opts){
  refresh=opts.refresh||refresh;
  $("pm-preset").addEventListener("change",e=>{select(e.target.value);log()});
  $("pm-model").addEventListener("change",e=>{
    const m=PM.models.find(x=>x.path===e.target.value);
    if(m&&m.ctx_train)$("pm-ctx").value=m.ctx_train;
    if(m&&!$("pm-name").value)
      $("pm-name").value=m.name.replace(/\.gguf$/i,"").toLowerCase().replace(/[^a-z0-9._-]+/g,"-");
  });
  $("pm-save").addEventListener("click",async()=>{
    const r=await postJSON("/api/preset",cfg());
    note(r.ok?"Saved preset "+r.preset.name:r.detail,r.ok); if(r.ok)load();
  });
  $("pm-launch").addEventListener("click",async()=>{
    const r=await postJSON("/api/launch",{cfg:cfg(),force:$("pm-force").checked});
    if(r.conflicts){
      note("VRAM busy: "+r.conflicts.map(c=>c.process+" ("+c.mem_mb+" MB)").join(", ")+
        ". Stop it or tick the force box.",false);
    }else note(r.ok?"Started "+r.preset:r.detail,r.ok);
    log(); refresh();
  });
  $("pm-stop").addEventListener("click",async()=>{
    const r=await postJSON("/api/stop",{});
    note(r.ok?"Stopped":r.detail,r.ok); log(); refresh();
  });
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)log()});
  load().then(log);
  setInterval(log,3000);
}
