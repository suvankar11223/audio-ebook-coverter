const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const state = { projects: [], active: null, toastTimer: null, health: null };
const dialog = $("#new-dialog");
const audio = $("#source-audio");


async function api(path, options = {}) {
  const response = await fetch(path, options);
  const type = response.headers.get("content-type") || "";
  if (!response.ok) {
    const body = type.includes("json") ? await response.json() : { detail: await response.text() };
    const error=new Error(body.detail || "ଅନୁରୋଧ ସମାପ୍ତ ହୋଇପାରିଲା ନାହିଁ।");error.status=response.status;throw error;
  }
  return type.includes("json") ? response.json() : response;
}
function toast(message, error = false) {
  const item = $("#toast"); item.textContent = message; item.classList.toggle("error", error); item.classList.add("show");
  clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => item.classList.remove("show"), 3400);
}
function escapeHtml(text = "") { return String(text).replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[char])); }
function formatDuration(seconds) {
  if (seconds == null || !Number.isFinite(Number(seconds))) return "ଅବଧି ଅଜଣା";
  const n = Math.round(Number(seconds)); const h = Math.floor(n / 3600); const m = Math.floor((n % 3600) / 60); const s = n % 60;
  return h ? `${h} ଘଣ୍ଟା ${m} ମିନିଟ୍` : `${m} ମିନିଟ୍ ${s} ସେକେଣ୍ଡ`;
}
function formatTime(seconds) { const n = Math.floor(Number(seconds) || 0); return `${String(Math.floor(n / 3600)).padStart(2,"0")}:${String(Math.floor((n%3600)/60)).padStart(2,"0")}:${String(n%60).padStart(2,"0")}`; }
function statusLabel(project) {
  if (project.status === "book_ready") return "ପୁସ୍ତକ ଖସଡ଼ା ପ୍ରସ୍ତୁତ";
  if (project.status === "processing") return "ପ୍ରକ୍ରିୟା ଚାଲିଛି";
  if (project.status === 'uploading') return 'ଅପଲୋଡ୍ ପୁଣି ଆରମ୍ଭ କରନ୍ତୁ';
  if (project.status === "failed") return "ପୁଣି ଚେଷ୍ଟା ଦରକାର";
  if (project.status === "transcript_review") return "ସମୀକ୍ଷା ଦରକାର";
  if (project.status === "ready_for_transcription") return "ଧ୍ୱନି ପ୍ରସ୍ତୁତ";
  return "ରେକର୍ଡିଂ ଯୋଡ଼ାଗଲା";
}
function renderProjects() {
  const list = $("#project-list");
  $("#nav-count").textContent = state.projects.length; $("#book-count").textContent = state.projects.length;
  $("#empty-state").classList.toggle("hidden", state.projects.length > 0); list.classList.toggle("hidden", !state.projects.length);
  list.innerHTML = state.projects.map(project => `<article class="project-card" data-id="${escapeHtml(project.id)}" tabindex="0" role="button" aria-label="${escapeHtml(project.title)} ପୁସ୍ତକ ଖୋଲନ୍ତୁ"><div class="project-card-top"><span class="project-mini-cover">ଓ</span><span class="status-pill ${project.status === "failed" ? "failed" : ""}">${statusLabel(project)}</span></div><h3>${escapeHtml(project.title)}</h3><p>${escapeHtml(project.original_filename)} · ${formatDuration(project.duration_seconds)}</p><div class="card-rule"></div><div class="project-card-bottom"><span>${project.chapters.length} ଅଧ୍ୟାୟ</span><span>${project.segments.length} ଉତ୍ସ ଅଂଶ</span></div></article>`).join("");
  $$(".project-card").forEach(card => { card.addEventListener("click", () => openProject(card.dataset.id)); card.addEventListener("keydown", event => { if (event.key === "Enter") openProject(card.dataset.id); }); });
}
async function refreshProjects() { state.projects = await api("/api/projects"); renderProjects(); }
function showView(name) {
  $("#library-view").classList.toggle("hidden", name !== "library"); $("#editor-view").classList.toggle("hidden", name !== "editor");
  $("#crumb-current").textContent = name === "library" ? "ମୋ ପୁସ୍ତକ" : (state.active?.title || "ପୁସ୍ତକ ସମ୍ପାଦନା");
}
async function openProject(id) {
  $("#draft-results").replaceChildren(); $("#knowledge-suggestions").replaceChildren();
  try { await refreshHealth(); state.active = await api(`/api/projects/${id}`); renderEditor(); showView("editor"); if(state.active.status === "processing") watchProject(id); }
  catch (error) { toast(error.message, true); }
}
function renderEditor() {
  const project = state.active; if (!project) return;
  $("#editor-title").textContent = project.title; $("#crumb-current").textContent = project.title;
  $("#source-filename").textContent = project.original_filename; $("#source-meta").textContent = `${formatDuration(project.duration_seconds)} · ମୂଳ ଫାଇଲ୍ ସୁରକ୍ଷିତ`;
  $("#project-stage").textContent = statusLabel(project); $("#project-duration").textContent = `${project.chunks.length}ଟି ଅଡିଓ ଅଂଶ`;
  $("#stage-message").textContent = project.error_message ? `${project.stage_message} ${project.error_message}` : project.stage_message;
  const percent = project.status === "book_ready" ? 100 : project.status === "ready_for_transcription" || project.status === "transcript_review" ? 58 : project.status === "processing" ? 35 : project.status === "failed" ? 12 : 8;
  $("#progress-fill").style.width = `${percent}%`; const audioUrl = `/api/projects/${project.id}/audio`; const isMpeg=/\.(mpeg|mpg)$/i.test(project.original_filename); if((!isMpeg||!["uploaded","processing"].includes(project.status))&&audio.getAttribute("src")!==audioUrl)audio.src=audioUrl;
  const canRestart = project.status === "failed" || project.status==='uploading' || (project.status === "uploaded" && !project.chunks.length);
  $("#retry-project").classList.toggle("hidden", !canRestart);
  $("#retry-project").textContent = project.status === "uploaded" ? "ଧ୍ୱନି ପ୍ରସ୍ତୁତ କରନ୍ତୁ ↗" : "ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ ↻";
  $("#segment-count").textContent = `${project.segments.length}ଟି ଅଂଶ`;
  const canTranscribe = project.chunks.length > 0 && !project.chapters.length && project.status !== "processing" && Boolean(state.health?.transcription_configured);
  $("#transcribe-button").disabled = !canTranscribe;
  $("#transcribe-button").textContent = project.status === "processing" && project.stage.includes("transcrib") ? "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ହେଉଛି…" : "ସମ୍ପୂର୍ଣ୍ଣ ପୁସ୍ତକ କରନ୍ତୁ";
  $("#provider-note").textContent = !project.chunks.length ? "ପ୍ରଥମେ ରେକର୍ଡିଂ ପ୍ରସ୍ତୁତ ହେବ। ଆପଣଙ୍କ ମୂଳ ଫାଇଲ୍ ସୁରକ୍ଷିତ ଅଛି।" : state.health?.transcription_configured ? "Your audio will be processed by Sarvam to create a draft Odia book. Review names and verses before publishing." : "Automatic book creation is not available yet. Your recording is saved; return when the service is ready, or add a transcript yourself.";
  $("#delete-project").disabled=project.status==="processing";
  const segments = project.segments;
  $("#segment-list").innerHTML = segments.length ? segments.map((segment,index) => `<div class="segment-row"><button class="segment-time" data-seek="${segment.start_seconds}" aria-label="${formatTime(segment.start_seconds)} ଅଡିଓ ଚଲାନ୍ତୁ">${formatTime(segment.start_seconds)}</button><div class="segment-text"><label class="transcript-pick"><input type="checkbox" name="selected-transcript" value="${segment.id}" aria-label="AI ସୁପାରିଶ ପାଇଁ ଉତ୍ସ ଅଂଶ ବାଛନ୍ତୁ"/>${escapeHtml(segment.text)}</label><small class="source-id">${index + 1}</small><button class="edit-segment" data-segment="${segment.id}">ସଂପାଦନା</button></div></div>`).join("") : `<div class="transcript-empty"><span>ଅ</span><p>ପ୍ରସ୍ତୁତି ପରେ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ଏଠାରେ ଦେଖାଯିବ। ପ୍ରତ୍ୟେକ ଲାଇନ୍‌କୁ ମୂଳ ଧ୍ୱନି ସହ ଶୁଣିପାରିବେ।</p></div>`;
  $$("[data-seek]").forEach(button => button.addEventListener("click", () => { audio.currentTime = Number(button.dataset.seek); audio.play(); }));
  $$(".edit-segment").forEach(button => button.addEventListener("click", () => {
    const segment = state.active.segments.find(item => item.id === button.dataset.segment); const row = button.closest(".segment-row");
    $(".segment-text", row).innerHTML = `<form class="segment-edit-form"><textarea rows="3" required>${escapeHtml(segment.text)}</textarea><button class="button button-light" type="submit">ଯାଞ୍ଚିତ ପାଠ ସଞ୍ଚୟ</button></form>`;
    $("form", row).addEventListener("submit", async event => { event.preventDefault(); try { await api(`/api/segments/${segment.id}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:$("textarea",event.currentTarget).value})});state.active=await api(`/api/projects/${state.active.id}`);renderEditor();toast("ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ସଂପାଦନା ସଞ୍ଚୟ ହୋଇଛି।"); }catch(error){toast(error.message,true);} });
  }));
  const composer = $("#chapter-composer"); composer.classList.toggle("hidden", !segments.length);
  const knowledgeComposer=$("#knowledge-composer");knowledgeComposer.classList.toggle("hidden",!segments.length);
  $("#knowledge-count").textContent=project.knowledge_units.length;
  $("#knowledge-list").innerHTML=project.knowledge_units.map((unit,index)=>`<div class="knowledge-row"><span>${index+1}</span><div><small>${escapeHtml(unit.kind)}</small><p>${escapeHtml(unit.content)}</p><em>${unit.source_segment_ids.map(id=>{const found=segments.find(item=>item.id===id);return found?formatTime(found.start_seconds):"ଅଜଣା"}).join(", ")}</em></div></div>`).join("")||`<p class="knowledge-placeholder">ଉତ୍ସରୁ ଯାଞ୍ଚ କରାଯାଇଥିବା ମୁଖ୍ୟ ଧାରଣା, ଉଦାହରଣ ଓ ସର୍ତ୍ତଗୁଡ଼ିକୁ ଏଠାରେ ତାଲିକା କରନ୍ତୁ।</p>`;
  $("#knowledge-sources").innerHTML=segments.map((segment,index)=>`<label><input type="checkbox" name="knowledge-source" value="${segment.id}"/> ${index+1} · ${formatTime(segment.start_seconds)}</label>`).join("");
  const manuscript = $("#manuscript");
  if (!project.chapters.length) {
    manuscript.innerHTML = `<div class="manuscript-empty"><span class="manuscript-ornament">❧</span><h2>${segments.length ? "ଉତ୍ସ ଯାଞ୍ଚିତ ଅଧ୍ୟାୟ ଯୋଡ଼ନ୍ତୁ" : "ଆପଣଙ୍କ ପୁସ୍ତକ ଏଠାରେ ଗଢ଼ିବ"}</h2><p>${segments.length ? "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ଶୁଣି ଯାଞ୍ଚ କରନ୍ତୁ। ତାପରେ ଅଧ୍ୟାୟ ତିଆରି କରି ପ୍ରତ୍ୟେକ ଅନୁଚ୍ଛେଦକୁ ତାହାର ଉତ୍ସ ସମୟଖଣ୍ଡ ସହ ଯୋଡ଼ନ୍ତୁ।" : "ପ୍ରଥମେ ଧ୍ୱନି ପ୍ରସ୍ତୁତ କରନ୍ତୁ। ତାପରେ ଓଡ଼ିଆ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ଯାଞ୍ଚ କରି ଅଧ୍ୟାୟ ସଜାନ୍ତୁ।"}</p></div>`;
  } else {
    manuscript.innerHTML = project.chapters.map(chapter => `<section class="book-chapter"><div class="chapter-heading"><small>ଅଧ୍ୟାୟ ${String(chapter.position).padStart(2,"0")}</small><h2>${escapeHtml(chapter.title)}</h2></div>${chapter.blocks.map(block => `<p class="content-block">${escapeHtml(block.text)}</p><div class="block-source">◉ ଉତ୍ସ: ${block.source_segment_ids.map(id => {const found=segments.find(s=>s.id===id);return found?formatTime(found.start_seconds):"ଅଜଣା";}).join(", ")}</div>`).join("")}<form class="add-block-form" data-chapter="${chapter.id}"><textarea name="text" rows="4" placeholder="ଉତ୍ସ ଅଂଶ ଆଧାରରେ ନିଜେ ସମ୍ପାଦିତ ଅନୁଚ୍ଛେଦ ଲେଖନ୍ତୁ…" required></textarea><div class="source-choice">${segments.map((segment,index)=>`<label><input type="checkbox" name="sources" value="${segment.id}"/> ${index+1} · ${formatTime(segment.start_seconds)}</label>`).join("")}</div><button class="button button-light" type="submit">ଉତ୍ସ ସହ ଅନୁଚ୍ଛେଦ ଯୋଡ଼ନ୍ତୁ</button></form></section>`).join("");
    $$(".add-block-form").forEach(form => form.addEventListener("submit", saveBlock));
    $$(".book-chapter", manuscript).forEach((section, chapterIndex) => {
      const chapter = project.chapters[chapterIndex];
      $$(".block-source", section).forEach((sourceLink, blockIndex) => {
        const block = chapter.blocks[blockIndex];
        const first = segments.find(segment => segment.id === block.source_segment_ids[0]);
        sourceLink.setAttribute("role", "button"); sourceLink.tabIndex = 0;
        const play = () => { if (first) { audio.currentTime = first.start_seconds; audio.play().catch(error => toast(error.message, true)); } };
        sourceLink.addEventListener("click", play);
        sourceLink.addEventListener("keydown", event => { if(event.key === "Enter" || event.key === " ") { event.preventDefault(); play(); } });
        const edit = document.createElement("button"); edit.type="button"; edit.className="quiet-action"; edit.textContent="ସଂପାଦନା";
        sourceLink.after(edit);
        edit.addEventListener("click", () => {
          edit.disabled=true;
          const paragraph=sourceLink.previousElementSibling;
          const form=document.createElement("form"); form.className="paragraph-edit";
          form.innerHTML=`<textarea rows="5" required maxlength="30000">${escapeHtml(block.text)}</textarea><div class="source-choice">${segments.map((segment,index)=>`<label><input type="checkbox" name="sources" value="${segment.id}" ${block.source_segment_ids.includes(segment.id)?"checked":""}/> ${index+1} · ${formatTime(segment.start_seconds)}</label>`).join("")}</div><button class="button button-light" type="submit">ସଂପାଦନା ସଞ୍ଚୟ</button><button class="quiet-action cancel-edit" type="button">ବାତିଲ୍</button>`;
          paragraph.hidden=true;sourceLink.before(form);
          $(".cancel-edit",form).addEventListener("click",()=>{form.remove();paragraph.hidden=false;edit.disabled=false;});
          form.addEventListener("submit",async event=>{event.preventDefault();try{await api(`/api/blocks/${block.id}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:$("textarea",form).value,source_segment_ids:$$('input[name=sources]:checked',form).map(item=>item.value)})});state.active=await api(`/api/projects/${project.id}`);renderEditor();toast("ସଂପାଦନା ସଞ୍ଚିତ ହୋଇଛି।");}catch(error){toast(error.message,true);}});
        });
      });
    });
  }
  const writer=$("#writer-panel");writer.classList.toggle("hidden",!segments.length||!project.chapters.length||!project.knowledge_units.length);
  $("#draft-chapter-select").innerHTML=project.chapters.map(chapter=>`<option value="${chapter.id}">${escapeHtml(chapter.title)}</option>`).join("");
  $("#draft-knowledge-choice").innerHTML=project.knowledge_units.map((unit,index)=>`<label><input type="checkbox" name="draft-knowledge" value="${unit.id}"/> ${index+1} · ${escapeHtml(unit.kind)}</label>`).join("");
  $("#play-source").onclick = () => { audio.currentTime = 0; audio.play(); };
}
async function createProject(event) {
  const selected=$('#audio-file').files[0];
  if(!recordingIsValid(selected)){event.preventDefault();return;}
  event.preventDefault(); const form = event.currentTarget; const data = new FormData(form); const button = $("#create-button"); button.disabled = true; button.textContent = "ରେକର୍ଡିଂ ଅପଲୋଡ୍ ହେଉଛି…";
  try {
    const project=await uploadRecording(selected,data,(percent,resuming)=>{button.textContent=`${resuming?'Resuming':'Saving'} recording… ${percent}%`;});
    dialog.close();form.reset();$('#file-label').textContent='ଅଡିଓ କିମ୍ବା MP4 / MPEG ଭିଡିଓ ବାଛନ୍ତୁ';
    await refreshProjects();await openProject(project.id);
    if(project.status==='processing')watchProject(project.id);
    toast(project.status==='failed'?'Recording saved; open its details and retry the failed stage.':'Recording saved. Audio preparation continues automatically.');
  }
  catch(error){await refreshProjects().catch(()=>{});toast(error.message,true);} finally{button.disabled=false;button.innerHTML="ପୁସ୍ତକ ତିଆରି କରନ୍ତୁ <span>→</span>";}
}
const watchers = new Map();
function watchProject(id) { if(watchers.has(id)) return; const timer=setInterval(async()=>{try{const project=await api(`/api/projects/${id}`);if(state.active?.id===id){state.active=project;renderEditor();}if(project.status!=="processing"){clearInterval(timer);watchers.delete(id);await refreshProjects();if(state.active?.id===id){state.active=project;renderEditor();}}}catch{clearInterval(timer);watchers.delete(id);}},2400);watchers.set(id,timer); }
async function saveSegments(event) {
  const form = event.currentTarget;
  event.preventDefault(); const start=Number($("#segment-start").value), end=Number($("#segment-end").value); const text=$("#segment-text").value.trim();
  try { state.active=await api(`/api/projects/${state.active.id}/segments`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({segments:[{start_seconds:start,end_seconds:end,text}]})});form.reset();$("#segment-start").value=end;$("#segment-end").value=end+5;renderEditor();await refreshProjects();toast("ସମୟ ଓ ଉତ୍ସ ସହ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ସଞ୍ଚୟ ହୋଇଛି।"); }
  catch(error){toast(error.message,true);}
}
async function saveChapter(event) {
  const form = event.currentTarget;
  event.preventDefault();try{await api(`/api/projects/${state.active.id}/chapters`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title:$("#chapter-title-input").value})});state.active=await api(`/api/projects/${state.active.id}`);form.reset();renderEditor();toast("ଅଧ୍ୟାୟ ଯୋଡ଼ାଗଲା।");}catch(error){toast(error.message,true);}
}
async function saveBlock(event) {
  event.preventDefault();const form=event.currentTarget;const sources=$$("input[name=sources]:checked",form).map(input=>input.value);if(!sources.length){toast("ଅନୁଚ୍ଛେଦ ପାଇଁ ଅତି କମରେ ଗୋଟିଏ ଉତ୍ସ ଅଂଶ ବାଛନ୍ତୁ।",true);return;}
  try{await api(`/api/chapters/${form.dataset.chapter}/blocks`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:$("textarea",form).value,source_segment_ids:sources})});state.active=await api(`/api/projects/${state.active.id}`);renderEditor();toast("ଅନୁଚ୍ଛେଦ ଉତ୍ସ ସହ ଯୋଡ଼ାଗଲା।");}catch(error){toast(error.message,true);}
}
async function saveKnowledge(event){
  event.preventDefault();const sources=$$("input[name=knowledge-source]:checked").map(input=>input.value);if(!sources.length){toast("ଜ୍ଞାନ ଉପାଦାନ ସହ ଅତି କମରେ ଗୋଟିଏ ଉତ୍ସ ଅଂଶ ଯୋଡ଼ନ୍ତୁ।",true);return;}
  try{await api(`/api/projects/${state.active.id}/knowledge`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind:$("#knowledge-kind").value,content:$("#knowledge-content").value,source_segment_ids:sources})});state.active=await api(`/api/projects/${state.active.id}`);renderEditor();toast("ଉତ୍ସ ଯାଞ୍ଚ ସହ ଜ୍ଞାନ ଉପାଦାନ ଯୋଡ଼ାଗଲା।");}catch(error){toast(error.message,true);}
}
async function suggestKnowledge(){
  const source_segment_ids=$$("input[name=selected-transcript]:checked").map(item=>item.value);if(!source_segment_ids.length){toast("AI ସୁପାରିଶ ପାଇଁ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ଅଂଶ ବାଛନ୍ତୁ।",true);return;}
  if(!confirm("ଚୟିତ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ଅଂଶଗୁଡ଼ିକୁ ଜ୍ଞାନ ଉପାଦାନ ସୁପାରିଶ ପାଇଁ Sarvam AI-କୁ ପଠାଇବେ କି? ସୁପାରିଶଗୁଡ଼ିକ ଯାଞ୍ଚହୀନ ଖସଡ଼ା ହେବ।"))return;
  const button=$("#suggest-knowledge");button.disabled=true;
  try{const result=await api(`/api/projects/${state.active.id}/knowledge/suggest`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source_segment_ids})});$("#knowledge-suggestions").innerHTML=result.suggestions.length?result.suggestions.map((item,index)=>`<button type="button" class="suggestion-pick" data-suggestion="${index}"><span>${escapeHtml(item.kind)}</span><p>${escapeHtml(item.content)}</p><small>◉ ${item.source_segment_ids.map(id=>formatTime(state.active.segments.find(segment=>segment.id===id)?.start_seconds||0)).join(", ")} · ଖସଡ଼ା ବାଛନ୍ତୁ</small></button>`).join(""):`<p class="knowledge-placeholder">ଏହି ଚୟନରୁ ସ୍ପଷ୍ଟ ଜ୍ଞାନ ଉପାଦାନ ମିଳିଲା ନାହିଁ।</p>`;$$('.suggestion-pick',$("#knowledge-suggestions")).forEach((pick,index)=>pick.addEventListener("click",()=>{const item=result.suggestions[index];$("#knowledge-kind").value=item.kind;$("#knowledge-content").value=item.content;$$('input[name="knowledge-source"]').forEach(input=>input.checked=item.source_segment_ids.includes(input.value));toast("ଖସଡ଼ା ବାଛାଗଲା। ଯାଞ୍ଚ କରି ଉପାଦାନ ଯୋଡ଼ନ୍ତୁ।");}));}catch(error){toast(error.message,true);}finally{button.disabled=false;}
}
async function generateDraft(){
  const knowledge_unit_ids=$$('input[name="draft-knowledge"]:checked').map(item=>item.value);if(!knowledge_unit_ids.length){toast("ଓଡ଼ିଆ ଖସଡ଼ା ପାଇଁ ଜ୍ଞାନ ଉପାଦାନ ବାଛନ୍ତୁ।",true);return;}
  if(!confirm("ଚୟିତ ଜ୍ଞାନ ଓ ଉତ୍ସ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟକୁ ଓଡ଼ିଆ ପ୍ରଥମ ଖସଡ଼ା ପାଇଁ Sarvam AI-କୁ ପଠାଇବେ କି? ଲେଖାକୁ ମାନବୀୟ ଯାଞ୍ଚ ନ କରି ପ୍ରକାଶନ କରିବେ ନାହିଁ।"))return;
  const button=$("#generate-draft");button.disabled=true;button.textContent="ଖସଡ଼ା ପ୍ରସ୍ତୁତ ହେଉଛି…";
  try{const chapterId=$("#draft-chapter-select").value;const result=await api(`/api/chapters/${chapterId}/draft`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({knowledge_unit_ids})});const host=$("#draft-results");host.innerHTML=result.suggestions.length?result.suggestions.map((item,index)=>`<form class="suggested-block" data-index="${index}"><textarea rows="5" required>${escapeHtml(item.text)}</textarea><small>ଉତ୍ସ ସମୟ: ${item.source_segment_ids.map(id=>formatTime(state.active.segments.find(segment=>segment.id===id)?.start_seconds||0)).join(", ")}</small><button class="button button-light" type="submit">ଯାଞ୍ଚ କରି ଅଧ୍ୟାୟରେ ଯୋଡ଼ନ୍ତୁ</button></form>`).join(""):`<p class="knowledge-placeholder">ଏହି ଜ୍ଞାନ ଉପାଦାନରୁ ଖସଡ଼ା ମିଳିଲା ନାହିଁ।</p>`;$$('.suggested-block',host).forEach((form,index)=>form.addEventListener("submit",async event=>{event.preventDefault();const suggestion=result.suggestions[index];const submit=$("button",form);submit.disabled=true;try{await api(`/api/chapters/${chapterId}/blocks`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:$("textarea",form).value,source_segment_ids:suggestion.source_segment_ids})});state.active=await api(`/api/projects/${state.active.id}`);renderEditor();toast("ଯାଞ୍ଚିତ ଖସଡ଼ା ଉତ୍ସ ସହ ଅଧ୍ୟାୟରେ ସଞ୍ଚିତ ହୋଇଛି।");}catch(error){submit.disabled=false;toast(error.message,true);}}));}catch(error){toast(error.message,true);}finally{button.disabled=false;button.textContent="ଓଡ଼ିଆ ଖସଡ଼ା ସୁପାରିଶ କରନ୍ତୁ";}
}
async function startTranscription() {
  if(!confirm("ଏହି ରେକର୍ଡିଂକୁ Odia transcription ପାଇଁ Sarvam AI API-କୁ ପଠାଇବେ କି? API usage ଶୁଳ୍କ ଲାଗିପାରେ।"))return;
  try{await api(`/api/projects/${state.active.id}/make-book`,{method:"POST"});state.active=await api(`/api/projects/${state.active.id}`);renderEditor();watchProject(state.active.id);toast("ଟ୍ରାନ୍ସକ୍ରିପ୍ସନ୍ ଆରମ୍ଭ ହୋଇଛି।");}catch(error){toast(error.message,true);}
}
async function verifyProject() {
  try{const result=await api(`/api/projects/${state.active.id}/verification`);toast(`${result.knowledge_units_represented_by_cited_source} / ${result.knowledge_units} ଜ୍ଞାନ ଉପାଦାନ ଅଧ୍ୟାୟ ଉତ୍ସ ସହ ଯୋଡ଼ା। ${result.publish_ready?"ରପ୍ତାନି ପାଇଁ ଉତ୍ସ ଲିଙ୍କ୍ ଅଛି।":"ଅଧିକ ଯାଞ୍ଚ ଦରକାର।"}`);}catch(error){toast(error.message,true);}
}
async function download(format) { if(!state.active)return;try{const response=await fetch(`/api/projects/${state.active.id}/export/${format}`);if(!response.ok){const body=await response.json();throw new Error(body.detail||"ରପ୍ତାନି ବିଫଳ।");}const blob=await response.blob();const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;link.download=`${state.active.title}.${format}`;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);}catch(error){toast(error.message,true);} }
function openNewDialog(){dialog.showModal();setTimeout(()=>$("#project-title").focus(),60);}
$("#new-book").addEventListener("click",openNewDialog);$("#empty-new").addEventListener("click",openNewDialog);$$("[data-close]").forEach(button=>button.addEventListener("click",()=>dialog.close()));$("#new-project-form").addEventListener("submit",createProject);
function recordingIsValid(file){
  if(!file){toast('ଅଡିଓ କିମ୍ବା MP4 / MPEG ଭିଡିଓ ବାଛନ୍ତୁ।',true);return false;}
  if(!/\.(mp3|wav|m4a|mp4|mpeg|mpg|ogg|opus|webm)$/i.test(file.name)){toast('Choose an MP4, MPEG/MPG video or MP3, WAV, M4A, OGG, OPUS, or WebM recording.',true);return false;}
  const limit=state.health?.max_upload_mb||2048;
  if(file.size>limit*1024*1024){toast(`This recording exceeds the ${limit} MB file limit. Your original stays on your device.`,true);return false;}
  return true;
}
$("#audio-file").addEventListener("change",event=>{const file=event.target.files[0];if(recordingIsValid(file))$("#file-label").textContent=file.name;else{event.target.value='';$("#file-label").textContent='ଅଡିଓ କିମ୍ବା MP4 / MPEG ଭିଡିଓ ବାଛନ୍ତୁ';}});
const dropZone=$(".upload-drop");["dragenter","dragover"].forEach(name=>dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.add("dragging");}));["dragleave","drop"].forEach(name=>dropZone.addEventListener(name,event=>{event.preventDefault();dropZone.classList.remove("dragging");if(name==="drop"&&event.dataTransfer.files.length){$("#audio-file").files=event.dataTransfer.files;$("#audio-file").dispatchEvent(new Event("change"));}}));
$("#back-library").addEventListener("click",()=>{showView("library");refreshProjects();});$("#toggle-manual").addEventListener("click",()=>$("#segment-form").classList.toggle("hidden"));$("#segment-form").addEventListener("submit",saveSegments);$("#chapter-form").addEventListener("submit",saveChapter);$("#transcribe-button").addEventListener("click",startTranscription);$("#verify-project").addEventListener("click",verifyProject);
$("#knowledge-form").addEventListener("submit",saveKnowledge);
$("#suggest-knowledge").addEventListener("click",suggestKnowledge);$("#generate-draft").addEventListener("click",generateDraft);
$("#audio-toggle").addEventListener("click",()=>audio.paused?audio.play().catch(error=>toast("Audio is preparing. Please wait a moment, then play again.",true)):audio.pause());audio.addEventListener("play",()=>$("#audio-toggle").textContent="Ⅱ");audio.addEventListener("pause",()=>$("#audio-toggle").textContent="▶");
$("#retry-project").addEventListener("click",async()=>{if(state.active?.status==="uploading"){openNewDialog();toast("Select the same original file to resume its saved upload.");return;}try{if(state.active.status==="uploaded"){await api(`/api/projects/${state.active.id}/prepare`,{method:"POST"});}else{await api(`/api/projects/${state.active.id}/retry`,{method:"POST"});}watchProject(state.active.id);state.active=await api(`/api/projects/${state.active.id}`);renderEditor();toast("ପ୍ରକ୍ରିୟା ପୁଣି ଆରମ୍ଭ ହୋଇଛି।");}catch(error){toast(error.message,true);}});
$("#delete-project").addEventListener("click",async()=>{if(!state.active||!confirm(`“${state.active.title}” ଏବଂ ଏହାର ରେକର୍ଡିଂ, ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ, ଓ ପ୍ରକାଶିତ କାମ ସ୍ଥାୟୀ ଭାବେ ବିଲୋପ ହେବ। ଏହା ପୁଣି ଫେରାଇ ହେବ ନାହିଁ। ଜାରି ରଖିବେ କି?`))return;try{await api(`/api/projects/${state.active.id}`,{method:"DELETE"});state.active=null;showView("library");await refreshProjects();toast("ପୁସ୍ତକ ଏବଂ ଏହାର ସ୍ଥାନୀୟ ଫାଇଲ୍ ବିଲୋପ ହୋଇଛି।");}catch(error){toast(error.message,true);}});
$("#print-book").addEventListener("click",async()=>{if(!state.active)return;try{const response=await fetch(`/api/projects/${state.active.id}/print`);if(!response.ok){const body=await response.json();throw new Error(body.detail||"ପ୍ରିଣ୍ଟ ପୃଷ୍ଠା ଖୋଲିହେଲା ନାହିଁ।");}const page=await response.text();const blob=URL.createObjectURL(new Blob([page],{type:"text/html"}));const tab=window.open(blob,"_blank");if(!tab)throw new Error("ପ୍ରିଣ୍ଟ ପୃଷ୍ଠା ପାଇଁ pop-up ଅନୁମତି ଦିଅନ୍ତୁ।");tab.opener=null;setTimeout(()=>URL.revokeObjectURL(blob),60000);}catch(error){toast(error.message,true);}});$$('[data-export]').forEach(button=>button.addEventListener("click",()=>download(button.dataset.export)));
const date=new Intl.DateTimeFormat("or-IN",{weekday:"long",month:"long",day:"numeric"}).format(new Date());$("#today-line").textContent=date;
function refreshHealth(){return api("/api/health").then(info=>{state.health=info;$("#service-status").textContent=info.ffmpeg_available&&info.ffprobe_available?"ପ୍ରସ୍ତୁତ":"FFmpeg ଦରକାର";if(state.active)renderEditor();return info;});}
refreshHealth().catch(()=>$("#service-status").textContent="API ସଂଯୋଗ ନାହିଁ");
refreshProjects().catch(()=>toast("API ସଂଯୋଗ ହେଲା ନାହିଁ। ଗାଇଡ୍‌ରେ ଥିବା କମାଣ୍ଡ୍‌ରେ ଆପ୍ ଚଲାନ୍ତୁ।",true));
