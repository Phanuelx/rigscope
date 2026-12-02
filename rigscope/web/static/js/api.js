/* Talking to the panel: JSON helpers and the live snapshot feed.

   live() opens /api/stream (Server-Sent Events): one shared server-side
   sampler pushes every new snapshot to all tabs. When the stream is refused
   (503: too many open), unsupported, or keeps failing, it polls /api/stats
   instead and keeps retrying the stream in the background. A hidden tab
   closes its stream; it reconnects when shown again. */
import {config} from "./util.js";

export async function getJSON(path){
  const r=await fetch(path,{cache:"no-store"});
  return r.json();
}
export async function postJSON(path,body){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body||{})});
  return r.json();
}

export function live({onStats,onMode,pollMs=2000,retryMs=15000}){
  let es=null, timer=null, retry=null, errors=0;
  const build=String(config.build||"");

  const poll=async()=>{try{onStats(await getJSON("/api/stats"))}catch(e){}};
  const startPolling=()=>{
    if(timer)return; onMode("poll"); poll(); timer=setInterval(poll,pollMs);
  };
  const stopPolling=()=>{clearInterval(timer);timer=null};
  const close=()=>{if(es){es.close();es=null}clearTimeout(retry);retry=null};
  const later=()=>{close();startPolling();retry=setTimeout(open,retryMs)};

  function open(){
    close();
    if(!("EventSource" in window))return startPolling();
    es=new EventSource("/api/stream");
    es.addEventListener("hello",e=>{
      let h={}; try{h=JSON.parse(e.data)}catch(_){}
      if(build&&h.build&&String(h.build)!==build){location.reload();return}
      errors=0; stopPolling(); onMode("live");
    });
    es.addEventListener("stats",e=>{try{onStats(JSON.parse(e.data))}catch(_){}});
    es.onerror=()=>{
      errors++;
      // CLOSED: the server refused (e.g. 503). CONNECTING: the browser retries
      // by itself; poll meanwhile if it keeps failing.
      if(!es||es.readyState===EventSource.CLOSED||errors>=3)later();
    };
  }

  document.addEventListener("visibilitychange",()=>{
    if(document.hidden){close();stopPolling();onMode("paused")}
    else open();
  });
  if(document.hidden)onMode("paused"); else open();   // background tabs hold no stream
  return {refresh:poll};
}
