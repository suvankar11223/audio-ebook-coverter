import hashlib
from datetime import datetime,timedelta,timezone
from uuid import uuid4

import pytest
from sqlalchemy import select,delete

from app.config import settings
from app.database import Base,SessionLocal,engine
from app.models import Project,StorageAsset,ProcessingJob
from app.services import cloud_storage
from app import jobs


@pytest.fixture
def recording():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        row=Project(original_filename='sample.wav',original_path='sample.wav',file_size=1)
        db.add(row);db.commit();pid=row.id
    yield pid
    with SessionLocal() as db:
        for table in [StorageAsset,ProcessingJob]:db.execute(delete(table).where(table.project_id==pid))
        db.delete(db.get(Project,pid));db.commit()


def test_interrupted_parts_resume_and_restore_without_local_cache(monkeypatch,tmp_path,recording):
    objects={};calls=[]
    class Bucket:
        def upload(self,key,content,options):
            calls.append(key)
            if len(calls) in {2,3,4}:raise ConnectionError('interrupted upload')
            objects[key]=content
        def download(self,key):return objects[key]
    class Storage:
        def from_(self,bucket):return Bucket()
    class Client:storage=Storage()
    monkeypatch.setattr(cloud_storage,'service_client',lambda:Client())
    monkeypatch.setattr(cloud_storage.time,'sleep',lambda _:None)
    monkeypatch.setattr(settings,'storage_part_bytes',4)
    source=tmp_path/'source';source.write_bytes(b'original recording')
    with pytest.raises(ConnectionError):cloud_storage.persist_file(recording,str(uuid4()),'original',source,'recordings')
    with SessionLocal() as db:
        row=db.scalar(select(StorageAsset).where(StorageAsset.project_id==recording))
        assert row.manifest['status']=='uploading' and len(row.manifest['parts'])==1
    # Replay uses the same object prefix/owner; it does not re-upload acknowledged parts.
    owner=calls[0].split('/')[0]
    manifest=cloud_storage.persist_file(recording,owner,'original',source,'recordings')
    assert calls.count(calls[0])==1 and manifest['status']=='ready'
    source.unlink()
    cloud_storage.restore_file(manifest,source)
    assert source.read_bytes()==b'original recording'
    first=manifest['parts'][0];objects[first['key']]=b'corrupt'
    with pytest.raises(RuntimeError):cloud_storage.restore_file(manifest,tmp_path/'bad')
    assert not (tmp_path/'bad').exists()


def test_storage_budget_reserves_before_upload(monkeypatch,tmp_path,recording):
    monkeypatch.setattr(settings,'max_stored_bytes',0)
    source=tmp_path/'source';source.write_bytes(b'x')
    with pytest.raises(RuntimeError,match='budget'):cloud_storage.persist_file(recording,str(uuid4()),'original',source,'recordings')


def test_expired_worker_lease_is_reclaimed_and_recovery_limit_is_visible(recording):
    jid=jobs.enqueue(recording,'prepare')
    assert jobs.enqueue(recording,'prepare')==jid
    first=jobs.claim();assert first['id']==jid
    with SessionLocal() as db:
        row=db.get(ProcessingJob,jid);row.lease_until=datetime.now(timezone.utc)-timedelta(minutes=5);db.commit()
    second=jobs.claim();assert second['id']==jid and second['token']!=first['token']
    with SessionLocal() as db:
        row=db.get(ProcessingJob,jid);row.attempts=5;row.lease_until=datetime.now(timezone.utc)-timedelta(minutes=5);db.commit()
    assert jobs.claim() is None
    with SessionLocal() as db:
        assert db.get(ProcessingJob,jid).status=='failed'
        assert db.get(Project,recording).status=='failed'
