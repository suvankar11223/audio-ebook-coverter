"""Sequential, idempotent recording parts; a browser can resume the same file.

Private object manifests double as durable upload sessions. Incoming bytes never
need one giant request, and final assembly runs in the persistent worker.
"""
import hashlib
import logging
from pathlib import Path
import re
import shutil
from uuid import uuid4

from fastapi import APIRouter,Depends,HTTPException,Request,BackgroundTasks
from pydantic import BaseModel,Field
from sqlalchemy import select,func,text
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.database import SessionLocal,get_db
from app.media_formats import SUPPORTED_RECORDINGS
from app.models import Project,ProjectPreferences,StorageAsset
from app.services.cloud_storage import service_client

router=APIRouter()
logger=logging.getLogger(__name__)


class UploadStart(BaseModel):
    filename:str=Field(min_length=1,max_length=255)
    byte_count:int=Field(gt=0)
    fingerprint:str=Field(pattern=r'^[a-f0-9]{64}$')
    title:str=Field(default='',max_length=240)
    rights_confirmed:bool=False
    local_only:bool=False
    category:str=Field(default='lecture',max_length=60)
    style:str=Field(default='clear',max_length=60)
    template:str=Field(default='classic',max_length=60)


def upload_view(asset):
    manifest=asset.manifest
    return {'upload_id':asset.id,'project_id':asset.project_id,'status':manifest['status'],
            'part_bytes':manifest['part_bytes'],'next_part':len(manifest['parts']),
            'received_bytes':sum(part['bytes'] for part in manifest['parts']),
            'confirmed_parts':[part['sha256'] for part in manifest['parts']],
            'byte_count':manifest['bytes'],'filename':manifest['filename']}


def owned_upload(db,upload_id):
    asset=db.get(StorageAsset,upload_id)
    if not asset or asset.kind!='original' or not asset.manifest.get('fingerprint'):
        raise HTTPException(404,'Recording upload not found.')
    project=db.scalar(select(Project).where(Project.id==asset.project_id))
    if not project:raise HTTPException(404,'Recording upload not found.')
    return asset,project


