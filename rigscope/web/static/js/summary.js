/* Rig summary: the whole machine at a glance (sums and extremes over every GPU). */
import {$,set,fmtB,gpuShort} from "./util.js";

const pct=(a,b)=>b?Math.max(0,Math.min(100,100*a/b)):0;
const bar=(id,v)=>{const e=$(id);if(e)e.style.width=v+"%"};
const sum=(xs,k)=>xs.reduce((a,g)=>a+(g[k]||0),0);

export function renderSummary(s){
  const gpus=s.gpus||[], cpu=s.cpu||{}, mem=s.mem||{};
  const box=document.querySelector(".summary");
  box?.classList.toggle("nogpu",!gpus.length);

  if(gpus.length){
    const loads=gpus.map(g=>g.util).filter(v=>v!=null);
    const avg=loads.length?loads.reduce((a,b)=>a+b,0)/loads.length:null;
    const busy=gpus.filter(g=>(g.util||0)>20).length;
    set("k-gpu-v",avg!=null?Math.round(avg):"--"); bar("k-gpu-bar",avg||0);
    set("k-gpu-sub",`${gpus.length} GPU${gpus.length>1?"s":""} · ${busy} busy`);

    const used=sum(gpus,"mem_used"), total=sum(gpus,"mem_total");
    set("k-vram-v",(used/1024).toFixed(used>=102400?0:1)); bar("k-vram-bar",pct(used,total));
    set("k-vram-sub",`of ${Math.round(total/1024)} GB · ${Math.round(pct(used,total))}%`);

    const draw=sum(gpus,"power_w"), caps=sum(gpus,"power_limit");
    set("k-power-v",Math.round(draw)); bar("k-power-bar",pct(draw,caps));
    set("k-power-sub",caps?`of ${Math.round(caps).toLocaleString()} W cap`:"--");

    const hot=gpus.filter(g=>g.temp_c!=null).sort((a,b)=>b.temp_c-a.temp_c)[0];
    set("k-hot-v",hot?Math.round(hot.temp_c):"--");
    bar("k-hot-bar",hot?pct(hot.temp_c-25,95-25):0);
    $("k-hot-bar")?.parentElement.classList.toggle("warn",!!hot&&hot.temp_c>=68&&hot.temp_c<80);
    $("k-hot-bar")?.parentElement.classList.toggle("crit",!!hot&&hot.temp_c>=80);
    set("k-hot-sub",hot?`GPU ${hot.index} · ${gpuShort(hot.name)}`:"--");
  }

  set("k-cpu-v",cpu.usage!=null?Math.round(cpu.usage):"--"); bar("k-cpu-bar",cpu.usage||0);
  set("k-cpu-sub",[cpu.cores?`${cpu.cores} threads`:"",cpu.temp_c!=null?`${Math.round(cpu.temp_c)} °C`:""]
    .filter(Boolean).join(" · ")||"--");
  set("k-ram-v",mem.percent!=null?Math.round(mem.percent):"--"); bar("k-ram-bar",mem.percent||0);
  set("k-ram-sub",mem.total?`${fmtB(mem.used)} of ${fmtB(mem.total)}`:"--");
}
