"""Private logical-part storage. A complete DB manifest commits only after all parts exist."""
import hashlib
import logging
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, func, text

from app.config import settings
from app.database import SessionLocal
from app.models import StorageAsset

logger=logging.getLogger(__name__)


def close_client(client):
    transport=getattr(getattr(client,'options',None),'httpx_client',None)
    if transport:transport.close()


def service_client():
    if not settings.supabase_secret_key:
        raise RuntimeError("The internal storage worker is not configured.")
    from supabase import create_client
    from supabase.lib.client_options import SyncClientOptions
    import httpx
    transport=httpx.Client(timeout=httpx.Timeout(120,connect=10,pool=10),http2=True,follow_redirects=True)
    options=SyncClientOptions(httpx_client=transport,persist_session=False,auto_refresh_token=False)
    return create_client(settings.supabase_url,settings.supabase_secret_key,options=options)


def persist_file(project_id:str,user_id:str,kind:str,path:Path,bucket:str):
    """Idempotent by project/kind/checksum; each object stays below the free-tier cap."""
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    with SessionLocal() as db:
        # Global serialized quota reservation: do not oversubscribe free project storage.
        if db.bind.dialect.name=='postgresql':db.execute(text("SELECT pg_advisory_xact_lock(982401)"))
        existing=db.scalar(select(StorageAsset).where(StorageAsset.project_id==project_id,StorageAsset.kind==kind))
        if existing:
            if existing.manifest.get('sha256')!=digest:raise RuntimeError('Stored checkpoint differs from the local output. Review before replacing it.')
            if existing.manifest.get('status','ready')=='ready':return existing.manifest
        size=path.stat().st_size
        used=db.scalar(select(func.coalesce(func.sum(StorageAsset.byte_count),0)))
        if not existing and used+size>settings.max_stored_bytes:raise RuntimeError('The configured free-storage budget is full. Remove unneeded recordings before retrying.')
        if not existing:
            existing=StorageAsset(project_id=project_id,kind=kind,manifest={'version':1,'status':'uploading','bucket':bucket,'bytes':size,'sha256':digest,'part_bytes':min(settings.storage_part_bytes,6*1024*1024),'parts':[]},byte_count=size)
            db.add(existing)
        db.commit()  # Durable quota reservation before any object is written.
        asset_id=existing.id;parts=list(existing.manifest['parts'])
        # Preserve already acknowledged legacy boundaries when resuming an older manifest.
        part_bytes=existing.manifest.get('part_bytes') or (parts[0]['bytes'] if parts else min(settings.storage_part_bytes,6*1024*1024))
        existing.manifest={**existing.manifest,'part_bytes':part_bytes};db.commit()
    client=service_client();prefix=f'{user_id}/{project_id}/{kind}/{digest}'
    try:
        with path.open('rb') as stream:
            index=0
            while content:=stream.read(part_bytes):
                checksum=hashlib.sha256(content).hexdigest()
                if index<len(parts):
                    if parts[index]['sha256']!=checksum:raise RuntimeError('A saved upload part differs from the source file.')
                    index+=1;continue
                key=f'{prefix}/part-{index:05d}'
                for attempt in range(3):
                    try:
                        client.storage.from_(bucket).upload(key,content,{'content-type':'application/octet-stream','upsert':'true'})
                        break
                    except Exception as error:
                        import httpx
                        retryable=isinstance(error,(httpx.TransportError,ConnectionError)) or str(getattr(error,'status','')) in {'429','500','502','503','504'}
                        logger.warning('Storage upload failed project=%s kind=%s part=%s attempt=%s error_type=%s',project_id,kind,index,attempt+1,type(error).__name__)
                        if not retryable or attempt==2:raise
                        time.sleep(2**attempt)
                parts.append({'key':key,'bytes':len(content),'sha256':checksum})
                with SessionLocal() as checkpoint:
                    row=checkpoint.get(StorageAsset,asset_id);row.manifest={**row.manifest,'parts':list(parts)};checkpoint.commit()
                index+=1
        with SessionLocal() as checkpoint:
            row=checkpoint.get(StorageAsset,asset_id);row.manifest={**row.manifest,'status':'ready'};checkpoint.commit();return row.manifest
    finally:close_client(client)


def restore_file(manifest:dict,destination:Path):
    if manifest.get('status','ready')!='ready':raise RuntimeError('The recording upload is not complete yet.')
    destination.parent.mkdir(parents=True,exist_ok=True)
    temporary=destination.with_name(destination.name+'.'+uuid4().hex+'.partial')
    client=service_client();whole=hashlib.sha256();total=0
    try:
        with temporary.open('wb') as stream:
            for part in manifest['parts']:
                content=client.storage.from_(manifest['bucket']).download(part['key'])
                if len(content)!=part['bytes'] or hashlib.sha256(content).hexdigest()!=part['sha256']:raise RuntimeError('A stored recording part is incomplete or damaged.')
                stream.write(content);whole.update(content);total+=len(content)
        if whole.hexdigest()!=manifest['sha256'] or total!=manifest['bytes']:raise RuntimeError('Stored recording checksum does not match its manifest.')
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
        close_client(client)


def ensure_original(project):
    if settings.data_backend!='supabase':return Path(project.original_path)
    path=settings.upload_dir/project.id/('original'+Path(project.original_filename).suffix.lower())
    if path.is_file():return path
    with SessionLocal() as db:
        asset=db.scalar(select(StorageAsset).where(StorageAsset.project_id==project.id,StorageAsset.kind=='original'))
        if not asset:raise RuntimeError('The original recording has not finished saving.')
        restore_file(asset.manifest,path)
    return path


def delete_project_objects(project_id):
    with SessionLocal() as db:
        assets=db.scalars(select(StorageAsset).where(StorageAsset.project_id==project_id)).all()
        client=service_client()
        for asset in assets:
            keys=[part['key'] for part in asset.manifest['parts']]
            if keys:client.storage.from_(asset.manifest['bucket']).remove(keys)
        for asset in assets:db.delete(asset)
        db.commit()
        close_client(client)