@router.post('/api/uploads',status_code=201)
def start_upload(payload:UploadStart,db=Depends(get_db)):
    if not payload.rights_confirmed:raise HTTPException(422,'Confirm permission to process this recording.')
    suffix=Path(payload.filename).suffix.lower()
    if suffix not in SUPPORTED_RECORDINGS:raise HTTPException(415,'Choose a supported audio, MP4, MPEG or MPG recording.')
    if payload.byte_count>settings.max_upload_mb*1024*1024:
        raise HTTPException(413,f'This recording exceeds the configured {settings.max_upload_mb} MB file limit. The file on your device is unchanged.')
    owner=db.info['actor_id']
    with SessionLocal() as internal:
        if internal.bind.dialect.name=='postgresql':internal.execute(text('SELECT pg_advisory_xact_lock(982401)'))
        existing=internal.scalar(select(StorageAsset).join(Project).where(Project.user_id==owner,StorageAsset.kind=='original',StorageAsset.manifest['fingerprint'].as_string()==payload.fingerprint))
        if existing:return upload_view(existing)
        if settings.data_backend=='supabase':
            used=internal.scalar(select(func.coalesce(func.sum(StorageAsset.byte_count),0)))
            if used+payload.byte_count>settings.max_stored_bytes:
                available=max(0,(settings.max_stored_bytes-used)//(1024*1024))
                raise HTTPException(507,f'Private cloud storage has about {available} MB available. This recording stays on your device. Free space before retrying; no paid upgrade is automatic.')
        else:
            settings.data_dir.mkdir(parents=True,exist_ok=True)
            if shutil.disk_usage(settings.data_dir).free<payload.byte_count*2+100*1024*1024:
                raise HTTPException(507,'This computer needs more free disk space for the recording and its processing cache.')
        pid=str(uuid4());filename=re.sub(r'[^\w.()-]+','_',Path(payload.filename).name,flags=re.UNICODE)[:180]
        destination=settings.upload_dir/pid/('original'+suffix)
        project=Project(id=pid,user_id=owner,title=payload.title.strip() or Path(filename).stem,category=payload.category,style=payload.style,template=payload.template,original_filename=filename,original_path=str(destination),file_size=payload.byte_count,status='uploading',stage='receiving_recording',stage_message='Saving your recording. Interrupted uploads can resume from the last saved part.')
        internal.add(project);internal.flush()
        internal.add(ProjectPreferences(project_id=pid,rights_confirmed=True,local_only=payload.local_only))
        asset=StorageAsset(project_id=pid,kind='original',byte_count=payload.byte_count,manifest={'version':2,'status':'receiving','bucket':'recordings','bytes':payload.byte_count,'filename':filename,'sha256':None,'fingerprint':payload.fingerprint,'part_bytes':min(settings.storage_part_bytes,6*1024*1024),'parts':[]})
        internal.add(asset);internal.commit();return upload_view(asset)


@router.get('/api/uploads/{upload_id}')
def get_upload(upload_id:str,db=Depends(get_db)):
    asset,_=owned_upload(db,upload_id)
    return upload_view(asset)


def save_part(upload_id,index,content,checksum):
    with SessionLocal() as internal:
        asset=internal.get(StorageAsset,upload_id);manifest=dict(asset.manifest)
        project=internal.get(Project,asset.project_id)
        expected=min(manifest['part_bytes'],manifest['bytes']-index*manifest['part_bytes'])
        if len(content)!=expected:raise HTTPException(422,'This upload part has an unexpected size; select the same original file to resume.')
        parts=list(manifest['parts'])
        if index<len(parts):
            if parts[index]['sha256']!=checksum:raise HTTPException(409,'This file differs from the saved recording. Select the original file to resume.')
            return upload_view(asset)
        if manifest['status']!='receiving' or index!=len(parts):raise HTTPException(409,'Refresh upload progress before sending the next part.')
        owner=project.user_id;pid=project.id;bucket=manifest['bucket']
    key=f'{owner}/{pid}/intake/{upload_id}/{index:06d}-{checksum}'
    client=None
    try:
        if settings.data_backend=='supabase':
            client=service_client()
            client.storage.from_(bucket).upload(key,content,{'content-type':'application/octet-stream','upsert':'true'})
        cache=settings.working_dir/pid/'incoming'/upload_id/f'{index:06d}.part'
        cache.parent.mkdir(parents=True,exist_ok=True)
        temporary=cache.with_suffix('.'+uuid4().hex+'.partial')
        try:temporary.write_bytes(content);temporary.replace(cache)
        finally:temporary.unlink(missing_ok=True)
        with SessionLocal() as internal:
            asset=internal.scalar(select(StorageAsset).where(StorageAsset.id==upload_id).with_for_update())
            if not asset:raise HTTPException(409,'This recording was removed during upload.')
            parts=list(asset.manifest['parts'])
            if index<len(parts):
                if parts[index]['sha256']!=checksum:raise HTTPException(409,'Another file changed this recording upload.')
                return upload_view(asset)
            if index!=len(parts):raise HTTPException(409,'Upload order changed; refresh progress and resume.')
            parts.append({'key':key,'bytes':len(content),'sha256':checksum})
            asset.manifest={**asset.manifest,'parts':parts}
            project=internal.get(Project,pid)
            percent=round(sum(part['bytes'] for part in parts)*100/asset.byte_count)
            project.stage_message=f'{percent}% — Saving your recording. You can resume if the connection drops.'
            internal.commit();return upload_view(asset)
    except HTTPException:
        if client:
            with SessionLocal() as internal:
                current=internal.get(StorageAsset,upload_id)
                retained=bool(current and any(part['key']==key for part in current.manifest['parts']))
            if not retained:
                try:client.storage.from_(bucket).remove([key])
                except Exception:logger.warning('Deferred upload cleanup needed upload=%s part=%s',upload_id,index)
        raise
    except Exception as error:
        logger.warning('Recording part save failed upload=%s part=%s error_type=%s',upload_id,index,type(error).__name__)
        raise HTTPException(503,'This part could not finish saving. Your confirmed progress is kept; retry the same recording.') from None
    finally:
        if client:client.options.httpx_client.close()


@router.put('/api/uploads/{upload_id}/parts/{index}')
async def receive_part(upload_id:str,index:int,request:Request,db=Depends(get_db)):
    asset,_=owned_upload(db,upload_id)
    limit=asset.manifest['part_bytes']
    if index<0 or index*limit>=asset.byte_count:raise HTTPException(422,'Invalid recording part number.')
    checksum=request.headers.get('x-part-sha256','')
    if not re.fullmatch('[a-f0-9]{64}',checksum):raise HTTPException(422,'A valid part checksum is required.')
    content=bytearray()
    async for piece in request.stream():
        if len(content)+len(piece)>limit:raise HTTPException(413,'This recording part is too large.')
        content.extend(piece)
    if hashlib.sha256(content).hexdigest()!=checksum:raise HTTPException(422,'Recording part checksum failed. Please retry.')
    return await run_in_threadpool(save_part,upload_id,index,bytes(content),checksum)


@router.post('/api/uploads/{upload_id}/complete',status_code=202)
def complete_upload(upload_id:str,background:BackgroundTasks,db=Depends(get_db)):
    asset,project=owned_upload(db,upload_id)
    if asset.manifest['status']=='ready':return {'id':project.id,'status':project.status}
    with SessionLocal() as internal:
        asset=internal.scalar(select(StorageAsset).where(StorageAsset.id==upload_id).with_for_update())
        if asset.manifest['status']=='ready':
            project=internal.get(Project,asset.project_id)
            return {'id':project.id,'status':project.status}
        if sum(part['bytes'] for part in asset.manifest['parts'])!=asset.byte_count:
            raise HTTPException(409,'Some recording parts are still missing. Resume the upload first.')
        asset.manifest={**asset.manifest,'status':'finalizing'}
        project=internal.get(Project,asset.project_id);project.status='processing';project.stage='finalizing_upload';project.stage_message='Your recording is saved. Checking it and preparing its audio…'
        internal.commit();pid=project.id
    from app.main import schedule_job
    schedule_job(pid,'finalize_upload',background)
    return {'id':pid,'status':'processing'}


def finalize_recording(project_id):
    client=None
    with SessionLocal() as internal:
        asset=internal.scalar(select(StorageAsset).where(StorageAsset.project_id==project_id,StorageAsset.kind=='original'))
        project=internal.get(Project,project_id);manifest=dict(asset.manifest);upload_id=asset.id
        if manifest['status']=='ready':return
        destination=settings.upload_dir/project_id/('original'+Path(project.original_filename).suffix.lower())
        destination.parent.mkdir(parents=True,exist_ok=True)
    temporary=destination.with_name(destination.name+'.'+uuid4().hex+'.partial')
    whole=hashlib.sha256();total=0
    try:
        with temporary.open('wb') as target:
            for index,part in enumerate(manifest['parts']):
                cache=settings.working_dir/project_id/'incoming'/upload_id/f'{index:06d}.part'
                content=cache.read_bytes() if cache.is_file() else None
                if content is None or hashlib.sha256(content).hexdigest()!=part['sha256']:
                    if settings.data_backend!='supabase':raise RuntimeError('A local upload part is missing. Select the original recording to resume.')
                    if client is None:client=service_client()
                    content=client.storage.from_(manifest['bucket']).download(part['key'])
                if len(content)!=part['bytes'] or hashlib.sha256(content).hexdigest()!=part['sha256']:raise RuntimeError('A recording part is damaged; the original remains on your device.')
                target.write(content);whole.update(content);total+=len(content)
        if total!=manifest['bytes']:raise RuntimeError('The recording is incomplete; resume the upload before processing.')
        temporary.replace(destination)
        with SessionLocal() as internal:
            asset=internal.get(StorageAsset,upload_id);asset.manifest={**asset.manifest,'status':'ready','sha256':whole.hexdigest()}
            project=internal.get(Project,project_id);project.original_path=str(destination);internal.commit()
        shutil.rmtree(settings.working_dir/project_id/'incoming'/upload_id,ignore_errors=True)
    finally:
        temporary.unlink(missing_ok=True)
        if client:client.options.httpx_client.close()
