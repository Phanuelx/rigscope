/* GPU power caps, edited inline on each card.

   Typed values are kept (also across view switches and live updates) until
   they are applied or reverted with Escape; Apply sends only the cards that
   changed. Enter applies. */
import {$,config} from "./util.js";
import {postJSON} from "./api.js";

const PL={busy:false,gpus:[],installed:null,dirty:new Map(),noted:false};

function msg(kind,text){
  const n=$("pl-note"); if(!n)return;
  n.className="note pl-note"+(kind===true?" ok":kind===false?" bad":"");
  n.textContent=text;
}

function syncButton(){
  const b=$("pl-apply"); if(!b)return;
  const n=PL.dirty.size;
  b.textContent=n?`Apply ${n} cap${n>1?"s":""}`:"Apply caps";
  b.disabled=!PL.installed||!n||PL.busy;
}

export function renderPower(gpus,installed){
  PL.installed=!!installed;
  PL.gpus=(gpus||[]).filter(g=>g.power_settable!==false);
  const settable=PL.gpus.length>0;
  for(const id of ["pl-tools","pl-tools-sep"]){const e=$(id);if(e)e.hidden=!(settable&&installed)}
  const note=$("pl-note");
  if(note)note.hidden=!settable||(installed&&!note.textContent);
  if(!settable)return;
  if(!installed){
    if(!PL.noted){
      msg(null,`Power caps become editable after a one-time setup: sudo ${config.home||"~/llm"}/tools/install-power-control.sh`);
      PL.noted=true;
    }
    return;
  }
  for(const g of PL.gpus){
    const i=$("pl-"+g.index); if(!i)continue;
    if(g.power_min!=null)i.min=Math.round(g.power_min);
    if(g.power_max!=null)i.max=Math.round(g.power_max);
    i.title=`${g.power_min??"?"}–${g.power_max??"?"} W supported · factory ${g.power_default??"?"} W`;
    const key=String(g.index);
    if(PL.dirty.has(key)){
      if(document.activeElement!==i)i.value=PL.dirty.get(key);
    }else if(document.activeElement!==i){
      const v=g.target_w!=null?g.target_w:g.power_limit;
      i.value=v!=null?Math.round(v):"";
    }
    i.classList.toggle("dirty",PL.dirty.has(key));
    i.classList.toggle("unsaved",
      g.target_w!=null&&g.power_limit!=null&&Math.abs(g.target_w-g.power_limit)>0.5);
  }
  syncButton();
}

async function send(payload){
  if(PL.busy)return;
  PL.busy=true; syncButton(); msg(null,"applying…");
  $("pl-note").hidden=false;
  try{
    const r=await postJSON("/api/power",payload);
    msg(!!r.ok,r.ok?("Applied · "+r.detail):(r.detail||"failed"));
    if(r.ok)PL.dirty.clear();
    if(r.gpus)renderPower(r.gpus,true);
  }catch(e){msg(false,"request failed")}
  PL.busy=false; syncButton();
}

function apply(){
  if(!PL.dirty.size)return msg(false,"change a cap first");
  const limits={};
  for(const [k,v] of PL.dirty)limits[k]=Number(v);
  send({limits});
}

export function initPower(){
  const stage=$("gpus");
  stage.addEventListener("input",e=>{
    const i=e.target.closest(".cap-input"); if(!i)return;
    PL.dirty.set(i.dataset.gpu,i.value);
    i.classList.add("dirty"); syncButton();
  });
  stage.addEventListener("keydown",e=>{
    const i=e.target.closest(".cap-input"); if(!i)return;
    if(e.key==="Enter"){e.preventDefault();apply()}
    if(e.key==="Escape"){PL.dirty.delete(i.dataset.gpu);i.classList.remove("dirty");i.blur();syncButton()}
  });
  $("pl-apply").addEventListener("click",apply);
  $("pl-reset").addEventListener("click",()=>{
    if(!confirm("Restore the factory power limits on every card?\n\nThis can raise power draw and temperatures."))return;
    PL.dirty.clear();
    send({reset:PL.gpus.map(g=>g.index)});
  });
}
