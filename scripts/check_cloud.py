"""Opt-in smoke on the dedicated development project; deletes only its own fixtures.

Never run against a customer deployment. No email or AI provider calls are made.
Credentials are read from .env and are never printed.
"""
import io
import os
from pathlib import Path
import secrets
import sys
import tempfile
import wave
from uuid import uuid4
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    if os.environ.get('ALLOW_CLOUD_SMOKE')!='dedicated-development-project':
        raise SystemExit('Opt in with ALLOW_CLOUD_SMOKE=dedicated-development-project; never use customer data.')
    from app.config import settings
    if settings.data_backend!='supabase' or settings.app_env not in {'development','test'}:
        raise SystemExit('Requires cloud development configuration.')
    from supabase import create_client
    from fastapi.testclient import TestClient
    from sqlalchemy import select,delete
    from app.database import SessionLocal,engine
    from app.models import Project,ProcessingJob,StorageAsset
    from app.main import app,_run_preprocessing
    from app.services.cloud_storage import service_client,delete_project_objects
    from app.jobs import claim
    admin=service_client();users=[];project_ids=[];clients=[]
    client=TestClient(app)  # Do not start the shared worker while exercising isolated fixtures.
    try:
        for index in range(2):
            email=f'cloud-smoke-{uuid4().hex}@example.invalid';password=secrets.token_urlsafe(30)
            created=admin.auth.admin.create_user({'email':email,'password':password,'email_confirm':True})
            users.append(created.user.id)
            user=create_client(settings.supabase_url,settings.supabase_publishable_key)
            session=user.auth.sign_in_with_password({'email':email,'password':password})
            clients.append((user,{'Authorization':'Bearer '+session.session.access_token}))
        owner,outsider=clients[0][1],clients[1][1]
        def check(response,status=200):
            if response.status_code!=status:raise RuntimeError(f'Cloud smoke expected HTTP {status}, got {response.status_code}: {response.request.url.path}')
            return response.json() if response.content and 'json' in response.headers.get('content-type','') else response
        assert client.get('/api/projects').status_code==401
        recording=io.BytesIO()
        with wave.open(recording,'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(16000);audio.writeframes(b'\0\0'*32000)
        project=check(client.post('/api/projects/upload',headers=owner,data={'title':'Cloud smoke fixture','rights_confirmed':'true','local_only':'true'},files={'file':('sample.wav',recording.getvalue(),'audio/wav')}),201)
        pid=project['id'];project_ids.append(pid);base='/api/projects/'+pid
        assert client.get(base,headers=outsider).status_code==404
        assert client.delete(base,headers=outsider).status_code==404
        assert clients[1][0].table('projects').select('id').eq('id',pid).execute().data==[]
        assert len(clients[0][0].table('projects').select('id').eq('id',pid).execute().data)==1
        # Loss of local originals must be repaired from the private part manifest.
        with SessionLocal() as db:
            row=db.get(Project,pid);Path(row.original_path).unlink()
        audio=check(client.get(base+'/audio',headers=owner));assert audio.content==recording.getvalue()
        link=check(client.get(base+'/audio-link',headers=owner))
        assert check(client.get(link['url'])).content==recording.getvalue()
        assert client.get(link['url']+'tampered').status_code==401
        check(client.post(base+'/prepare',headers=owner),202)
        job=claim()
        if not job or job['project_id']!=pid:raise RuntimeError('Another active job exists; use an isolated development project.')
        _run_preprocessing(pid)
        prepared=check(client.get(base,headers=owner));assert prepared['stage']=='audio_ready'
        with SessionLocal() as db:
            row=db.get(ProcessingJob,job['id']);row.status='completed';row.lease_until=None;db.commit()
        project=check(client.post(base+'/segments',headers=owner,json={'segments':[{'start_seconds':0,'end_seconds':2,'text':'ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।'}]}),201)
        source=project['segments'][0]['id']
        chapter=check(client.post(base+'/chapters',headers=owner,json={'title':'ଧୈର୍ଯ୍ୟ'}),201)
        check(client.post(base+'/knowledge',headers=owner,json={'kind':'teaching','content':'ଧୈର୍ଯ୍ୟ','source_segment_ids':[source]}),201)
        block=check(client.post('/api/chapters/'+chapter['id']+'/blocks',headers=owner,json={'text':'ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।','source_segment_ids':[source]}),201)
        assert client.patch('/api/blocks/'+block['id'],headers=outsider,json={'text':'Intrusion','source_segment_ids':[source]}).status_code==404
        for extension in ['epub','docx']:
            first=check(client.get(base+'/export/'+extension,headers=owner))
            with ZipFile(io.BytesIO(first.content)) as archive:assert archive.testzip() is None
            # Discard all export cache files; the next request must restore the stored artifact.
            for cached in (settings.working_dir/pid).glob('export-*'):cached.unlink()
            again=check(client.get(base+'/export/'+extension,headers=owner));assert again.content==first.content
            assert client.get(base+'/export/'+extension,headers=outsider).status_code==404
        with SessionLocal() as db:
            asset=db.scalar(select(StorageAsset).where(StorageAsset.project_id==pid,StorageAsset.kind=='original'))
            bucket,key=asset.manifest['bucket'],asset.manifest['parts'][0]['key']
        try:clients[1][0].storage.from_(bucket).download(key)
        except Exception:pass
        else:raise RuntimeError('Other user could read a private recording object')
        assert clients[0][0].storage.from_(bucket).download(key)==recording.getvalue()
        check(client.delete(base,headers=owner),204);project_ids.remove(pid)
        print('PASS: real Auth, two-user API/Data API/storage isolation, private audio, FFmpeg, durable jobs, cold-cache EPUB/DOCX restore, fixture deletion; no AI calls.')
    finally:
        for pid in project_ids:
            delete_project_objects(pid)
            with SessionLocal() as db:
                project=db.get(Project,pid)
                if project:project.status='failed'
                db.execute(delete(ProcessingJob).where(ProcessingJob.project_id==pid));db.commit()
            # Use owner API to remove all dependent editorial rows safely.
            client.delete('/api/projects/'+pid,headers=clients[0][1])
        for user,_ in clients:
            try:user.auth.sign_out()
            except Exception:pass
        for uid in users:admin.auth.admin.delete_user(uid)
        client.close();engine.dispose()


if __name__=='__main__':main()
