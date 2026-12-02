/* Animation toggle, remembered per browser. */
import {$} from "./util.js";

const KEY="rig.fx";
const isOn=()=>{try{return localStorage.getItem(KEY)!=="0"}catch(e){return true}};

function apply(on){
  document.body.classList.toggle("nofx",!on);
  const b=$("fx-toggle");
  if(b){b.textContent=on?"FX on":"FX off";b.title="Animations: "+(on?"on":"off")}
  try{localStorage.setItem(KEY,on?"1":"0")}catch(e){}
}

export function initFx(){
  apply(isOn());
  $("fx-toggle").addEventListener("click",()=>apply(document.body.classList.contains("nofx")));
}
