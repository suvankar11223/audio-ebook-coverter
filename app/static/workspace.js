/* No accounts or sign-in. A private browser workspace opens automatically. */
const originalFetch=window.fetch.bind(window);
const workspaceReady=(async()=>{
  const fragment=new URLSearchParams(window.location.hash.slice(1));
  if(fragment.has('workspace')){
    const token=fragment.get('workspace');history.replaceState(null,'',window.location.pathname+window.location.search);
    const restored=await originalFetch('/api/workspace/restore',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});
    if(!restored.ok)throw new Error('This recovery link is invalid or expired. Use the original browser or a newer saved link.');
  }
  const response=await originalFetch('/api/workspace');
  if(!response.ok)throw new Error('Your workspace is temporarily unavailable. Please retry.');
  const config=await response.json();
  if(!config.cloud){document.querySelector('.avatar').hidden=true;return;}
  document.querySelector('.privacy-card p').textContent='ବ୍ୟକ୍ତିଗତ କ୍ଲାଉଡ୍‌ରେ ସଞ୍ଚିତ';
  document.querySelector('.version').firstChild.textContent='PRIVATE WORKSPACE ';
  const save=document.querySelector('.avatar');save.textContent='Save access link';save.classList.add('workspace-access');save.setAttribute('aria-label','Save private workspace recovery link');
  save.addEventListener('click',async()=>{
    try{
      const response=await fetch('/api/workspace/recovery');if(!response.ok)throw new Error('Could not save your access link. Please retry.');
      const {token}=await response.json();const link=window.location.origin+'/#workspace='+encodeURIComponent(token);
      const body='KathaRuPustaka private workspace\n\n'+link+'\n\nKeep this link private. It opens your books on another device or after clearing browser data. Valid for one year; save a fresh link before it expires.\n';
      const url=URL.createObjectURL(new Blob([body],{type:'text/plain;charset=utf-8'}));const item=document.createElement('a');item.href=url;item.download='my-private-book-workspace.txt';document.body.append(item);item.click();item.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
      toast('Private access link saved. Keep it to reopen your books on another device.');
    }catch(error){toast(error.message,true);}
  });
  const privacy=document.querySelector('input[name=local_only]')?.closest('label');
  if(privacy){privacy.childNodes.forEach(node=>{if(node.nodeType===Node.TEXT_NODE)node.textContent=' ବ୍ୟକ୍ତିଗତ ରେକର୍ଡିଂ · Do not share with AI';});privacy.querySelector('small').textContent='Saved in private cloud storage. AI transcription and writing stay disabled for this recording.';}
})();
window.fetch=async(input,options={})=>{await workspaceReady;return originalFetch(input,{credentials:'same-origin',...options});};
workspaceReady.catch(error=>{const warning=document.createElement('p');warning.className='workspace-failure';warning.setAttribute('role','alert');warning.textContent=error.message;document.body.prepend(warning);});
