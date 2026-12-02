/* Small DOM and formatting helpers shared by every module. */
export const $=id=>document.getElementById(id);
export const set=(id,v)=>{const e=$(id);if(e)e.textContent=v};
export const config=window.RIGSCOPE||{};

export const fmtB=b=>{if(b==null)return"--";const u=["B","KB","MB","GB","TB"];let i=0;
  while(b>=1024&&i<u.length-1){b/=1024;i++}return b.toFixed(i?1:0)+" "+u[i]};
export const fmtR=b=>{if(b==null)return"--";const k=b*8;return k>=1e9?(k/1e9).toFixed(1)+" Gb/s"
  :k>=1e6?(k/1e6).toFixed(1)+" Mb/s":(k/1e3).toFixed(0)+" kb/s"};

const ESC={"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"};
/* Escape text for innerHTML (GPU names, file names and preset names come from the machine). */
export const esc=s=>String(s??"").replace(/[&<>"']/g,c=>ESC[c]);

/* <option> list from values, or from [value,label] pairs. */
export function options(sel,items,value){
  const e=typeof sel==="string"?$(sel):sel; if(!e)return;
  e.replaceChildren(...items.map(it=>{
    const [v,l]=Array.isArray(it)?it:[it,it];
    const o=document.createElement("option"); o.value=v; o.textContent=l; return o;
  }));
  if(value!=null)e.value=value;
}

/* "NVIDIA GeForce RTX 3090" -> "RTX 3090", "AMD Radeon RX 7900 XTX" -> "RX 7900 XTX" */
export const gpuShort=n=>String(n||"GPU").replace(/^NVIDIA\s+(GeForce\s+)?/,"")
  .replace(/^(AMD\s+)?Radeon\s+/,"").replace(/^AMD\s+/,"");
