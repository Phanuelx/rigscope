/* CPU, memory, storage and network strip. */
import {$,set,fmtB,fmtR} from "./util.js";

const MAX_BARS=64;

/* One bar per core up to MAX_BARS; beyond that, cores are grouped (average)
   so a 4-core laptop and a 256-thread server both read at a glance. */
function spectrum(per){
  const el=$("spectrum"); if(!el)return;
  const n=per.length, group=Math.max(1,Math.ceil(n/MAX_BARS)), bars=Math.ceil(n/group);
  if(el.children.length!==bars){
    el.innerHTML=Array.from({length:bars},()=>"<i></i>").join("");
    el.style.gap=bars>32?"1px":bars>16?"2px":"";
  }
  el.title=group>1?`${n} logical CPUs, ${group} per bar`:`${n} logical CPUs`;
  for(let b=0;b<bars;b++){
    const slice=per.slice(b*group,(b+1)*group).map(v=>v||0);
    const v=Math.max(3,slice.reduce((a,x)=>a+x,0)/(slice.length||1));
    const c=el.children[b];
    c.style.height=v+"%";
    c.classList.toggle("hi",v>55);
  }
}

export function renderSystem(s){
  const cpu=s.cpu||{}, mem=s.mem||{}, disk=s.disk||{};
  set("cpu-util",cpu.usage??"--");
  $("cpu-bar").style.width=(cpu.usage||0)+"%";
  set("cpu-name",(cpu.short_name||cpu.name||"--")+(cpu.cores?` · ${cpu.cores} threads`:""));
  set("cpu-temp",cpu.temp_c!=null?cpu.temp_c+" °C":"--");
  set("cpu-load",cpu.load&&cpu.load.length?"load "+cpu.load.join(" "):"--");
  set("cpu-freq",cpu.freq_mhz?Math.round(cpu.freq_mhz)+" MHz":"");
  spectrum(cpu.per_core||[]);

  set("mem-pct",mem.percent??"--");
  $("mem-bar").style.width=(mem.percent||0)+"%";
  set("mem-used",fmtB(mem.used)+" of "+fmtB(mem.total));
  set("mem-avail",fmtB(mem.available)+" free");
  set("swap-txt",mem.swap_total?fmtB(mem.swap_used)+" of "+fmtB(mem.swap_total):"none");
  $("swap-bar").style.width=(mem.swap_percent||0)+"%";
  set("swap-note",(mem.swap_percent||0)<1?"idle":fmtB(mem.swap_used));

  set("disk-pct",disk.percent??"--");
  $("disk-bar").style.width=(disk.percent||0)+"%";
  set("disk-free",fmtB(disk.free)+" free");
  set("disk-io",`r ${fmtB(disk.read_bps)}/s, w ${fmtB(disk.write_bps)}/s`);

  set("net-down",fmtR(disk.rx_bps));
  set("net-up","up "+fmtR(disk.tx_bps));
  set("net-if",disk.iface||"no link");
}
