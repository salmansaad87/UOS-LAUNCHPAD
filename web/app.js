"use strict";
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=launchpad-token]').content;
async function api(route,method="GET"){
 const response=await fetch("/api/v1/"+route,{method,headers:{"X-Launchpad-Token":token},cache:"no-store",redirect:"error"});
 const data=await response.json();
 if(!response.ok)throw Error(data.error||"Request failed");
 return data;
}
async function update(){
 const [s,l]=await Promise.all([api("service"),api("logs")]);
 $("status").textContent=s.status;
 $("url").textContent=s.url;
 $("logs").textContent=l.log||"No logs yet.";
}
function notice(e){$("notice").textContent=e.message||String(e);}
const controls=[...document.querySelectorAll("[data-action]")];
for(const b of controls)b.addEventListener("click",async()=>{
 for(const c of controls)c.disabled=true;
 try{const s=await api(b.dataset.action,"POST");$("notice").textContent=s.status==="failed"?"Service failed. Read the recent logs.":"";await update();}
 catch(e){notice(e);}
 finally{for(const c of controls)c.disabled=false;}
});
$("refresh").onclick=()=>update().catch(notice);
$("connection").onclick=async()=>{
 try{
 const node=$("device");
 if(!node.hidden){node.textContent="";node.hidden=true;$("connection").textContent="Show local device code";return;}
 const s=await api("connection");node.textContent=s.device_code;node.hidden=false;$("connection").textContent="Hide local device code";
 }catch(e){notice(e);}
};
update().catch(notice);
