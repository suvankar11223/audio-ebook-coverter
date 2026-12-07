/* Read at most small slices into memory; never buffer an entire recording. */
async function recordingHash(blob){
  const digest=await crypto.subtle.digest('SHA-256',await blob.arrayBuffer());
  return [...new Uint8Array(digest)].map(byte=>byte.toString(16).padStart(2,'0')).join('');
}
async function uploadRequest(path,options){
  let last;
  for(let attempt=0;attempt<3;attempt++){
    try{return await api(path,options);}
    catch(error){last=error;if(error.status&&error.status<500)throw error;if(attempt<2)await new Promise(resolve=>setTimeout(resolve,500*2**attempt));}
  }
  throw last;
}
async function uploadRecording(file,form,onProgress){
  const sliceBytes=6*1024*1024;
  const first=await recordingHash(file.slice(0,sliceBytes));
  const last=await recordingHash(file.slice(Math.max(0,file.size-sliceBytes)));
  const fingerprint=await recordingHash(new Blob([JSON.stringify([file.name,file.size,file.lastModified,first,last])]));
  const payload={filename:file.name,byte_count:file.size,fingerprint,title:String(form.get('title')||''),rights_confirmed:form.has('rights_confirmed'),local_only:form.has('local_only'),category:String(form.get('category')||'lecture'),style:String(form.get('style')||'clear'),template:String(form.get('template')||'classic')};
  let session=await uploadRequest('/api/uploads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  try{localStorage.setItem('katharu-pending-upload',JSON.stringify({filename:file.name,upload_id:session.upload_id}));}catch{}
  if(session.next_part)onProgress(Math.floor(session.received_bytes*100/file.size),true);
  if(session.confirmed_parts){
    for(let index=0;index<session.next_part;index++){
      const checksum=await recordingHash(file.slice(index*session.part_bytes,Math.min(file.size,(index+1)*session.part_bytes)));
      if(checksum!==session.confirmed_parts[index])throw new Error('This file differs from the saved recording. Select the same original file to resume. Saved data has been kept.');
    }
  }
  while(session.status==='receiving'&&session.received_bytes<file.size){
    const index=session.next_part;
    const part=file.slice(index*session.part_bytes,Math.min(file.size,(index+1)*session.part_bytes));
    const checksum=await recordingHash(part);
    try{
      session=await uploadRequest(`/api/uploads/${session.upload_id}/parts/${index}`,{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-Part-SHA256':checksum},body:part});
    }catch(error){
      // A response can be lost after the server committed the part. Query before resending.
      const saved=await api(`/api/uploads/${session.upload_id}`).catch(()=>null);
      if(saved&&saved.next_part>index)session=saved;else throw error;
    }
    onProgress(Math.floor(session.received_bytes*100/file.size),false);
  }
  let project;
  if(session.status==='ready')project=await api(`/api/projects/${session.project_id}`);
  else{
    const result=await uploadRequest(`/api/uploads/${session.upload_id}/complete`,{method:'POST'});
    project=await api(`/api/projects/${result.id}`);
  }
  try{localStorage.removeItem('katharu-pending-upload');}catch{}
  return project;
}
