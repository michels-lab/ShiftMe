"use strict";
const $=id=>document.getElementById(id);
const host=window.chrome.webview;
let sequence=0,pending=null,state=null,phase=null,following=true,desired=0,running=false,rendered=null;
function request(op,args={}){
 if(pending)throw Error("Solicitud en curso");
 const id=++sequence;
 return new Promise((resolve,reject)=>{
  pending={id,resolve,reject};
  host.postMessage({id,op,...args});
 });
}
host.addEventListener("message",({data})=>{
 if(!pending||data.id!==pending.id)return;
 const current=pending;pending=null;
 data.ok?current.resolve(data.data):current.reject(Error(data.error));
});
function button(text,action){
 const b=document.createElement("button");b.textContent=text;b.type="button";b.addEventListener("click",action);return b;
}
function selectPhase(value,follow=false){
 phase=value;following=follow;
 $("phase-label").textContent=state.labels[phase];
 for(const b of $("phases").children)b.setAttribute("aria-pressed",String(b.dataset.phase===(following?"now":phase)));
 desired++;void pump();
}
async function pump(){
 if(running||!state)return;
 running=true;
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
    $("status").textContent="Vista verificada: "+state.labels[wanted];
   }
   if(revision===desired)break;
  }
 }catch(error){$("status").textContent=error.message;rendered=null; $("preview").removeAttribute("src");}
 finally{running=false;}
}
function page(name){
 for(const x of ["home","schedule","library"])$(x).hidden=x!==name;
 for(const b of document.querySelectorAll("nav button"))b.setAttribute("aria-pressed",String(b.dataset.page===name));
}
async function initialize(){
 try{
  state=await request("state");
  $("version").textContent="v"+state.version+" · WebView2";
  const saved=state.settings;
  $("live").textContent="Ahora: "+state.labels[state.phase]+" · Próximo: "+state.labels[state.next_phase]+" "+state.next_time+" · "+(saved.automatic?"Automático configurado":"Pausado");
  $("automatic").textContent=saved.automatic?"Cambio automático configurado en el perfil.":"Cambio automático desactivado.";
  $("health").textContent=state.damaged_count+" colecciones dañadas detectadas.";
  for(const theme of state.themes){
   const option=document.createElement("option");option.value=theme.id;option.textContent=theme.name;option.disabled=theme.phase_count!==6;$("theme").append(option);
   const b=button(theme.name+" · "+theme.phase_count+"/6",()=>{$("theme").value=theme.id;page("home");desired++;void pump();});b.disabled=theme.phase_count!==6;$("collections").append(b);
  }
  $("theme").value=saved.theme;$("mode").value=saved.display_mode;
  Object.keys(state.labels).forEach((p,i)=>{
   const b=button(state.labels[p],()=>selectPhase(p));b.dataset.phase=p;$("phases").append(b);
   const row=document.createElement("div");row.textContent=state.labels[p]+" · "+saved.times[i];$("times").append(row);
  });
  const now=button("Ahora",()=>selectPhase(state.phase,true));now.dataset.phase="now";$("phases").append(now);
  for(const b of document.querySelectorAll("nav button"))b.addEventListener("click",()=>page(b.dataset.page));
  for(const id of ["theme","mode"])$(id).addEventListener("change",()=>{desired++;void pump();});
  phase=state.phase;$("phase-label").textContent=state.labels[phase];now.setAttribute("aria-pressed","true");
  desired++;
  await pump();
  if(!rendered)throw Error("No se pudo preparar la vista inicial.");
  $("dashboard").hidden=false;$("startup").hidden=true;
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  host.postMessage({id:++sequence,op:"ready"});
 }catch(error){$("startup-status").textContent=error.message;}
}
void initialize();
