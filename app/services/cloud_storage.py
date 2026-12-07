"""Private logical-part storage. A complete DB manifest commits only after all parts exist."""
import hashlib
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, func, text

from app.config import settings
from app.database import SessionLocal
from app.models import StorageAsset


def service_client():
    if not settings.supabase_secret_key:
        raise RuntimeError("The internal storage worker is not configured.")
    from supabase import create_client
    return create_client(settings.supabase_url,settings.supabase_secret_key)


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
            existing=StorageAsset(project_id=project_id,kind=kind,manifest={'version':1,'status':'uploading','bucket':bucket,'bytes':size,'sha256':digest,'parts':[]},byte_count=size)
            db.add(existing)
        db.commit()  # Durable quota reservation before any object is written.
        asset_id=existing.id;parts=list(existing.manifest['parts'])
    client=service_client();prefix=f'{user_id}/{project_id}/{kind}/{digest}'
    with path.open('rb') as stream:
        index=0
        while content:=stream.read(min(settings.storage_part_bytes,40*1024*1024)):
            checksum=hashlib.sha256(content).hexdigest()
            if index<len(parts):
                if parts[index]['sha256']!=checksum:raise RuntimeError('A saved upload part differs from the source file.')
                index+=1;continue
            key=f'{prefix}/part-{index:05d}'
            client.storage.from_(bucket).upload(key,content,{'content-type':'application/octet-stream','upsert':'true'})
            parts.append({'key':key,'bytes':len(content),'sha256':checksum})
            with SessionLocal() as checkpoint:
                row=checkpoint.get(StorageAsset,asset_id);row.manifest={**row.manifest,'parts':list(parts)};checkpoint.commit()
            index+=1
    with SessionLocal() as checkpoint:
        row=checkpoint.get(StorageAsset,asset_id);row.manifest={**row.manifest,'status':'ready'};checkpoint.commit();return row.manifest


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
    finally:temporary.unlink(missing_ok=True)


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
            client.storage.from_(asset.manifest['bucket']).remove([part['key'] for part in asset.manifest['parts']])
        for asset in assets:db.delete(asset)
        db.commit()
