// Progressive enhancements for recording setup and source-based review.
const setup = $('#new-project-form');
const styleLabel = $('select[name=style]', setup).closest('label');
const templates = $('.template-options', setup);
const templateLabel = templates.previousElementSibling;
const custom = document.createElement('details');
custom.className = 'customize';
custom.innerHTML = '<summary>ନିଜ ପସନ୍ଦରେ ସଜାନ୍ତୁ · Customize</summary>';
$('.consent-note', setup).before(custom);
custom.append(styleLabel, templateLabel, templates);
const contextFields = document.createElement('div');
contextFields.innerHTML = `<label class="field-label">ବକ୍ତା · Speaker<input name="speaker" maxlength="240" autocomplete="off"/></label><label class="field-label">ସ୍ଥାନ / ଅବସର · Occasion<input name="occasion" maxlength="240" autocomplete="off"/></label><label class="field-label">ନାମ ଓ ବିଶେଷ ଶବ୍ଦ · Common terms<textarea name="glossary" maxlength="4000" rows="2"></textarea></label><label class="check-line"><input id="remember-speaker" type="checkbox"/> ଏହି ବ୍ରାଉଜର୍‌ରେ ମନେ ରଖନ୍ତୁ · Remember on this device</label>`;
custom.append(contextFields);
const permissionFields = document.createElement('div');
permissionFields.innerHTML = `<label class="check-line"><input type="checkbox" name="rights_confirmed" value="true" required/> ଏହି ରେକର୍ଡିଂରୁ ପୁସ୍ତକ କରିବା ପାଇଁ ମୋର ଅନୁମତି ଅଛି।<small>I have permission to process and publish this recording.</small></label><label class="check-line"><input type="checkbox" name="local_only" value="true"/> ବ୍ୟକ୍ତିଗତ ରେକର୍ଡିଂ · Keep on this computer<small>Cloud transcription and AI writing will be disabled. You can add your own transcript.</small></label>`;
$('.consent-note', setup).replaceWith(permissionFields);
$('#audio-file').accept = '.mp3,.wav,.m4a,.mp4,.ogg,.opus,.webm,audio/*,video/mp4';
$('.upload-drop small').textContent = 'MP3 · WAV · M4A · MP4 · OGG · OPUS · WebM';
$('#project-title').required = false;
$('#project-title').placeholder = 'ପୁସ୍ତକର ନାମ (ପରେ ମଧ୍ୟ ବଦଳାଇପାରିବେ)';
function categoryDefaults() {
  if (custom.open) return;
  const template = $('select[name=category]', setup).value === 'spiritual' ? 'spiritual' : 'classic';
  $(`input[name=template][value=${template}]`, setup).checked = true;
}
$('select[name=category]', setup).addEventListener('change', categoryDefaults);
setup.addEventListener('submit', () => {
  if (!$('#project-title').value.trim()) $('#project-title').value = $('#audio-file').files[0]?.name.replace(/\.[^.]+$/, '') || 'ନୂଆ ପୁସ୍ତକ';
  categoryDefaults();
  if ($('#remember-speaker').checked) {
    try { localStorage.setItem('katharu-speaker', JSON.stringify(Object.fromEntries(['speaker','occasion','glossary'].map(name => [name, $(`[name=${name}]`,setup).value])))); } catch {}
  } else { try { localStorage.removeItem('katharu-speaker'); } catch {} }
}, true);
dialog.addEventListener('toggle', () => {
  if (!dialog.open) return;
  try {
    const remembered = JSON.parse(localStorage.getItem('katharu-speaker') || 'null');
    if (remembered) { ['speaker','occasion','glossary'].forEach(name => $(`[name=${name}]`,setup).value = remembered[name] || ''); $('#remember-speaker').checked = true; }
  } catch {}
});

