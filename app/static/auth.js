/* The publishable key is public. Privileged keys never enter this module. */
const originalFetch=window.fetch.bind(window);
let cloudClient=null,cloudSession=null;
let authDialog=null;
const authenticationReady=(async()=>{
  const response=await originalFetch('/api/client-config');
  const config=await response.json();
  if(!config.cloud)return;
  await new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/assets/vendor/supabase.js';script.onload=resolve;script.onerror=()=>reject(new Error('The sign-in component could not load.'));document.head.append(script);});
  cloudClient=SupabaseSDK.createClient(config.supabase_url,config.publishable_key,{global:{fetch:originalFetch}});
  authDialog=document.createElement('dialog');authDialog.className='dialog-card auth-dialog';
  authDialog.innerHTML='<form id="account-form"><h2>କଥାରୁ ପୁସ୍ତକ</h2><p>ନିଜ ପୁସ୍ତକ ସୁରକ୍ଷିତ ରଖନ୍ତୁ · Sign in to your private library</p><label class="field-label">Email<input id="account-email" type="email" autocomplete="email" required/></label><label class="field-label">Password<input id="account-password" type="password" autocomplete="current-password" minlength="8" required/></label><p id="account-message" role="status"></p><button class="button button-dark" type="submit">Sign in</button><button class="button button-light" type="button" id="register-account">Create account</button></form>';
  document.body.append(authDialog);authDialog.addEventListener('cancel',event=>{if(!cloudSession)event.preventDefault();});
  const message=authDialog.querySelector('#account-message');
  function credentials(){return {email:authDialog.querySelector('#account-email').value,password:authDialog.querySelector('#account-password').value};}
  authDialog.querySelector('form').addEventListener('submit',async event=>{event.preventDefault();message.textContent='Signing in…';const {error}=await cloudClient.auth.signInWithPassword(credentials());message.textContent=error?error.message:'';});
  authDialog.querySelector('#register-account').addEventListener('click',async()=>{if(!authDialog.querySelector('form').reportValidity())return;const {error}=await cloudClient.auth.signUp({...credentials(),options:{emailRedirectTo:window.location.origin}});message.textContent=error?error.message:'Check your email to confirm your account, then sign in.';});
  const {data}=await cloudClient.auth.getSession();cloudSession=data.session;
  const accountButton=document.querySelector('.avatar');
  accountButton.textContent=cloudSession?'↪':'Sign in';accountButton.setAttribute('aria-label',cloudSession?'Sign out':'Sign in');
  accountButton.onclick=()=>cloudSession?cloudClient.auth.signOut():authDialog.showModal();
  if(!cloudSession)authDialog.showModal();
  const privacy=document.querySelector('input[name=local_only]')?.closest('label');
  if(privacy){privacy.childNodes.forEach(node=>{if(node.nodeType===Node.TEXT_NODE)node.textContent=' ବ୍ୟକ୍ତିଗତ ରେକର୍ଡିଂ · Do not share with AI';});privacy.querySelector('small').textContent='Saved in private cloud storage. AI transcription and writing stay disabled for this recording.';}
  let channel=null;
  function listenForProgress(){
    if(channel)cloudClient.removeChannel(channel);
    if(!cloudSession)return;
    channel=cloudClient.channel('my-books-'+cloudSession.user.id).on('postgres_changes',{event:'*',schema:'public',table:'projects',filter:'user_id=eq.'+cloudSession.user.id},payload=>{
      setTimeout(()=>{if(typeof state!=='undefined'&&state.active?.id===payload.new?.id)openProject(payload.new.id);else if(typeof refreshProjects==='function')refreshProjects().catch(()=>{});},0);
    }).subscribe();
  }
  cloudClient.auth.onAuthStateChange((event,session)=>{
    cloudSession=session;accountButton.textContent=session?'↪':'Sign in';accountButton.setAttribute('aria-label',session?'Sign out':'Sign in');
    document.dispatchEvent(new CustomEvent('accountchange'));
    if(session){authDialog.close();listenForProgress();setTimeout(()=>{if(typeof refreshProjects==='function')refreshProjects().catch(()=>{});},0);}
    else{if(typeof audio!=='undefined'){audio.pause();audio.removeAttribute('src');audio.load();delete audio.dataset.project;}if(channel){cloudClient.removeChannel(channel);channel=null;}if(typeof watchers!=='undefined'){watchers.forEach(timer=>clearInterval(timer));watchers.clear();}if(typeof state!=='undefined'){state.active=null;state.projects=[];renderProjects();showView('library');}if(!authDialog.open)authDialog.showModal();}
  });
  listenForProgress();
  // User-visible polling fallback; not a keep-alive job when the site is closed.
  setInterval(()=>{if(!cloudSession||document.visibilityState!=='visible'||typeof state==='undefined')return;if(state.active?.status==='processing')openProject(state.active.id);},8000);
})();
window.fetch=async(input,options={})=>{
  await authenticationReady;
  const url=typeof input==='string'?input:input.url;
  if(cloudClient&&url.startsWith('/api/')){
    const {data}=await cloudClient.auth.getSession();const headers=new Headers(options.headers||{});
    if(data.session)headers.set('Authorization','Bearer '+data.session.access_token);
    options={...options,headers};
  }
  return originalFetch(input,options);
};
authenticationReady.catch(error=>{const warning=document.createElement('p');warning.className='auth-failure';warning.setAttribute('role','alert');warning.textContent='Sign-in service is unavailable. Your saved books remain in cloud storage. '+error.message;document.body.prepend(warning);});
