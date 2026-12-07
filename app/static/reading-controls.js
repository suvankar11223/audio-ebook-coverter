const readingToolbar=document.createElement('div');
readingToolbar.className='reading-controls';
readingToolbar.innerHTML='<label>ପଢ଼ିବା ଅକ୍ଷର · Reading size <select id="reading-size"><option value="20">20 px</option><option value="22">22 px</option><option value="24">24 px</option><option value="28">28 px</option></select></label><span>ପଢ଼ିବା ସୁବିଧା ପାଇଁ ଅକ୍ଷର ବଡ଼ କରନ୍ତୁ।</span>';
document.querySelector('.project-progress').after(readingToolbar);
document.querySelector('#reading-size').value='22';
try{
  let saved=localStorage.getItem('katharu-reading-size');
  if(!localStorage.getItem('katharu-reading-default-v2')){if(!saved||Number(saved)<22)saved='22';localStorage.setItem('katharu-reading-default-v2','1');}
  if(['20','22','24','28'].includes(saved))document.querySelector('#reading-size').value=saved;
}catch{}
function applyReadingSize(){const size=document.querySelector('#reading-size').value;document.documentElement.style.setProperty('--reading-size',size+'px');try{localStorage.setItem('katharu-reading-size',size);}catch{}}
document.querySelector('#reading-size').addEventListener('change',applyReadingSize);applyReadingSize();
