from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.database import SessionLocal
from app.models import Project


def test_restart_preserves_checkpoints_and_marks_interrupted_stage():
    with TestClient(app):
        with SessionLocal() as db:
            project=Project(title="Interrupted",original_filename="fixture.wav",original_path="fixture.wav",file_size=10,status="processing",stage="transcribing",chunks=[{"chunk_id":1,"status":"transcribed","recognized_words":[{"text":"saved"}]}])
            db.add(project);db.commit();project_id=project.id
    with TestClient(app):
        with SessionLocal() as db:
            row=db.get(Project,project_id)
            assert row.status=="failed" and row.stage=="transcription_failed"
            assert row.chunks[0]["recognized_words"][0]["text"]=="saved"
            db.delete(row);db.commit()
