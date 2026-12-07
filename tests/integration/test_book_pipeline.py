from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Project,ProjectPreferences,TranscriptSegment,Chapter,EditorialVersion
import app.main as main
from app import book_pipeline as book
from app.services.editorial_ai import EditorialAIError


def test_omitted_or_reordered_sources_retain_original_words(monkeypatch):
    sources=[{'id':'first','text':'ମୂଳ ପାଠ ଏକ।'},{'id':'second','text':'ମୂଳ ପାଠ ଦୁଇ।'}]
    monkeypatch.setattr(book,'_chat_json',lambda *args,**kwargs:{'title':'ପାଠ','paragraphs':[{'text':'ମୂଳ ପାଠ ଏକ।','source_segment_ids':['first']}]})
    result=book.draft_section(sources,0,'clear')
    assert [row['text'] for row in result['paragraphs']]==[row['text'] for row in sources]
    assert result['original_passages_retained']==2
    monkeypatch.setattr(book,'_chat_json',lambda *args,**kwargs:{'title':'ପାଠ','paragraphs':[{'text':'Unsupported','source_segment_ids':['invented']}]})
    with pytest.raises(EditorialAIError):book.draft_section(sources,0,'clear')


def test_failed_manuscript_batch_resumes_without_regenerating_completed_chapters(monkeypatch):
    with TestClient(main.app) as client:
        monkeypatch.setattr(settings,'sarvam_api_key','test-only-provider-key')
        monkeypatch.setattr(book,'refresh_provider_settings',lambda:None)
        with SessionLocal() as db:
            project=Project(title='ପରୀକ୍ଷା ପୁସ୍ତକ',original_filename='fixture.wav',original_path=str(settings.upload_dir/'fixture.wav'),file_size=10,duration_seconds=2,chunks=[{'chunk_id':1}],status='transcript_review',stage='transcript_ready')
            db.add(project);db.flush();pid=project.id
            db.add(ProjectPreferences(project_id=pid,rights_confirmed=True,local_only=False))
            for index in range(2):db.add(TranscriptSegment(project_id=pid,sequence=index+1,start_seconds=index,end_seconds=index+1,text='ଏହା ଏକ ମୂଳ ଶିକ୍ଷା। '*150))
            db.commit()
        calls=[];fail={'active':True}
        def model(system,user,**kwargs):
            import json
            sources=json.loads(user.split('Sources:\n',1)[1]);calls.append(sources[0]['id'])
            if len(calls)==2 and fail['active']:raise EditorialAIError('simulated provider interruption')
            return {'title':'ମୂଳ ଶିକ୍ଷା','paragraphs':[{'text':row['text'],'source_segment_ids':[row['id']]} for row in sources]}
        monkeypatch.setattr(book,'_chat_json',model)
        try:
            book.run_book_pipeline(pid)
            with SessionLocal() as db:
                project=db.get(Project,pid);assert project.stage=='book_failed'
                assert len(project.chapters)==1
                first_id=project.chapters[0].id
            fail['active']=False;book.run_book_pipeline(pid)
            with SessionLocal() as db:
                project=db.get(Project,pid);assert project.status=='book_ready' and len(project.chapters)==2,project.error_message
                assert project.chapters[0].id==first_id
                assert len(db.scalars(select(EditorialVersion).where(EditorialVersion.project_id==pid,EditorialVersion.kind=='book_batch')).all())==2
            assert len(calls)==3 and calls[1]==calls[2]
            for extension in ['epub','docx']:assert client.get('/api/projects/'+pid+'/export/'+extension).status_code==200
            assert client.get('/api/projects/'+pid+'/versions').json()==[]
            book.run_book_pipeline(pid);assert len(calls)==3
        finally:assert client.delete('/api/projects/'+pid).status_code==204