let clipEnd = null;
audio.addEventListener('timeupdate', () => { if (clipEnd !== null && audio.currentTime >= clipEnd) { audio.pause(); clipEnd = null; } });
function playClip(start, end) {
  clipEnd = end; audio.currentTime = Math.max(0, start);
  audio.play().catch(error => { clipEnd = null; toast(error.message, true); });
}
$('#audio-toggle').addEventListener('click', () => { clipEnd = null; });

const oldRender = renderEditor;
renderEditor = function() {
  oldRender();
  const project = state.active; if (!project) return;
  if (!project.chapters.length) {
    const preview = document.createElement('div');preview.className='live-book-preview';
    const title = document.createElement('h2');title.textContent=project.title;
    const note = document.createElement('p');note.textContent='ପୁସ୍ତକ ପ୍ରସ୍ତୁତ ହେଉଛି · Your book starts here';
    preview.append(title,note);$('#manuscript').prepend(preview);
  }
  $('#project-duration').textContent = formatDuration(project.duration_seconds);
  const stageMessages = {
    queued: 'ଆପଣଙ୍କ ରେକର୍ଡିଂ ପ୍ରସ୍ତୁତ ହେଉଛି · Preparing your recording',
    audio_preprocessing: 'ଧ୍ୱନି ସଫା ଓ ସଜାଯାଉଛି · Preparing clearer sound',
    audio_ready: 'ଧ୍ୱନି ପ୍ରସ୍ତୁତ · Ready to listen',
    transcription_queued: 'କଥା ଶୁଣିବା ଆରମ୍ଭ ହେଉଛି · Getting ready to listen',
    transcribing: 'ଓଡ଼ିଆ କଥା ଶୁଣାଯାଉଛି · Listening to the spoken Odia',
    transcript_ready: 'କଥା ଲେଖା ହୋଇଛି · Ready for your review',
    transcript_imported: 'ଆପଣଙ୍କ ଲେଖା ସଞ୍ଚିତ ଅଛି · Your transcript is saved'
  };
  if (stageMessages[project.stage]) $('#stage-message').textContent = stageMessages[project.stage];
  const filter = document.createElement('label'); filter.className = 'review-filter';
  filter.innerHTML = '<input type="checkbox" checked/> ଯାଞ୍ଚ ବାକି ଥିବା ଅଂଶ · Needs review';
  $('#segment-list').before(filter);
  $$('.review-filter').slice(0,-1).forEach(item=>item.remove());
  const applyFilter = () => $$('.segment-row').forEach((row,index) => { row.hidden = $('input',filter).checked && project.segments[index].review_status === 'human_reviewed'; });
  $('input',filter).addEventListener('change',applyFilter); applyFilter();
  $$('.segment-row').forEach((row,index) => {
    const segment=project.segments[index];
    const play=document.createElement('button'); play.type='button'; play.className='button button-light listen-chip'; play.textContent='▶ ୫ ସେକେଣ୍ଡ · Listen';
    $('.segment-text',row).append(play);
    play.addEventListener('click',()=>playClip(segment.start_seconds,Math.min(segment.end_seconds,segment.start_seconds+5)));
    const history=document.createElement('button');history.type='button';history.className='quiet-action';history.textContent='History / Undo';
    $('.segment-text',row).append(history);history.addEventListener('click',()=>showVersions(project.id,segment.id,$('.segment-text',row)));
  });
  $$('.book-chapter').forEach((section,index)=>{
    const chapter=project.chapters[index];
    $$('.block-source',section).forEach((chip,blockIndex)=>{
      const block=chapter.blocks[blockIndex];
      const sources=project.segments.filter(segment=>block.source_segment_ids.includes(segment.id)).sort((a,b)=>a.start_seconds-b.start_seconds);
      chip.addEventListener('click',()=> { if(sources.length) playClip(sources[0].start_seconds,sources[0].end_seconds); });
      const actions=document.createElement('div'); actions.className='paragraph-actions';
      actions.innerHTML='<button type="button" class="quiet-action original-words">ମୂଳ କଥା ରଖନ୍ତୁ · Keep original words</button><button type="button" class="quiet-action history">ପୂର୍ବ ଲେଖା · History / Undo</button><button type="button" class="quiet-action quote-card">ଉଦ୍ଧୃତି କାର୍ଡ · Quote card</button>';
      chip.after(actions);
      $('.original-words',actions).addEventListener('click',async()=>{try{await api(`/api/blocks/${block.id}/original`,{method:'POST'});await openProject(project.id);toast('ମୂଳ କଥା ଯୋଡ଼ାଗଲା। History ରୁ ପୂର୍ବ ଲେଖା ଫେରାଇପାରିବେ।');}catch(error){toast(error.message,true);}});
      $('.history',actions).addEventListener('click',()=>showVersions(project.id,block.id,actions));
      $('.quote-card',actions).addEventListener('click',()=>downloadQuote(project,block));
    });
  });
  api(`/api/projects/${project.id}/preferences`).then(preferences=>{
    if(state.active?.id!==project.id)return;
    if(preferences.local_only){$('#provider-note').textContent='ବ୍ୟକ୍ତିଗତ ରେକର୍ଡିଂ · Cloud AI disabled. Add your own transcript.';$('#transcribe-button').disabled=true;$('#suggest-knowledge').disabled=true;$('#generate-draft').disabled=true;}
    else {$('#suggest-knowledge').disabled=false;$('#generate-draft').disabled=false;}
  }).catch(()=>{});
};

