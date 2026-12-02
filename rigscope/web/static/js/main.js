/* rigscope frontend entry point: wires the live feed to the panels.

   util.js     DOM + formatting helpers     api.js      JSON + live feed
   gpus.js     GPU cards (any count)        gpu-art.js  card illustration
   system.js   CPU/memory/disk/network      power.js    GPU power caps
   control.js  masthead, runtime, actions   presets.js  model manager + log
   fx.js       animation toggle */
import {set} from "./util.js";
import {live} from "./api.js";
import {renderGpus} from "./gpus.js";
import {renderSystem} from "./system.js";
import {renderPower,initPower} from "./power.js";
import {renderHeader,renderRuntime,initControl} from "./control.js";
import {initPresets} from "./presets.js";
import {initFx} from "./fx.js";

const MODES={live:"live", poll:"polling every 2 s", paused:"paused (tab hidden)"};

function render(s){
  renderHeader(s);
  renderGpus(s.gpus,s.gpu_hist);
  renderPower(s.gpus,!!s.power_installed);
  renderSystem(s);
  renderRuntime(s);
}

initFx();
initPower();
const feed=live({onStats:render,onMode:m=>set("f-mode",MODES[m]||m)});
initControl({refresh:feed.refresh});
initPresets({refresh:feed.refresh});
