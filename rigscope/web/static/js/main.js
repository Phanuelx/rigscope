/* rigscope frontend entry point: wires the live feed to the panels.

   util.js     DOM + formatting helpers     api.js      JSON + live feed
   summary.js  rig summary bar              gpus.js     GPU cards (any count, 2 views)
   trace.js    load/temp sparkline          gpu-art.js  card illustration
   power.js    inline power caps            system.js   CPU/memory/disk/network
   control.js  masthead, runtime, actions   presets.js  model manager + log
   fx.js       animation toggle */
import {set} from "./util.js";
import {live} from "./api.js";
import {renderSummary} from "./summary.js";
import {renderGpus,initGpus} from "./gpus.js";
import {renderSystem} from "./system.js";
import {renderPower,initPower} from "./power.js";
import {renderHeader,renderRuntime,renderMode,initControl} from "./control.js";
import {initPresets} from "./presets.js";
import {initFx} from "./fx.js";

const FOOT={live:"live", poll:"polling every 2 s", paused:"paused (tab hidden)"};
let last=null;

function render(s){
  last=s;
  renderHeader(s);
  renderSummary(s);
  renderGpus(s.gpus,s.gpu_hist,!!s.power_installed);
  renderPower(s.gpus,!!s.power_installed);
  renderSystem(s);
  renderRuntime(s);
}

initFx();
initGpus({rerender:()=>last&&render(last)});
initPower();
renderMode("connecting");
const feed=live({onStats:render,onMode:m=>{renderMode(m);set("f-mode",FOOT[m]||m)}});
initControl({refresh:feed.refresh});
initPresets({refresh:feed.refresh});
