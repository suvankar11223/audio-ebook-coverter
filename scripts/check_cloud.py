"""Opt-in account-free cloud smoke against this local development server only.

Start Studio first. No Auth accounts, email, paid AI, or customer fixtures.
"""
import io
import hashlib
import os
from pathlib import Path
import sys
import time
import wave
from zipfile import ZipFile

import httpx

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    if os.environ.get('ALLOW_CLOUD_SMOKE')!='dedicated-development-project':
        raise SystemExit('Opt in with ALLOW_CLOUD_SMOKE=dedicated-development-project; never target customer data.')
    from app.config import settings
    if settings.data_backend!='supabase' or settings.app_env not in {'development','test'}:
        raise SystemExit('Requires dedicated cloud development configuration.')
    from sqlalchemy import select
    from app.database import SessionLocal,engine
    from app.models import Project,StorageAsset
    from app.private_workspace import verify,COOKIE
    owner=httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=60)
    other=httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=60)
    pid=None
    def check(response,status=200):
        if response.status_code!=status:raise RuntimeError(f'Cloud smoke expected HTTP {status}, got {response.status_code}: {response.request.url.path}')
        return response.json() if response.content and 'json' in response.headers.get('content-type','') else response
    try:
        assert check(owner.get('/api/workspace'))=={'cloud':True,'accounts_required':False}
        check(other.get('/api/workspace'))
        recording=io.BytesIO()
        with wave.open(recording,'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(16000);audio.writeframes(b'\0\0'*(16000*220))
        content=recording.getvalue()
        payload={'filename':'cloud-smoke.wav','byte_count':len(content),'fingerprint':hashlib.sha256(content).hexdigest(),'title':'Cloud smoke fixture','rights_confirmed':True,'local_only':True}
        session=check(owner.post('/api/uploads',json=payload),201)
        uid,pid=session['upload_id'],session['project_id'];base='/api/projects/'+pid
        for index,start in enumerate(range(0,len(content),session['part_bytes'])):
            part=content[start:start+session['part_bytes']]
            response=check(owner.put(f'/api/uploads/{uid}/parts/{index}',content=part,headers={'X-Part-SHA256':hashlib.sha256(part).hexdigest()}))
            assert response['next_part']==index+1
            if index==0:
                resumed=check(owner.post('/api/uploads',json=payload),201)
                assert resumed['upload_id']==uid and resumed['next_part']==1
                duplicate=check(owner.put(f'/api/uploads/{uid}/parts/0',content=part,headers={'X-Part-SHA256':hashlib.sha256(part).hexdigest()}))
                assert duplicate['next_part']==1
        # Final assembly must recover from private objects when the part cache is absent.
        for cached in (settings.working_dir/pid/'incoming'/uid).glob('*.part'):cached.unlink()
        check(owner.post('/api/uploads/'+uid+'/complete'),202)
        assert other.get(base).status_code==404 and other.delete(base).status_code==404
        with SessionLocal() as db:
            db.info['actor_id']=verify(other.cookies.get(COOKIE))
            assert db.get(Project,pid) is None  # Real PostgreSQL RLS, separate from API checks.
        for attempt in range(240):
            project=check(owner.get(base))
            if project['status']!='processing':break
            time.sleep(.5)
        assert project['stage']=='audio_ready','Persistent worker did not finish the fixture'
        with SessionLocal() as db:
            row=db.get(Project,pid);source=Path(row.original_path).resolve()
            assert settings.upload_dir.resolve() in source.parents
            source.unlink()
        assert check(owner.get(base+'/audio')).content==content
        assert other.get(base+'/audio').status_code==404
        project=check(owner.post(base+'/segments',json={'segments':[{'start_seconds':0,'end_seconds':2,'text':'ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।'}]}),201)
        source_id=project['segments'][0]['id']
        chapter=check(owner.post(base+'/chapters',json={'title':'ଧୈର୍ଯ୍ୟ'}),201)
        check(owner.post(base+'/knowledge',json={'kind':'teaching','content':'ଧୈର୍ଯ୍ୟ','source_segment_ids':[source_id]}),201)
        block=check(owner.post('/api/chapters/'+chapter['id']+'/blocks',json={'text':'ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।','source_segment_ids':[source_id]}),201)
        assert other.patch('/api/blocks/'+block['id'],json={'text':'Intrusion','source_segment_ids':[source_id]}).status_code==404
        for extension in ['epub','docx']:
            first=check(owner.get(base+'/export/'+extension))
            with ZipFile(io.BytesIO(first.content)) as archive:assert archive.testzip() is None
            for cached in (settings.working_dir/pid).glob('export-*'):cached.unlink()
            assert check(owner.get(base+'/export/'+extension)).content==first.content
            assert other.get(base+'/export/'+extension).status_code==404
        with SessionLocal() as db:
            asset=db.scalar(select(StorageAsset).where(StorageAsset.project_id==pid,StorageAsset.kind=='original'))
            bucket,key=asset.manifest['bucket'],asset.manifest['parts'][0]['key']
        public=httpx.get(settings.supabase_url+'/storage/v1/object/public/'+bucket+'/'+key,timeout=20)
        assert public.status_code!=200
        saved=check(owner.get('/api/workspace/recovery'))['token']
        assert other.post('/api/workspace/restore',json={'token':saved+'x'}).status_code==400
        check(other.post('/api/workspace/restore',json={'token':saved}))
        assert check(other.get(base))['id']==pid
        check(owner.delete(base),204);pid=None
        print('PASS: real multipart resume/idempotency, cold-cache upload assembly, no-login workspace isolation/RLS, private audio, worker, FFmpeg, cold-cache EPUB/DOCX, recovery-link transfer/tamper rejection, fixture deletion; no AI calls.')
    finally:
        if pid:
            result=owner.delete('/api/projects/'+pid)
            if result.status_code!=204:print('Fixture cleanup incomplete; remove the cloud smoke fixture from its original workspace after processing finishes.')
        owner.close();other.close();engine.dispose()


if __name__=='__main__':main()
