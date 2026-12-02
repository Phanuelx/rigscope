/* GPU power caps: one input per card whose limit can be set. */
import {$,config,esc} from "./util.js";
import {postJSON} from "./api.js";

const PL={busy:false,gpus:[],installed:null,key:""};

function msg(kind,text){
  const n=$("pl-note"); if(!n)return;
  n.className="note pl-note"+(kind===true?" ok":kind===false?" bad":"");
  n.textContent=text;
}

function inputs(gpus){
  const box=$("pl-inputs"); if(!box)return;
  const key=gpus.map(g=>g.index+":"+g.uuid).join(",");
  if(key===PL.key)return;
  PL.key=key;
  box.innerHTML=gpus.map(g=>`<label class="plf">GPU ${esc(g.index)}<input id="pl-${esc(g.index)}"
    data-gpu="${esc(g.index)}" type="number" inputmode="numeric" step="5"><em>W</em></label>`).join("");
}

export function renderPower(gpus,installed){
  PL.gpus=(gpus||[]).filter(g=>g.power_settable!==false);
  // no card whose limit can be set (no GPU, or only AMD/others): hide the controls
  const none=!PL.gpus.length;
  for(const id of ["pl-row","pl-note"]){const e=$(id);if(e)e.hidden=none}
  inputs(PL.gpus);
  if(none)return;
  const first=PL.installed!==!!installed; PL.installed=!!installed;
  PL.gpus.forEach(g=>{
    const i=$("pl-"+g.index); if(!i)return;
    if(g.power_min!=null)i.min=Math.round(g.power_min);
    if(g.power_max!=null)i.max=Math.round(g.power_max);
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
    msg(false,`Power control isn't installed - run: sudo ${config.home||"~/llm"}/tools/install-power-control.sh`);
  }else if(first){
    msg(null,"Saved automatically; re-applied on every boot.");
  }
}

async function send(payload){
  if(PL.busy)return;
  PL.busy=true; msg(null,"applying...");
  try{
    const r=await postJSON("/api/power",payload);
    msg(!!r.ok,r.ok?("Applied · "+r.detail):(r.detail||"failed"));
    if(r.gpus)renderPower(r.gpus,true);
  }catch(e){msg(false,"request failed")}
  PL.busy=false;
}

export function initPower(){
  $("pl-apply").addEventListener("click",()=>{
    const limits={};
    document.querySelectorAll("#pl-inputs input").forEach(i=>{
      const v=i.value.trim(); if(v!=="")limits[i.dataset.gpu]=Number(v);
    });
    if(!Object.keys(limits).length)return msg(false,"enter a wattage first");
    send({limits});
  });
  $("pl-reset").addEventListener("click",()=>{
    if(!confirm("Restore the factory power limits?\n\nThis can raise power draw and temperatures."))return;
    send({reset:PL.gpus.map(g=>g.index)});
  });
}