async function showVersions(projectId,targetId,host) {
  try {
    const rows=(await api(`/api/projects/${projectId}/versions`)).filter(row=>row.target_id===targetId);
    $('.version-list',host)?.remove();
    const list=document.createElement('div');list.className='version-list';
    if(!rows.length)list.textContent='ଏପର୍ଯ୍ୟନ୍ତ ପୂର୍ବ ସଂପାଦନା ନାହିଁ · No earlier edits yet.';
    rows.forEach(row=>{
      const item=document.createElement('div');const text=document.createElement('p');text.textContent=row.snapshot.text;item.append(text);
      const restore=document.createElement('button');restore.type='button';restore.className='button button-light';restore.textContent='Restore · '+new Date(row.created_at+'Z').toLocaleString();
      restore.addEventListener('click',async()=>{try{await api(`/api/projects/${projectId}/versions/${row.id}/restore`,{method:'POST'});await openProject(projectId);toast('ପୂର୍ବ ଲେଖା ଫେରାଇ ଅଣାଗଲା।');}catch(error){toast(error.message,true);}});item.append(restore);list.append(item);
    });host.append(list);
  } catch(error){toast(error.message,true);}
}

async function downloadQuote(project,block) {
  await document.fonts.ready;
  const canvas=document.createElement('canvas');canvas.width=1080;canvas.height=1350;const ctx=canvas.getContext('2d');
  ctx.fillStyle='#f5f5ee';ctx.fillRect(0,0,1080,1350);ctx.strokeStyle='#ad9867';ctx.lineWidth=2;ctx.strokeRect(55,55,970,1240);
  ctx.fillStyle='#173e35';ctx.font='36px "Noto Serif Oriya", serif';
  const words=block.text.split(/\s+/);let line='',y=240;const lines=[];
  for(const word of words){const next=line?line+' '+word:word;if(ctx.measureText(next).width>830&&line){lines.push(line);line=word;}else line=next;}if(line)lines.push(line);
  if(lines.length>12){toast('କାର୍ଡ ପାଇଁ ଛୋଟ ଅନୁଚ୍ଛେଦ ବାଛନ୍ତୁ · Choose a shorter paragraph.',true);return;}
  for(const text of lines){ctx.fillText(text,125,y);y+=72;}
  ctx.font='26px "Noto Sans Oriya", sans-serif';ctx.fillText(project.title.slice(0,45),125,1160);ctx.font='22px "Noto Sans Oriya", sans-serif';ctx.fillText('କଥାରୁ ପୁସ୍ତକ',125,1220);
  canvas.toBlob(blob=>{if(!blob)return;const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='odia-quote.png';link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);},'image/png');
}
