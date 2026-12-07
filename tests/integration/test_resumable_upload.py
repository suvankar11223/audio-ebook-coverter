import hashlib
import io
from pathlib import Path
from types import SimpleNamespace
import wave

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import StorageAsset
import app.main as main
import app.uploads as uploads
from app.services import cloud_storage


def sample():
    output=io.BytesIO()
    with wave.open(output,'wb') as recording:
        recording.setnchannels(1);recording.setsampwidth(2);recording.setframerate(16000);recording.writeframes(b'\0\0'*32000)
    return output.getvalue()


def put(client,upload,index,part):
    return client.put(f'/api/uploads/{upload}/parts/{index}',content=part,headers={'X-Part-SHA256':hashlib.sha256(part).hexdigest(),'Content-Type':'application/octet-stream'})


def test_upload_resumes_across_clients_and_rejects_corrupted_or_missing_parts(monkeypatch):
    content=sample();payload={'filename':'recording.wav','byte_count':len(content),'fingerprint':hashlib.sha256(content).hexdigest(),'rights_confirmed':True,'local_only':True}
    monkeypatch.setattr(settings,'storage_part_bytes',16000)
    with TestClient(main.app) as first:
        missing=first.post('/api/uploads',json={**payload,'rights_confirmed':False});assert missing.status_code==422
        start=first.post('/api/uploads',json=payload);assert start.status_code==201
        session=start.json();uid=session['upload_id'];pid=session['project_id']
        assert put(first,uid,0,content[:16000]).status_code==200
        assert put(first,uid,0,content[:16000]).json()['next_part']==1
        assert put(first,uid,2,content[32000:48000]).status_code==409
        assert put(first,uid,0,b'x'*16000).status_code==409
        assert first.post(f'/api/uploads/{uid}/complete').status_code==409
        assert first.post('/api/projects/'+pid+'/prepare').status_code==409
    with TestClient(main.app) as resumed:
        again=resumed.post('/api/uploads',json=payload).json()
        assert again['upload_id']==uid and again['next_part']==1
        for index in range(1,(len(content)+15999)//16000):assert put(resumed,uid,index,content[index*16000:(index+1)*16000]).status_code==200
        assert resumed.post(f'/api/uploads/{uid}/complete').status_code==202
        project=resumed.get('/api/projects/'+pid).json();assert project['stage']=='audio_ready'
        assert resumed.get('/api/projects/'+pid+'/audio').content==content
        assert resumed.post('/api/uploads',json=payload).json()['status']=='ready'
        assert resumed.delete('/api/projects/'+pid).status_code==204


def test_private_cloud_parts_rebuild_after_local_cache_loss(monkeypatch):
    content=sample();objects={};downloads=[]
    class Bucket:
        def upload(self,key,body,options):objects[key]=body
        def download(self,key):downloads.append(key);return objects[key]
        def remove(self,keys):
            for key in keys:objects.pop(key,None)
    fake=SimpleNamespace(storage=SimpleNamespace(from_=lambda bucket:Bucket()),options=SimpleNamespace(httpx_client=SimpleNamespace(close=lambda:None)))
    with TestClient(main.app) as owner:
        monkeypatch.setattr(settings,'data_backend','supabase')
        monkeypatch.setattr(settings,'storage_part_bytes',16000)
        monkeypatch.setattr(uploads,'service_client',lambda:fake)
        monkeypatch.setattr(cloud_storage,'service_client',lambda:fake)
        owner.get('/api/workspace')
        session=owner.post('/api/uploads',json={'filename':'recording.wav','byte_count':len(content),'fingerprint':hashlib.sha256(content).hexdigest(),'rights_confirmed':True}).json()
        uid,pid=session['upload_id'],session['project_id']
        other=TestClient(main.app)
        try:
            other.get('/api/workspace')
            assert other.get('/api/uploads/'+uid).status_code==404
            assert put(other,uid,0,content[:16000]).status_code==404
            for index in range((len(content)+15999)//16000):assert put(owner,uid,index,content[index*16000:(index+1)*16000]).status_code==200
            for path in (settings.working_dir/pid/'incoming'/uid).glob('*.part'):path.unlink()
            with SessionLocal() as db:
                project=db.get(main.Project,pid);project.original_path='Z:\\old-runtime\\original.wav';db.commit()
            assert owner.post('/api/uploads/'+uid+'/complete').status_code==202
            main._run_finalize_upload(pid)
            assert owner.get('/api/projects/'+pid).json()['stage']=='audio_ready'
            assert len(downloads)==5
            with SessionLocal() as db:
                asset=db.scalar(select(StorageAsset).where(StorageAsset.project_id==pid,StorageAsset.kind=='original'))
                assert asset.manifest['sha256']==hashlib.sha256(content).hexdigest()
                assert settings.upload_dir.resolve() in Path(db.get(main.Project,pid).original_path).resolve().parents
            assert owner.delete('/api/projects/'+pid).status_code==204
        finally:other.close()


def test_cloud_quota_is_checked_before_any_recording_bytes_are_sent(monkeypatch):
    with TestClient(main.app) as client:
        monkeypatch.setattr(settings,'data_backend','supabase')
        monkeypatch.setattr(settings,'max_stored_bytes',0)
        client.get('/api/workspace')
        response=client.post('/api/uploads',json={'filename':'large.MPEG','byte_count':600*1024*1024,'fingerprint':'a'*64,'rights_confirmed':True})
        assert response.status_code==507 and 'available' in response.json()['detail']
