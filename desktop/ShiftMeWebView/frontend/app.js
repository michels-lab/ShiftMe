"use strict";
const $=id=>document.getElementById(id);
const host=window.chrome.webview;
let sequence=0,pending=null,state=null,phase=null,following=true,desired=0,running=false,rendered=null,actionBusy=false,runtimeState=null,polling=false;
let rpcTail=Promise.resolve();
let draft=null,draftBusy=false,portableReview=null,portableBusy=false,portableKind=null;
function request(op,args={}){
 const result=rpcTail.then(()=>new Promise((resolve,reject)=>{
  const id=++sequence;
  pending={id,resolve,reject};
  host.postMessage({id,op,...args});
 }));
 rpcTail=result.catch(()=>{});
 return result;
}
host.addEventListener("message",({data})=>{
 if(!pending||data.id!==pending.id)return;
 const current=pending;pending=null;
 data.ok?current.resolve(data.data):current.reject(Error(data.error));
});
function button(text,action){
 const b=document.createElement("button");b.textContent=text;b.type="button";b.addEventListener("click",action);return b;
}
function buttons(){
 const disabled=!state?.editable||running||actionBusy||draftBusy||!!draft||portableBusy||!!portableReview;
 const schedule=scheduleDraft();
 $("save").disabled=disabled||!schedule.valid;
 for(const id of ["preset-default","preset-uniform","preset-reset"])$(id).disabled=disabled||(id==="preset-reset"&&!schedule.dirty);
 $("audition").disabled=disabled||!rendered;
 const toggle=$("automation-toggle");
 toggle.hidden=!state?.runtime;
 toggle.textContent=state?.settings.automatic?"Pausar":"Activar horario";
 toggle.disabled=!state?.runtime||actionBusy||draftBusy||!!draft||portableBusy||!!portableReview||(!state.settings.automatic&&(runtimeState?.busy||runtimeState?.state==="profile-conflict"||schedule.dirty));
 draftButtons();portableButtons();
}
function selectPhase(value,follow=false){
 phase=value;following=follow;
 $("phase-label").textContent=state.labels[phase];
 for(const b of $("phases").children)b.setAttribute("aria-pressed",String(b.dataset.phase===(following?"now":phase)));
 desired++;void pump();
}
async function pump(){
 if(running||actionBusy||!state)return;
 running=true;buttons();
 try{
  while(true){
   const revision=desired, theme=$("theme").value, mode=$("mode").value, wanted=phase;
   const key=JSON.stringify([theme,mode,wanted]);
   if(rendered!==key){
    $("status").textContent="Preparando vista…";
    const data=await request("preview",{theme,mode,phase:wanted,width:960,height:540});
    if(revision!==desired)continue;
    const url="data:image/png;base64,"+data.png;
    const image=new Image();image.src=url;await image.decode();
    if(revision!==desired)continue;
    $("preview").src=url;await $("preview").decode();
    rendered=key;
    $("preview").dataset.phase=wanted;
    $("status").dataset.result="preview";
    $("status").textContent="Vista verificada: "+state.labels[wanted];
   }
   if(revision===desired)break;
  }
 }catch(error){$("status").textContent=error.message;rendered=null; $("preview").removeAttribute("src");}
 finally{running=false;buttons();}
}
function refreshLive(){
 const now=new Date(), minutes=now.getHours()*60+now.getMinutes();
 const keys=state.phases, starts=state.settings.times.map(t=>Number(t.slice(0,2))*60+Number(t.slice(3)));
 let active=keys.length-1;
 for(let i=0;i<starts.length;i++)if(minutes>=starts[i])active=i;
 let next=(active+1)%keys.length;
 state.phase=keys[active];state.next_phase=keys[next];state.next_time=state.settings.times[next];
 $("live").textContent="Ahora: "+state.labels[state.phase]+" · Próximo: "+state.labels[state.next_phase]+" "+state.next_time+" · "+(state.settings.automatic?"Automático configurado":"Pausado");
 if(following&&phase!==state.phase)selectPhase(state.phase,true);
}
async function action(op){
 if(!state?.editable||running||actionBusy||draftBusy||draft||portableBusy||portableReview)return;
 actionBusy=true;buttons();
 const before=desired;
 $("status").dataset.result="pending";
 $("status").textContent=op==="save"?"Verificando preferencias y respaldo…":"Aplicando fondo y verificando Windows…";
 try{
  const args={theme:$("theme").value,mode:$("mode").value};
  if(op==="save")args.times=state.phases.map(p=>$("time-"+p).value);
  else args.phase=phase;
  const result=await request(op,args);
  if(op==="save"){
   state.settings=result.settings;refreshLive();updateTimeline();
   $("status").textContent=result.backup.state==="pending"?"Preferencias guardadas; respaldo pendiente.":"Preferencias guardadas.";
   $("status").dataset.result="saved";
  }else{
   if(!result.confirmed)throw Error("Windows no confirmó el fondo.");
   $("status").textContent="Vista aplicada: "+state.labels[result.phase];
   $("status").dataset.result="applied";
  }
 }catch(error){$("status").textContent=error.message;$("status").dataset.result="error";}
 finally{actionBusy=false;buttons();if(desired!==before)void pump();}
}
function showRuntime(value){
 runtimeState=value;state.settings=value.settings;
 state.editable=!value.settings.automatic&&!value.busy&&value.state!=="profile-conflict";
 const output=$("automation-state");
 output.dataset.phase=value.applied_phase||"";
 output.dataset.busy=String(value.busy);
 output.dataset.automatic=String(value.settings.automatic);
 output.dataset.result=value.state;
 output.dataset.backup=value.backup.state;
 output.dataset.applications=String(value.applications);
 output.dataset.reconciliations=String(value.native_reconciliations);
 const labels={applied:"Fondo confirmado por Windows",reconciled:"Fondo reconciliado",unchanged:"Horario activo",submitted:"Aplicando fondo automáticamente…",busy:"Operación nativa en curso…",retry:"Reintento programado",paused:"Horario pausado",resumed:"Horario activado",reconciling:"Reconciliando configuración de Windows…",conflict:"Conflicto de escritorio: horario detenido","profile-conflict":"El perfil cambió fuera de esta sesión","paused-unpersisted":"Horario detenido; preferencias no confirmadas"};
 output.textContent=labels[value.state]||value.state;
 if(value.backup.state==="pending")output.textContent+=value.backup.failed?" · No se pudo verificar el respaldo":" · Respaldo pendiente";
 $("automatic").textContent=value.settings.automatic?"Cambio automático configurado.":"Cambio automático desactivado.";
 for(const p of state.phases)$("time-"+p).disabled=!state.editable;
 refreshLive();buttons();
}
async function toggleAutomation(){
 if(!state?.runtime||actionBusy||draftBusy||draft||portableBusy||portableReview||(!state.settings.automatic&&scheduleDraft().dirty))return;
 actionBusy=true;buttons();
 try{showRuntime(await request(state.settings.automatic?"pause":"resume"));}
 catch(error){$("status").textContent=error.message;}
 finally{actionBusy=false;buttons();void pump();}
}
async function pollRuntime(){
 if(!state?.runtime||polling||actionBusy||running||draftBusy||portableBusy)return;
 polling=true;
 try{showRuntime(await request("status"));}
 catch(error){$("automation-state").textContent=error.message;}
 finally{polling=false;}
}
function showStartup(value){
 state.startup=value;
 $("startup-option").hidden=value==="unavailable";
 $("startup-registration").textContent=value==="conflict"?"Existe otra entrada de inicio de ShiftMe; se conservará.":value==="on"?"Inicio con Windows activado.":"Inicio con Windows desactivado.";
 $("startup-toggle").textContent=value==="on"?"Desactivar inicio con Windows":"Iniciar con Windows";
 $("startup-toggle").disabled=value==="conflict"||value==="unavailable";
}
async function toggleStartup(){
 const button=$("startup-toggle");
 if(!state||button.disabled)return;
 button.disabled=true;
 try{
  const data=await request("startup_set",{enabled:state.startup!=="on"});
  showStartup(data.startup);
 }catch(error){
  $("startup-registration").textContent=error.message;
  // An uncertain registry operation must be refreshed on the next launch.
  button.disabled=true;
 }
}
function populateGallery(selected){
 $("theme").replaceChildren();$("collections").replaceChildren();
  for(const theme of state.themes){
   const option=document.createElement("option");option.value=theme.id;option.textContent=theme.name;option.disabled=theme.phase_count!==6;$("theme").append(option);
   const b=button(theme.name+" · "+theme.phase_count+"/6",()=>{$("theme").value=theme.id;page("home");desired++;void pump();});b.disabled=theme.phase_count!==6;b.dataset.historical=String(theme.phase_count!==6);b.dataset.search=theme.name.toLocaleLowerCase();$("collections").append(b);
  }
 $("theme").value=selected;
 $("health").textContent=state.damaged_count+" colecciones dañadas detectadas.";
 filterLibrary();
}
function draftButtons(){
 if(!state)return;
 const allowed=state.library_editor&&state.editable&&!actionBusy&&!running&&!draftBusy&&!portableBusy&&!portableReview;
 $("library-actions").hidden=!state.library_editor;
 $("draft-new").disabled=!allowed||!!draft;
 $("draft-duplicate").disabled=!allowed||!!draft||!$("theme").value;
 $("draft-save").disabled=!allowed||!draft?.complete||!$("draft-name").value.trim();
 $("draft-cancel").disabled=draftBusy;
 $("draft-swap").disabled=!allowed||!draft;
 $("draft-batch").disabled=!allowed||!draft;
 $("draft-undo").disabled=!allowed||!draft?.can_undo;
 for(const b of $("draft-images").querySelectorAll("button"))b.disabled=!allowed;
}
function drawDraft(value,initial=false){
 draft=value;
 $("draft-editor").hidden=false;
 if(initial)$("draft-name").value=value.name;
 $("draft-images").replaceChildren();
 for(const item of value.images){
  const row=document.createElement("div");row.className="draft-slot";
  const title=document.createElement("strong");title.textContent=state.labels[item.phase];row.append(title);
  if(item.png){
   const img=document.createElement("img");img.src="data:image/png;base64,"+item.png;img.alt=state.labels[item.phase];row.append(img);
   const info=document.createElement("small");info.textContent=item.label+" · "+item.dimensions.join(" × ");row.append(info);
  }else{const empty=document.createElement("small");empty.textContent="Sin imagen";row.append(empty);}
  row.append(button("Elegir imagen",()=>void draftAction("draft_pick",{phase:item.phase})));
  if(item.png)row.append(button("Quitar",()=>void draftAction("draft_clear",{phase:item.phase})));
  $("draft-images").append(row);
 }
 $("draft-status").textContent=value.complete?"Seis fases verificadas. Guardar no cambia tu fondo activo.":"Completa las seis fases.";
 draftButtons();
}
async function draftAction(op,args={}){
 if(draftBusy||actionBusy||(!state?.editable&&op!=="draft_cancel"))return;
 draftBusy=true;buttons();
 try{
  const result=await request(op,args);
  if(op==="draft_cancel"){
   draft=null;$("draft-editor").hidden=true;
  }else if(op==="draft_commit"){
   const selected=$("theme").value;
   state.themes=result.themes;state.damaged_count=result.damaged_count;
   draft=null;$("draft-editor").hidden=true;populateGallery(selected);
   $("status").textContent="Colección guardada sin activarla: "+result.name+(result.backup.state==="pending"?" · Respaldo pendiente.":"");
  }else if(!result.cancelled){drawDraft(result,op==="draft_begin");}
 }catch(error){$("draft-status").textContent=error.message;$("status").textContent=error.message;}
 finally{draftBusy=false;buttons();}
}
function portableButtons(){
 if(!state)return;
 $("portable-actions").hidden=!state.library_editor;
 const allow=state.library_editor&&state.editable&&!running&&!actionBusy&&!draftBusy&&!draft&&!portableBusy;
 for(const id of ["collection-import","collection-export","backup-export","backup-verify","backup-restore"])$(id).disabled=!allow||!!portableReview;
 $("collection-export").disabled||=$("theme").value==="horizon"||!$("theme").value;
 $("portable-confirm").disabled=!allow||!portableReview||(portableKind==="collection"&&!$("portable-rows").querySelector("input:checked"));
 $("portable-cancel").disabled=portableBusy;
 for(const c of $("portable-rows").querySelectorAll("input"))c.disabled=!allow;
 for(const b of $("included-list").querySelectorAll("button"))b.disabled=!allow||!!portableReview;
}
function renderIncluded(){
 const worlds=state.included?.worlds||[];
 $("included-worlds").hidden=!worlds.length;
 $("included-list").replaceChildren();
 const query=$("included-search").value.trim().toLocaleLowerCase();
 for(const world of worlds){
  if(!world.name.toLocaleLowerCase().includes(query))continue;
  const b=button(world.name+" · Revisar",()=>void portableAction("included_review",{file:world.file}));
  $("included-list").append(b);
 }
 portableButtons();
}
function showPortableReview(result){
 portableReview=result.collections;portableKind="collection";
 $("portable-confirm").textContent="Importar seleccionadas";
 $("portable-review").hidden=false;
 $("portable-rows").replaceChildren();
 for(const row of portableReview){
  const label=document.createElement("label"), check=document.createElement("input");
  check.type="checkbox";check.checked=true;check.value=String(row.id);
  check.addEventListener("change",portableButtons);
  label.append(check,document.createTextNode(row.name+" · "+row.source));
  const detail=document.createElement("small");
  detail.textContent=row.phases.map(p=>state.labels[p.phase]+": "+p.dimensions.join(" × ")).join(" · ");
  const block=document.createElement("div");block.append(label,detail);$("portable-rows").append(block);
 }
}
function clearPortableReview(){portableReview=null;portableKind=null;$("portable-review").hidden=true;$("portable-rows").replaceChildren();}
function showBackupReview(result){
 portableReview=result;portableKind="backup";
 $("portable-review").hidden=false;
 $("portable-confirm").textContent="Confirmar restauración pausada";
 $("portable-rows").replaceChildren();
 const notice=document.createElement("p");
 notice.textContent="Se agregarán las colecciones sin borrar las existentes. Las preferencias y el horario se restaurarán; el cambio automático seguirá pausado. Se verificará un respaldo previo.";
 $("portable-rows").append(notice);
 const detail=document.createElement("p");
 detail.textContent=result.name+" · "+result.collections.length+" colecciones · "+result.settings.times.join(" · ")+" · SHA-256 "+result.sha256;
 $("portable-rows").append(detail);
 for(const name of result.collections){const p=document.createElement("small");p.textContent=name;$("portable-rows").append(p);}
}
async function portableAction(op,args={}){
 if(portableBusy||draftBusy||draft||actionBusy||(!state?.editable&&op!=="collection_cancel"))return;
 portableBusy=true;buttons();
 $("portable-status").textContent="Verificando archivos y originales…";
 try{
  const result=await request(op,args);
  if(op==="collection_cancel"){clearPortableReview();$("portable-status").textContent="Revisión cancelada.";}
  else if(result.cancelled){$("portable-status").textContent="Selección cancelada.";}
  else if(op==="collection_review"||op==="included_review"){showPortableReview(result);$("portable-status").textContent="Selecciona las colecciones que deseas agregar. No se cambiará el fondo activo.";}
  else if(op==="collection_commit"){
   const selected=$("theme").value;state.themes=result.themes;state.damaged_count=result.damaged_count;
   clearPortableReview();populateGallery(selected);
   $("portable-status").textContent=result.collections.length+" colecciones verificadas; "+result.collections.filter(c=>c.added).length+" nuevas."+(result.backup.state==="pending"?" Respaldo pendiente.":"");
  }else if(op==="backup_review"){
   showBackupReview(result);$("portable-status").textContent="Revisa el respaldo antes de confirmar. No se ha cambiado tu perfil.";
  }else if(op==="backup_restore"){
   clearPortableReview();state.themes=result.themes;state.damaged_count=result.damaged_count;
   state.settings=result.settings;populateGallery(result.settings.theme);
   $("mode").value=result.settings.display_mode;
   state.phases.forEach((p,i)=>$("time-"+p).value=result.settings.times[i]);
   updateTimeline();showRuntime(await request("status"));
   $("portable-status").textContent="Respaldo restaurado: "+result.count+" colecciones agregadas. Horario pausado.";
   desired++; 
  }else if(result.exported){$("portable-status").textContent="Archivo verificado y guardado: "+result.name;}
  else if(result.verified){$("portable-status").textContent="Respaldo válido: "+result.collections.length+" colecciones · SHA-256 "+result.sha256;}
 }catch(error){if(op==="collection_commit"||op==="backup_restore")clearPortableReview();$("portable-status").textContent=error.message;}
 finally{portableBusy=false;buttons();if(op==="backup_restore")void pump();}
}
let updateState=null,updateBusy=false;
function showUpdates(value){
 updateState=value;
 $("updates-panel").hidden=!value;
 if(!value)return;
 $("updates-auto").checked=value.automatic_checks;
 $("updates-auto").disabled=updateBusy;
 $("updates-check").disabled=updateBusy||value.busy;
 const labels={idle:"Sin comprobación todavía.",checking:"Buscando versiones estables…",current:"Tienes la última versión estable.",ahead:"Esta versión es posterior a la estable publicada.",available:"Nueva versión estable disponible.",timeout:"La consulta agotó su plazo.",rate_limited:"GitHub limitó temporalmente las consultas.",unavailable:"No se pudo consultar la publicación.",error:"No se pudo verificar la información."};
 $("updates-status").textContent=(labels[value.release.state]||"Estado no disponible.")+(value.release.latest?" v"+value.release.latest:"");
}
async function updateAction(op,args={}){
 if(!updateState||updateBusy||portableBusy||draftBusy||actionBusy)return;
 updateBusy=true;showUpdates(updateState);
 try{showUpdates(await request(op,args));}
 catch(error){$("updates-status").textContent=error.message;}
 finally{updateBusy=false; $("updates-auto").disabled=false; $("updates-check").disabled=!!updateState?.busy;}
}
function filterLibrary(){
 const q=$("library-search").value.trim().toLocaleLowerCase();
 const historical=$("historical").checked;
 let shown=0;
 for(const b of $("collections").children){
  b.hidden=(!historical&&b.dataset.historical==="true")||!b.dataset.search.includes(q);
  if(!b.hidden)shown++;
 }
 $("library-count").textContent=shown+(shown===1?" colección":" colecciones");
}
function scheduleDraft(){
 if(!state?.phases.every(p=>$("time-"+p)))return {valid:false,dirty:false,minutes:[]};
 const values=state.phases.map(p=>$("time-"+p).value);
 const minutes=values.map(t=>/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t)?Number(t.slice(0,2))*60+Number(t.slice(3)):NaN);
 const valid=minutes.every((v,i)=>Number.isFinite(v)&&(i===0||v>minutes[i-1]));
 return {valid,dirty:values.some((v,i)=>v!==state.settings.times[i]),minutes};
}
function applySchedulePreset(name){
 if(!state?.editable||$("preset-"+name).disabled)return;
 const times=name==="reset"?state.settings.times:state.schedule_presets[name];
 state.phases.forEach((p,i)=>$("time-"+p).value=times[i]);
 updateTimeline();
}
function updateTimeline(){
 const {minutes,valid,dirty}=scheduleDraft();
 const timeline=$("timeline");timeline.replaceChildren();
 $("schedule-draft").textContent=!valid?"Los horarios deben estar ordenados sin horas repetidas.":dirty?"Borrador sin guardar; guarda antes de activar el horario.":"Horario guardado.";
 const segment=(phase,duration)=>{
  if(duration<=0)return;
  const item=document.createElement("div");item.className="timeline-segment phase-"+phase;
  item.style.flexGrow=String(duration);item.dataset.minutes=String(duration);item.dataset.phase=phase;
  item.title=state.labels[phase]+" · "+Math.floor(duration/60)+" h "+String(duration%60).padStart(2,"0")+" min";
  item.setAttribute("aria-label",item.title);timeline.append(item);
 };
 if(valid){
  if(minutes[0]>0)segment(state.phases.at(-1),minutes[0]);
  for(let i=0;i<minutes.length;i++)segment(state.phases[i],(minutes[i+1]??1440)-minutes[i]);
 }
 for(let i=0;i<state.phases.length;i++){
  const end=i+1<minutes.length?minutes[i+1]:minutes[0]+1440;
  const delta=end-minutes[i];
  $("duration-"+state.phases[i]).textContent=valid?Math.floor(delta/60)+" h "+String(delta%60).padStart(2,"0")+" min":"—";
 }
 buttons();
}
function page(name){
 for(const x of ["home","schedule","library","about"])$(x).hidden=x!==name;
 for(const b of document.querySelectorAll("button[data-page]"))b.setAttribute("aria-pressed",String(b.dataset.page===name));
}
async function initialize(){
 try{
  state=await request("state");
  if(!Array.isArray(state.phases)||state.phases.length!==6||new Set(state.phases).size!==6||state.phases.some(p=>!state.labels[p]))throw Error("Orden de fases inválido.");
  $("version").textContent="v"+state.version+" · WebView2";
  const saved=state.settings;
  $("live").textContent="Ahora: "+state.labels[state.phase]+" · Próximo: "+state.labels[state.next_phase]+" "+state.next_time+" · "+(saved.automatic?"Automático configurado":"Pausado");
  $("automatic").textContent=saved.automatic?"Cambio automático configurado en el perfil.":"Cambio automático desactivado.";
  $("health").textContent=state.damaged_count+" colecciones dañadas detectadas.";
  populateGallery(saved.theme);
  $("theme").value=saved.theme;$("mode").value=saved.display_mode;
  state.phases.forEach((p,i)=>{
   const b=button(state.labels[p],()=>selectPhase(p));b.dataset.phase=p;$("phases").append(b);
   const row=document.createElement("label");row.textContent=state.labels[p];const input=document.createElement("input");input.type="time";input.id="time-"+p;input.value=saved.times[i];input.disabled=!state.editable;row.append(input);const duration=document.createElement("small");duration.id="duration-"+p;row.append(duration);input.addEventListener("input",updateTimeline);$("times").append(row);
  });
  const now=button("Ahora",()=>selectPhase(state.phase,true));now.dataset.phase="now";$("phases").append(now);
  for(const b of document.querySelectorAll("button[data-page]"))b.addEventListener("click",()=>page(b.dataset.page));
  for(const b of document.querySelectorAll("[data-contact]"))b.addEventListener("click",async()=>{
   try{await request("contact",{network:b.dataset.contact});}
   catch(error){$("status").textContent=error.message;}
  });
  for(const id of ["theme","mode"])$(id).addEventListener("change",()=>{desired++;void pump();});
  for(const name of ["default","uniform","reset"])$("preset-"+name).addEventListener("click",()=>applySchedulePreset(name));
  $("save").addEventListener("click",()=>void action("save"));
  $("audition").addEventListener("click",()=>void action("audition"));
  $("automation-toggle").addEventListener("click",()=>void toggleAutomation());
  showStartup(state.startup);
  $("startup-toggle").addEventListener("click",()=>void toggleStartup());
  showUpdates(state.updates);
  $("updates-check").addEventListener("click",()=>void updateAction("update_start"));
  $("updates-auto").addEventListener("change",()=>void updateAction("update_consent",{enabled:$("updates-auto").checked}));
  $("updates-releases").addEventListener("click",async()=>{try{await request("open_releases");}catch(error){$("updates-status").textContent=error.message;}});
  if(state.updates)setInterval(()=>{if(updateState?.busy&&!running&&!polling)void updateAction("update_status");},1000);
  $("included-search").addEventListener("input",renderIncluded);
  renderIncluded();
  $("collection-import").addEventListener("click",()=>void portableAction("collection_review"));
  $("collection-export").addEventListener("click",()=>void portableAction("collection_export",{theme:$("theme").value}));
  $("backup-export").addEventListener("click",()=>void portableAction("backup_export"));
  $("backup-verify").addEventListener("click",()=>void portableAction("backup_verify"));
  $("backup-restore").addEventListener("click",()=>void portableAction("backup_review"));
  $("portable-confirm").addEventListener("click",()=>{
   if(portableKind==="backup")void portableAction("backup_restore");
   else if(portableKind==="collection")void portableAction("collection_commit",{indices:[...$("portable-rows").querySelectorAll("input:checked")].map(c=>Number(c.value))});
  });
  $("portable-cancel").addEventListener("click",()=>void portableAction("collection_cancel"));
  $("draft-new").addEventListener("click",()=>void draftAction("draft_begin",{source:null}));
  $("draft-duplicate").addEventListener("click",()=>void draftAction("draft_begin",{source:$("theme").value}));
  $("draft-name").addEventListener("input",draftButtons);
  $("draft-save").addEventListener("click",()=>void draftAction("draft_commit",{name:$("draft-name").value}));
  $("draft-cancel").addEventListener("click",()=>void draftAction("draft_cancel"));
  $("draft-batch").addEventListener("click",()=>void draftAction("draft_batch"));
  $("draft-undo").addEventListener("click",()=>void draftAction("draft_undo"));
  $("draft-swap").addEventListener("click",()=>void draftAction("draft_swap",{first:$("draft-first").value,second:$("draft-second").value}));
  for(const p of state.phases){
   for(const id of ["draft-first","draft-second"]){const o=document.createElement("option");o.value=p;o.textContent=state.labels[p];$(id).append(o);}
  }
  $("draft-second").selectedIndex=1;
  $("library-search").addEventListener("input",filterLibrary);
  $("historical").addEventListener("change",filterLibrary);
  filterLibrary();updateTimeline();
  phase=state.phase;$("phase-label").textContent=state.labels[phase];now.setAttribute("aria-pressed","true");
  desired++;
  await pump();
  if(!rendered)throw Error("No se pudo preparar la vista inicial.");
  $("dashboard").hidden=false;$("startup").hidden=true;
  // A minimized login must not depend on a renderer animation frame.
  // The preview has already decoded; foreground restore is validated separately.
  if(document.visibilityState==="visible"){
   await Promise.race([new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))),
    new Promise(resolve=>setTimeout(resolve,500))]);
  }
  host.postMessage({id:++sequence,op:"ready"});
  if(state.runtime){void pollRuntime();setInterval(pollRuntime,750);}
 }catch(error){$("startup-status").textContent=error.message;host.postMessage({id:++sequence,op:"startup_error"});}
}
void initialize();

