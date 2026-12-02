/* Load/temperature trace (SVG polyline sparkline) used by every GPU card. */
import {$,set} from "./util.js";

const W=240, SLOTS=48;

export function traceMarkup(slot,h=56){
  return `<div class="trace">
    <div class="legend">
      <span><i class="lu"></i>load</span>
      <span><i class="lt"></i>temp</span>
      <em id="${slot}-peak">peak 0%</em>
    </div>
    <svg viewBox="0 0 ${W} ${h}" preserveAspectRatio="none" aria-hidden="true" data-h="${h}">
      <g class="grid">
        <line x1="0" y1="${h/4}" x2="${W}" y2="${h/4}"/><line x1="0" y1="${h/2}" x2="${W}" y2="${h/2}"/>
        <line x1="0" y1="${3*h/4}" x2="${W}" y2="${3*h/4}"/>
        <line x1="60" y1="0" x2="60" y2="${h}"/><line x1="120" y1="0" x2="120" y2="${h}"/>
        <line x1="180" y1="0" x2="180" y2="${h}"/>
      </g>
      <path id="${slot}-area" class="area" d=""/>
      <polyline id="${slot}-uline" class="uline" vector-effect="non-scaling-stroke"/>
      <polyline id="${slot}-tline" class="tline" vector-effect="non-scaling-stroke"/>
      <circle id="${slot}-udot" class="udot" r="2.2"/>
      <circle id="${slot}-tdot" class="tdot" r="2.2"/>
    </svg>
  </div>`;
}

export function drawTrace(slot,hist,util,temp){
  const svg=$(slot+"-uline")?.ownerSVGElement; if(!svg)return;
  const H=+svg.dataset.h||56;
  const h=(hist&&hist.length>1?hist:Array(SLOTS).fill([util,temp]));
  const n=h.length;
  const xs=i=>n>1?Math.min(W-2,Math.max(2,i/(n-1)*W)):W;   // stretch as history grows
  const yU=v=>H-Math.max(0,Math.min(100,v))/100*H;
  const yT=t=>H-Math.max(0,Math.min(1,(t-25)/(95-25)))*H;
  const up=h.map((d,i)=>`${xs(i).toFixed(1)},${yU(d[0]).toFixed(1)}`).join(" ");
  const tp=h.map((d,i)=>`${xs(i).toFixed(1)},${yT(d[1]).toFixed(1)}`).join(" ");
  $(slot+"-uline").setAttribute("points",up);
  $(slot+"-tline").setAttribute("points",tp);
  $(slot+"-area").setAttribute("d",`M${xs(0).toFixed(1)},${H} L${up.replace(/ /g," L")} L${W},${H} Z`);
  set(slot+"-peak","peak "+Math.round(Math.max(...h.map(d=>d[0])))+"%");
  $(slot+"-udot").setAttribute("cx",W); $(slot+"-udot").setAttribute("cy",yU(h[n-1][0]));
  $(slot+"-tdot").setAttribute("cx",W); $(slot+"-tdot").setAttribute("cy",yT(h[n-1][1]));
}
