/* No accounts or sign-in. A private browser workspace opens automatically. */
const originalFetch=window.fetch.bind(window);
let workspacePromise=null;
async function openWorkspace(){
  const fragment=new URLSearchParams(window.location.hash.slice(1));
  if(fragment.has('workspace')){
    const token=fragment.get('workspace');
    const restored=await originalFetch('/api/workspace/restore',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});
    if(!restored.ok)throw new Error('This recovery link is invalid or expired. Use the original browser or a newer saved link.');
    history.replaceState(null,'',window.location.pathname+window.location.search);
  }
  const response=await originalFetch('/api/workspace');
  if(!response.ok)throw new Error('Your workspace is temporarily unavailable. Please retry.');
  const config=await response.json();
  document.querySelector('.workspace-failure')?.remove();
  if(!config.cloud){document.querySelector('.avatar').hidden=true;return;}
  document.querySelector('.privacy-card p').textContent='ବ୍ୟକ୍ତିଗତ କ୍ଲାଉଡ୍‌ରେ ସଞ୍ଚିତ';
  document.querySelector('.version').firstChild.textContent='PRIVATE WORKSPACE ';
  const save=document.querySelector('.avatar');save.textContent='Save access link';save.classList.add('workspace-access');save.setAttribute('aria-label','Save private workspace recovery link');
  save.onclick=async()=>{
    try{
      const response=await fetch('/api/workspace/recovery');if(!response.ok)throw new Error('Could not save your access link. Please retry.');
      const {token}=await response.json();const link=window.location.origin+'/#workspace='+encodeURIComponent(token);
      const body='KathaRuPustaka private workspace\n\n'+link+'\n\nKeep this link private. It opens your books on another device or after clearing browser data. Valid for one year; save a fresh link before it expires.\n';
      const url=URL.createObjectURL(new Blob([body],{type:'text/plain;charset=utf-8'}));const item=document.createElement('a');item.href=url;item.download='my-private-book-workspace.txt';document.body.append(item);item.click();item.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
      toast('Private access link saved. Keep it to reopen your books on another device.');
    }catch(error){toast(error.message,true);}
  };
  const privacy=document.querySelector('input[name=local_only]')?.closest('label');
  if(privacy){privacy.childNodes.forEach(node=>{if(node.nodeType===Node.TEXT_NODE)node.textContent=' ବ୍ୟକ୍ତିଗତ ରେକର୍ଡିଂ · Do not share with AI';});privacy.querySelector('small').textContent='Saved in private cloud storage. AI transcription and writing stay disabled for this recording.';}
}
function connectionWarning(message){
  let warning=document.querySelector('.workspace-failure');
  if(!warning){warning=document.createElement('div');warning.className='workspace-failure';warning.setAttribute('role','alert');const text=document.createElement('span');text.className='connection-message';const reconnect=document.createElement('button');reconnect.type='button';reconnect.className='button button-dark';reconnect.textContent='Reconnect';reconnect.onclick=async()=>{reconnect.disabled=true;try{await ensureWorkspace();await refreshHealth();await refreshProjects();toast('Connected. Your selected recording has been kept.');}catch(error){connectionWarning(error.message);}finally{reconnect.disabled=false;}};warning.append(text,reconnect);document.body.prepend(warning);}
  warning.querySelector('.connection-message').textContent=message;
}
function ensureWorkspace(){
  if(!workspacePromise)workspacePromise=openWorkspace().catch(error=>{workspacePromise=null;connectionWarning(error.message);throw error;});
  return workspacePromise;
}
window.fetch=async(input,options={})=>{
  try{await ensureWorkspace();return await originalFetch(input,{credentials:'same-origin',...options});}
  catch(error){
    if(error instanceof TypeError){workspacePromise=null;const local=['127.0.0.1','localhost'].includes(window.location.hostname);const message=local?'Cannot reach the local studio. Open Start Studio.cmd, then press Reconnect. Your selected file is kept.':'The studio is temporarily unavailable. Press Reconnect to retry; your selected file is kept.';connectionWarning(message);throw new Error(message);}
    throw error;
  }
};
