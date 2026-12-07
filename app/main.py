import html
import base64
import hashlib
import json
import mimetypes
import re
import shutil
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4
from urllib.parse import quote

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile, Request, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select, delete, inspect, text
from sqlalchemy.orm import Session, selectinload

from app.config import settings,refresh_provider_settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import Chapter, ContentBlock, KnowledgeUnit, Project, TranscriptSegment, EditorialVersion, ProjectPreferences
from app.schemas import BlockInput, ChapterInput, DraftSelection, KnowledgeInput, SegmentBatch, SegmentEdit, SourceSelection, ProjectSettings
from app.services.audio_processing import preprocess, browser_playback
from app.services.publishing import make_docx, make_epub
from app.services.transcription import sentence_segments, transcribe_chunks
from app.services.editorial_ai import EditorialAIError, draft_paragraphs, suggest_knowledge
from app.operations import router as operations_router
from app.services.cloud_storage import persist_file, ensure_original, delete_project_objects, restore_file
from app.models import StorageAsset, ProcessingJob
from app.private_workspace import Actor,current_actor,issue,verify,save_cookie
from app.media_formats import SUPPORTED_RECORDINGS
from app.uploads import router as uploads_router
from app.book_pipeline import router as book_router,run_book_pipeline


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.working_dir.mkdir(parents=True, exist_ok=True)
    if settings.data_backend == "local":
        Base.metadata.create_all(bind=engine)
        if "user_id" not in {column["name"] for column in inspect(engine).get_columns("projects")}:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE projects ADD COLUMN user_id VARCHAR(36) NOT NULL DEFAULT '00000000-0000-0000-0000-000000000001'"))
    if settings.data_backend == "local":
        with SessionLocal() as db:
            stuck = db.scalars(select(Project).where(Project.status == "processing")).all()
            for project in stuck:
                project.status = "failed"
                project.stage = "transcription_failed" if project.stage in {"transcribing", "transcription_queued"} else "audio_preprocessing_failed"
                project.stage_message = "ସର୍ଭର ପୁନରାରମ୍ଭ ହୋଇଛି। ସଞ୍ଚିତ ଅଂଶଗୁଡ଼ିକ ରଖାଯାଇଛି; ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।"
            db.commit()
    stop=threading.Event();worker=None
    if settings.data_backend == "supabase":
        from app.jobs import run_worker
        worker=threading.Thread(target=run_worker,args=(stop,),daemon=True);worker.start()
    try:yield
    finally:
        stop.set()
        if worker:worker.join(timeout=2)


app = FastAPI(title="କଥାରୁ ପୁସ୍ତକ API", version="0.2.0", lifespan=lifespan, docs_url=None if settings.app_env == "production" else "/docs", redoc_url=None if settings.app_env == "production" else "/redoc", openapi_url=None if settings.app_env == "production" else "/openapi.json")
app.include_router(operations_router)
app.include_router(uploads_router)
app.include_router(book_router)
origins = [origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def production_gate(request: Request, call_next):
    public_paths = {"/health/live", "/health/ready", "/health/dependencies", "/api/v1/version", "/api/v1/service-status"}
    if settings.app_env == "production" and request.url.path not in public_paths:
        return JSONResponse({"detail": "Public release is blocked pending hosted staging, long-recording recovery, and native Odia acceptance."}, status_code=503)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='private, no-store'
    return response
app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "static"), name="assets")
ALLOWED_SUFFIXES = SUPPORTED_RECORDINGS


def require_cloud_permission(db: Session, project_id: str):
    preferences = db.get(ProjectPreferences, project_id)
    if not preferences or not preferences.rights_confirmed:
        raise HTTPException(409, "Please confirm recording rights before cloud processing.")
    if preferences.local_only:
        raise HTTPException(403, "This recording is private. Cloud processing is disabled.")


def editorial_context(db: Session, project_id: str) -> str:
    row = db.get(ProjectPreferences, project_id)
    return f"Speaker: {row.speaker}; Occasion: {row.occasion}; Terms: {row.glossary}" if row else ""


def snapshot_edit(db: Session, project_id: str, target, kind: str):
    snapshot = {"text": target.text, "review_status": target.review_status}
    if kind == "block":
        snapshot["source_segment_ids"] = target.source_segment_ids
    db.add(EditorialVersion(project_id=project_id, target_id=target.id, kind=kind, snapshot=snapshot))


def project_view(project: Project) -> dict:
    segments = sorted(project.segments, key=lambda row: row.sequence)
    chapters = sorted(project.chapters, key=lambda row: row.position)
    return {
        "id": project.id, "title": project.title, "category": project.category, "style": project.style,
        "template": project.template, "original_filename": project.original_filename,
        "duration_seconds": project.duration_seconds, "file_size": project.file_size,
        "audio_codec": project.audio_codec, "audio_sample_rate": project.audio_sample_rate,
        "channels": project.channels, "status": project.status, "stage": project.stage,
        "stage_message": project.stage_message, "error_message": project.error_message,
        "chunks": [{key:value for key,value in chunk.items() if key not in {"path","recognized_words"}} for chunk in (project.chunks or [])], "segments": [{"id": s.id, "sequence": s.sequence, "start_seconds": s.start_seconds, "end_seconds": s.end_seconds, "text": s.text, "review_status": s.review_status} for s in segments],
        "chapters": [{"id": c.id, "position": c.position, "title": c.title, "blocks": [{"id": b.id, "position": b.position, "text": b.text, "source_segment_ids": b.source_segment_ids, "review_status": b.review_status} for b in sorted(c.blocks, key=lambda row: row.position)]} for c in chapters],
        "knowledge_units": [{"id": item.id, "kind": item.kind, "content": item.content, "source_segment_ids": item.source_segment_ids, "verification_status": item.verification_status} for item in project.knowledge_units],
    }


def _load_project(db: Session, project_id: str) -> Project:
    project = db.scalar(select(Project).options(selectinload(Project.segments), selectinload(Project.chapters).selectinload(Chapter.blocks), selectinload(Project.knowledge_units)).where(Project.id == project_id))
    if not project:
        raise HTTPException(404, "Project not found")
    return project


def require_editable(project):
    if project.status in {'processing','uploading'}:raise HTTPException(409,'This recording is being processed. Saved work is kept; edit it when the current step finishes.')


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/health")
def health():
    refresh_provider_settings()
    return {"status": "ok", "accounts_required":False, "max_upload_mb":settings.max_upload_mb, "transcription_configured": bool(settings.sarvam_api_key), "editorial_ai_configured": bool(settings.sarvam_api_key), "editorial_model": settings.sarvam_llm_model, "ffmpeg_available": shutil.which("ffmpeg") is not None, "ffprobe_available": shutil.which("ffprobe") is not None}


@app.get('/api/workspace')
def workspace(actor:Actor=Depends(current_actor)):
    return {'cloud':settings.data_backend=='supabase','accounts_required':False}


@app.get('/api/workspace/recovery')
def workspace_recovery(actor:Actor=Depends(current_actor)):
    if settings.data_backend=='local':raise HTTPException(404,'Local files stay on this computer.')
    return {'token':issue(actor.id)}


@app.post('/api/workspace/restore')
def restore_workspace(response:Response,token:str=Body(...,embed=True,max_length=1024),actor:Actor=Depends(current_actor)):
    if settings.data_backend=='local':raise HTTPException(404,'Recovery links are for private cloud workspaces.')
    try:workspace_id=verify(token)
    except (ValueError,KeyError,TypeError):raise HTTPException(400,'Invalid or expired private workspace link.') from None
    save_cookie(response,workspace_id)
    return {'restored':True}


def schedule_job(project_id,kind,background):
    if settings.data_backend=="supabase":
        from app.jobs import enqueue
        return enqueue(project_id,kind)
    handlers={'prepare':_run_preprocessing,'transcribe':_run_transcription,'finalize_upload':_run_finalize_upload,'make_book':run_book_pipeline}
    background.add_task(handlers[kind],project_id)


def _run_finalize_upload(project_id):
    try:
        from app.uploads import finalize_recording
        finalize_recording(project_id)
        _run_preprocessing(project_id)
    except Exception as error:
        with SessionLocal() as internal:
            project=internal.get(Project,project_id)
            if project:
                project.status='failed';project.stage='upload_finalizing_failed'
                project.error_message=str(error)[:1000]
                project.stage_message='Your saved upload could not finish its integrity check. Retry to continue from the saved parts.'
                internal.commit()


@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db)):
    projects = db.scalars(select(Project).options(selectinload(Project.segments), selectinload(Project.chapters).selectinload(Chapter.blocks), selectinload(Project.knowledge_units)).order_by(Project.created_at.desc())).all()
    return [project_view(item) for item in projects]


@app.post("/api/projects/upload", status_code=201)
async def upload_project(
    file: UploadFile = File(...), title: str = Form(...), category: str = Form("lecture"),
    style: str = Form("clear"), template: str = Form("classic"), db: Session = Depends(get_db),
    rights_confirmed: bool = Form(False), local_only: bool = Form(False),
    speaker: str = Form("", max_length=240), occasion: str = Form("", max_length=240), glossary: str = Form("", max_length=4000),
):
    if not rights_confirmed:
        raise HTTPException(422, "Confirm that you have permission to process this recording.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, "Supported recordings: MP3, WAV, M4A, MP4, MPEG, MPG, OGG, OPUS, WebM.")
    if not title.strip() or len(title) > 240:
        raise HTTPException(422, "ପୁସ୍ତକର ନାମ ୧–୨୪୦ ଅକ୍ଷର ମଧ୍ୟରେ ଦିଅନ୍ତୁ।")
    project_id = str(uuid4())
    safe_name = re.sub(r"[^\w.()-]+", "_", Path(file.filename or "recording").name, flags=re.UNICODE)[:180]
    destination = settings.upload_dir / f"{project_id}_{safe_name}"
    if settings.data_backend=='supabase':destination=settings.upload_dir/project_id/('original'+suffix)
    destination.parent.mkdir(parents=True,exist_ok=True)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    written = 0
    try:
        with destination.open("wb") as target:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(413, f"ଫାଇଲ୍ {settings.max_upload_mb} MB ସୀମାଠାରୁ ବଡ଼।")
                target.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if not written:
        destination.unlink(missing_ok=True)
        raise HTTPException(400, "ଖାଲି ଫାଇଲ୍ ଅପଲୋଡ୍ ହୋଇଛି।")
    project = Project(id=project_id, user_id=db.info["actor_id"], title=title.strip(), category=category, style=style, template=template, original_filename=safe_name, original_path=str(destination), file_size=written)
    db.add(project)
    db.flush()
    db.add(ProjectPreferences(project_id=project_id, rights_confirmed=True, local_only=local_only, speaker=speaker, occasion=occasion, glossary=glossary))
    db.commit()
    if settings.data_backend=="supabase":
        try:await run_in_threadpool(persist_file,project.id,project.user_id,"original",destination,"recordings")
        except Exception:
            project.status="failed";project.stage="upload_storage_failed";project.stage_message="The recording could not finish saving. Please retry the upload.";db.commit()
            raise HTTPException(503,"Your recording is saved on this computer, but cloud saving was interrupted. Open the saved book and choose Retry; you do not need to upload it again.") from None
    return project_view(_load_project(db, project_id))


def _run_preprocessing(project_id: str,chained:bool=False):
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            return
        project.status, project.stage, project.stage_message, project.error_message = "processing", "audio_preprocessing", "ଧ୍ୱନି ଯାଞ୍ଚ ଓ ସଫା କରାଯାଉଛି…", None
        db.commit()
        try:
            project.original_path=str(ensure_original(project))
            if settings.data_backend=='supabase':
                persist_file(project.id,project.user_id,'original',Path(project.original_path),'recordings')
            def save_audio_chunk(index: int, chunk: dict):
                if settings.data_backend=="supabase":persist_file(project.id,project.user_id,f"chunk-{chunk['chunk_id']}",Path(chunk['path']),"audio-chunks")
                updated_chunks = list(project.chunks or [])
                if len(updated_chunks) <= index:
                    updated_chunks.append(chunk)
                else:
                    updated_chunks[index] = chunk
                project.chunks = updated_chunks
                project.stage_message = f"{index + 1}ଟି ଅଡିଓ ଅଂଶ ପ୍ରସ୍ତୁତ ହୋଇଛି।"
                db.commit()

            normalized, metadata, chunks = preprocess(Path(project.original_path), settings.working_dir / project_id, project.chunks or [], save_audio_chunk)
            project.normalized_path = str(normalized)
            project.duration_seconds = metadata["duration_seconds"]
            project.audio_codec = metadata["audio_codec"]
            project.audio_sample_rate = metadata["audio_sample_rate"]
            project.channels = metadata["channels"]
            project.chunks = chunks
            project.status, project.stage = "processing" if chained else "ready_for_transcription", "audio_ready"
            project.stage_message = f"ଧ୍ୱନି ପ୍ରସ୍ତୁତ। {len(chunks)}ଟି ଅଂଶ କାଳକ୍ରମ ଅନୁସାରେ ସଜାଗଲା।"
            db.commit()
        except Exception as exc:
            db.rollback()
            project = db.get(Project, project_id)
            if project:
                project.status, project.stage, project.error_message = "failed", "audio_preprocessing_failed", str(exc)[:2000]
                project.stage_message = "ଧ୍ୱନି ପ୍ରସ୍ତୁତ ହୋଇପାରିଲା ନାହିଁ। ବିବରଣୀ ଦେଖି ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।"
                db.commit()


@app.post("/api/projects/{project_id}/prepare", status_code=202)
def prepare_project(project_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    if project.status=='uploading':raise HTTPException(409,'Select the same original recording to finish its saved upload first.')
    if project.status == "processing":
        raise HTTPException(409, "ଏହି ରେକର୍ଡିଂ ପୂର୍ବରୁ ପ୍ରକ୍ରିୟା ହେଉଛି।")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise HTTPException(503, "ଅଡିଓ ପ୍ରସ୍ତୁତି ପାଇଁ FFmpeg ଓ FFprobe ଆବଶ୍ୟକ।")
    project.status, project.stage = "processing", "queued"
    project.stage_message = "ପ୍ରକ୍ରିୟା ଧାଡ଼ିରେ ଅଛି।"
    db.commit()
    schedule_job(project_id,"prepare",background)
    return {"id": project_id, "status": "processing"}


@app.get("/api/projects/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    return project_view(_load_project(db, project_id))


@app.get("/api/projects/{project_id}/audio")
def get_audio(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Recording not found")
    try:path=browser_playback(ensure_original(project),settings.working_dir/project.id)
    except Exception:raise HTTPException(503,"Recording is temporarily unavailable; completed data remains saved.") from None
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")


@app.get("/api/projects/{project_id}/preferences")
def get_preferences(project_id: str, db: Session = Depends(get_db)):
    _load_project(db, project_id)
    row = db.get(ProjectPreferences, project_id)
    return {"speaker": row.speaker if row else "", "occasion": row.occasion if row else "", "glossary": row.glossary if row else "", "local_only": row.local_only if row else False, "rights_confirmed": row.rights_confirmed if row else False}


@app.get("/api/projects/{project_id}/versions")
def versions(project_id: str, db: Session = Depends(get_db)):
    _load_project(db, project_id)
    rows = db.scalars(select(EditorialVersion).where(EditorialVersion.project_id == project_id,EditorialVersion.kind.in_(['segment','block'])).order_by(EditorialVersion.created_at.desc())).all()
    return [{"id": row.id, "target_id": row.target_id, "kind": row.kind, "snapshot": row.snapshot, "created_at": row.created_at.isoformat()} for row in rows]


@app.post("/api/projects/{project_id}/versions/{version_id}/restore")
def restore_version(project_id: str, version_id: str, db: Session = Depends(get_db)):
    require_editable(_load_project(db, project_id))
    version = db.get(EditorialVersion, version_id)
    if not version or version.project_id != project_id or version.kind not in {'segment','block'}:
        raise HTTPException(404, "Version not found")
    target = db.get(ContentBlock if version.kind == "block" else TranscriptSegment, version.target_id)
    if not target:
        raise HTTPException(404, "Edited passage not found")
    snapshot_edit(db, project_id, target, version.kind)
    target.text = version.snapshot["text"]
    target.review_status = "needs_review" if version.kind == "block" else "unreviewed"
    if version.kind == "block":
        target.source_segment_ids = version.snapshot["source_segment_ids"]
    db.commit()
    return {"restored": True}


@app.post("/api/blocks/{block_id}/original")
def keep_original(block_id: str, db: Session = Depends(get_db)):
    block = db.get(ContentBlock, block_id)
    if not block:
        raise HTTPException(404, "Paragraph not found")
    chapter = db.get(Chapter, block.chapter_id)
    project = _load_project(db, chapter.project_id)
    require_editable(project)
    sources = sorted([segment for segment in project.segments if segment.id in block.source_segment_ids], key=lambda item: item.sequence)
    if not sources:
        raise HTTPException(409, "No cited transcript is available")
    snapshot_edit(db, project.id, block, "block")
    block.text = " ".join(segment.text for segment in sources)
    block.review_status = "needs_review"
    db.commit()
    return {"text": block.text}


def _run_transcription(project_id: str,chained:bool=False):
    refresh_provider_settings()
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if not project:
            return
        project.status, project.stage, project.stage_message, project.error_message = "processing", "transcribing", "ସାରାମ୍ ଦ୍ୱାରା ଓଡ଼ିଆ ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ପ୍ରସ୍ତୁତ ହେଉଛି…", None
        db.commit()
        chunks = project.chunks or []
        try:
            if settings.data_backend=="supabase":
                for chunk in chunks:
                    if chunk.get('status')=='transcribed':continue
                    destination=settings.working_dir/project_id/'chunks'/f"chunk_{chunk['chunk_id']:05d}.wav"
                    if not destination.is_file():
                        asset=db.scalar(select(StorageAsset).where(StorageAsset.project_id==project_id,StorageAsset.kind==f"chunk-{chunk['chunk_id']}"))
                        if not asset:raise RuntimeError('An audio checkpoint is missing; prepare the recording again.')
                        restore_file(asset.manifest,destination)
                    chunk['path']=str(destination)
            def save_chunk(index: int, words: list[dict]):
                updated_chunks = list(project.chunks)
                updated_chunks[index] = {**updated_chunks[index], "status": "transcribed", "recognized_words": words}
                project.chunks = updated_chunks
                project.stage_message = f"{index + 1} / {len(chunks)} ଅଡିଓ ଅଂଶ ଟ୍ରାନ୍ସକ୍ରାଇବ୍ ହୋଇଛି।"
                db.commit()

            # Reuse completed chunks after a transient failure; only failed chunks are sent again.
            pending_indexes = [i for i, chunk in enumerate(chunks) if chunk.get("status") != "transcribed"]
            pending_chunks = [chunks[i] for i in pending_indexes]
            def checkpoint_pending(local_index: int, words: list[dict]):
                save_chunk(pending_indexes[local_index], words)
            if pending_chunks:
                transcribe_chunks(pending_chunks, on_chunk=checkpoint_pending)
            all_words = [word for chunk in project.chunks for word in chunk.get("recognized_words", [])]
            for sequence, segment in enumerate(sentence_segments(all_words), 1):
                db.add(TranscriptSegment(project_id=project_id, sequence=sequence, start_seconds=segment["start_seconds"], end_seconds=segment["end_seconds"], text=segment["text"]))
            project.status, project.stage = "processing" if chained else "transcript_review", "transcript_ready"
            project.stage_message = "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ପ୍ରସ୍ତୁତ। ସଂପାଦନା କରି ଉତ୍ସ ସହ ଯୋଡ଼ନ୍ତୁ।"
            db.commit()
        except Exception as exc:
            db.rollback()
            project = db.get(Project, project_id)
            if project:
                project.status, project.stage = "failed", "transcription_failed"
                project.error_message = str(exc)[:2000]
                project.stage_message = "ଟ୍ରାନ୍ସକ୍ରିପ୍ସନ୍ ବିଫଳ। ସମାପ୍ତ ଅଡିଓ ଅଂଶ ସଞ୍ଚିତ ଅଛି; ପୁଣି ଚେଷ୍ଟା କରିପାରିବେ।"
                db.commit()


@app.post("/api/projects/{project_id}/transcribe", status_code=202)
def start_transcription(project_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    refresh_provider_settings()
    project = _load_project(db, project_id)
    require_cloud_permission(db, project_id)
    if not settings.sarvam_api_key:
        raise HTTPException(503, "ସାରାମ୍ ଟ୍ରାନ୍ସକ୍ରିପ୍ସନ୍ ପାଇଁ .env ଫାଇଲ୍‌ରେ SARVAM_API_KEY ଯୋଡ଼ନ୍ତୁ। ଅଡିଓ provider-କୁ ପଠାଯିବ।")
    if project.status == "processing":
        raise HTTPException(409, "ଏହି ରେକର୍ଡିଂ ପୂର୍ବରୁ ପ୍ରକ୍ରିୟା ହେଉଛି।")
    if not project.chunks:
        raise HTTPException(409, "ପ୍ରଥମେ ରେକର୍ଡିଂକୁ ପ୍ରସ୍ତୁତ କରନ୍ତୁ।")
    if project.segments:
        raise HTTPException(409, "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ପୂର୍ବରୁ ଅଛି। ଏବେ ସଂପାଦନା କିମ୍ବା ପୁସ୍ତକ ଗଠନ କରନ୍ତୁ।")
    project.status, project.stage = "processing", "transcription_queued"
    project.stage_message = "ଓଡ଼ିଆ ଟ୍ରାନ୍ସକ୍ରିପ୍ସନ୍ ଧାଡ଼ିରେ ଅଛି।"
    db.commit()
    schedule_job(project_id,"transcribe",background)
    return {"id": project_id, "status": "processing"}


@app.patch("/api/projects/{project_id}")
def update_project(project_id: str, payload: ProjectSettings, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    project.title, project.category, project.style, project.template = payload.title.strip(), payload.category, payload.style, payload.template
    db.commit()
    return project_view(_load_project(db, project_id))


@app.post("/api/projects/{project_id}/segments", status_code=201)
def add_segments(project_id: str, payload: SegmentBatch, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    require_editable(project)
    additions = sorted(payload.segments, key=lambda row: row.start_seconds)
    for row in additions:
        if row.end_seconds <= row.start_seconds:
            raise HTTPException(422, "ପ୍ରତ୍ୟେକ ଅଂଶର ଶେଷ ସମୟ ଆରମ୍ଭଠାରୁ ପରେ ହେବା ଦରକାର।")
        if project.duration_seconds and row.end_seconds > project.duration_seconds + 1:
            raise HTTPException(422, "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ସମୟ ରେକର୍ଡିଂର ଅବଧିଠାରୁ ଆଗକୁ ଯାଇଛି।")
        project.segments.append(TranscriptSegment(sequence=len(project.segments) + 1, start_seconds=row.start_seconds, end_seconds=row.end_seconds, text=row.text.strip()))
        db.flush()
    for sequence, segment in enumerate(sorted(project.segments, key=lambda item: (item.start_seconds, item.end_seconds)), 1):
        segment.sequence = sequence
    project.status, project.stage = "transcript_review", "transcript_imported"
    project.stage_message = "ଟ୍ରାନ୍ସକ୍ରିପ୍ଟ ସଞ୍ଚୟ ହୋଇଛି। ପ୍ରକାଶନ ପୂର୍ବରୁ ପ୍ରତ୍ୟେକ ଅଂଶ ଯାଞ୍ଚ କରନ୍ତୁ।"
    db.commit()
    return project_view(_load_project(db, project_id))


@app.patch("/api/segments/{segment_id}")
def edit_segment(segment_id: str, payload: SegmentEdit, db: Session = Depends(get_db)):
    segment = db.get(TranscriptSegment, segment_id)
    if not segment:
        raise HTTPException(404, "Transcript segment not found")
    require_editable(_load_project(db, segment.project_id))
    snapshot_edit(db, segment.project_id, segment, "segment")
    segment.text, segment.review_status = payload.text.strip(), "human_reviewed"
    db.commit()
    return {"id": segment.id, "review_status": segment.review_status}


@app.post("/api/projects/{project_id}/chapters", status_code=201)
def add_chapter(project_id: str, payload: ChapterInput, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    require_editable(project)
    chapter = Chapter(project_id=project_id, position=len(project.chapters) + 1, title=payload.title.strip())
    db.add(chapter)
    db.commit()
    return {"id": chapter.id, "position": chapter.position, "title": chapter.title}


@app.post("/api/projects/{project_id}/knowledge", status_code=201)
def add_knowledge_unit(project_id: str, payload: KnowledgeInput, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    require_editable(project)
    segment_ids = {segment.id for segment in project.segments}
    if set(payload.source_segment_ids) - segment_ids:
        raise HTTPException(422, "ଉତ୍ସ ସମୟଖଣ୍ଡ ଏହି ପୁସ୍ତକରେ ନାହିଁ।")
    unit = KnowledgeUnit(project_id=project_id, kind=payload.kind, content=payload.content.strip(), source_segment_ids=payload.source_segment_ids)
    db.add(unit)
    db.commit()
    return {"id": unit.id, "kind": unit.kind, "verification_status": unit.verification_status}


@app.post("/api/projects/{project_id}/knowledge/suggest")
def suggest_project_knowledge(project_id: str, payload: SourceSelection, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    require_cloud_permission(db, project_id)
    selected = set(payload.source_segment_ids)
    if not selected.issubset({segment.id for segment in project.segments}):
        raise HTTPException(422, "ଚୟିତ ଉତ୍ସ ଅଂଶ ଏହି ପୁସ୍ତକରେ ନାହିଁ।")
    segments = [segment for segment in sorted(project.segments, key=lambda item: item.sequence) if segment.id in selected]
    try:
        return {"suggestions": suggest_knowledge([{"id": segment.id, "start_seconds": segment.start_seconds, "end_seconds": segment.end_seconds, "text": segment.text} for segment in segments], context=editorial_context(db, project_id)), "review_required": True}
    except EditorialAIError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/chapters/{chapter_id}/blocks", status_code=201)
def add_block(chapter_id: str, payload: BlockInput, db: Session = Depends(get_db)):
    chapter = db.get(Chapter, chapter_id)
    if not chapter:
        raise HTTPException(404, "Chapter not found")
    project = _load_project(db, chapter.project_id)
    require_editable(project)
    segment_ids = {segment.id for segment in project.segments}
    missing = set(payload.source_segment_ids) - segment_ids
    if missing:
        raise HTTPException(422, "ଉତ୍ସ ସମୟଖଣ୍ଡ ଏହି ପୁସ୍ତକରେ ନାହିଁ।")
    block = ContentBlock(chapter_id=chapter_id, position=len(chapter.blocks) + 1, text=payload.text.strip(), source_segment_ids=payload.source_segment_ids)
    db.add(block)
    db.commit()
    return {"id": block.id, "review_status": block.review_status}


@app.patch("/api/blocks/{block_id}")
def update_block(block_id: str, payload: BlockInput, db: Session = Depends(get_db)):
    block = db.get(ContentBlock, block_id)
    if not block:
        raise HTTPException(404, "Paragraph not found")
    chapter = db.get(Chapter, block.chapter_id)
    project = _load_project(db, chapter.project_id)
    require_editable(project)
    if not set(payload.source_segment_ids).issubset({item.id for item in project.segments}):
        raise HTTPException(422, "Source references must belong to this book.")
    snapshot_edit(db, project.id, block, "block")
    block.text = payload.text
    block.source_segment_ids = list(dict.fromkeys(payload.source_segment_ids))
    block.review_status = "human_reviewed"
    db.commit()
    return {"id": block.id, "review_status": block.review_status}


@app.post("/api/chapters/{chapter_id}/draft")
def suggest_chapter_draft(chapter_id: str, payload: DraftSelection, db: Session = Depends(get_db)):
    chapter = db.get(Chapter, chapter_id)
    if not chapter:
        raise HTTPException(404, "Chapter not found")
    project = _load_project(db, chapter.project_id)
    require_cloud_permission(db, project.id)
    units = [unit for unit in project.knowledge_units if unit.id in set(payload.knowledge_unit_ids)]
    if len(units) != len(set(payload.knowledge_unit_ids)):
        raise HTTPException(422, "ଚୟିତ ଜ୍ଞାନ ଉପାଦାନ ଏହି ପୁସ୍ତକରେ ନାହିଁ।")
    source_ids = {source_id for unit in units for source_id in unit.source_segment_ids}
    segments = [segment for segment in sorted(project.segments, key=lambda item: item.sequence) if segment.id in source_ids]
    try:
        paragraphs = draft_paragraphs(chapter.title, project.style, [{"id": unit.id, "kind": unit.kind, "content": unit.content, "source_segment_ids": unit.source_segment_ids} for unit in units], [{"id": segment.id, "start_seconds": segment.start_seconds, "end_seconds": segment.end_seconds, "text": segment.text} for segment in segments], context=editorial_context(db, project.id))
    except EditorialAIError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"suggestions": paragraphs, "review_required": True}


def _verification_report(project: Project) -> dict:
    segment_ids = {segment.id for segment in project.segments}
    blocks = [block for chapter in project.chapters for block in chapter.blocks]
    cited = {segment_id for block in blocks for segment_id in block.source_segment_ids}
    invalid = sum(1 for block in blocks if not set(block.source_segment_ids).issubset(segment_ids))
    missing = segment_ids - cited
    covered_units = sum(1 for unit in project.knowledge_units if set(unit.source_segment_ids) and set(unit.source_segment_ids).issubset(cited & segment_ids))
    return {"transcript_segments": len(segment_ids), "cited_segments": len(segment_ids & cited), "uncited_segments": len(missing), "knowledge_units": len(project.knowledge_units), "knowledge_units_represented_by_cited_source": covered_units, "invalid_citations": invalid, "publish_ready": bool(project.knowledge_units) and covered_units == len(project.knowledge_units) and bool(blocks) and not invalid, "note": "ଏହା ଉତ୍ସ ଲିଙ୍କ୍ ଯାଞ୍ଚ। ଉତ୍ସ ଉଦ୍ଧୃତ ହେବା ମାନେ ମୂଳ ଶିକ୍ଷା ପାଠରେ ରହିଛି ବୋଲି ପ୍ରମାଣ ନୁହେଁ; ଓଡ଼ିଆ ସମ୍ପାଦକଙ୍କ ମାନବୀୟ ଯାଞ୍ଚ ଆବଶ୍ୟକ।"}


@app.get("/api/projects/{project_id}/verification")
def verify_project(project_id: str, db: Session = Depends(get_db)):
    return _verification_report(_load_project(db, project_id))


@app.get("/api/projects/{project_id}/export/{format_name}")
def export_project(project_id: str, format_name: str, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    if project.status=='processing' and project.stage!='saving_book':raise HTTPException(409,'Your book is still being prepared. Download it after the current step finishes.')
    if not _verification_report(project)["publish_ready"]:
        raise HTTPException(409, "ରପ୍ତାନି ପୂର୍ବରୁ ମୂଳ ଶିକ୍ଷା ସୂଚୀ ଯାଞ୍ଚ କରନ୍ତୁ ଏବଂ ସମ୍ପାଦିତ ଅଧ୍ୟାୟରେ ଉତ୍ସ ଅଂଶ ଉଦ୍ଧୃତ କରନ୍ତୁ।")
    safe_title = re.sub(r"[^\w-]+", "_", project.title, flags=re.UNICODE)[:80]
    if format_name not in {'docx','epub'}:
        raise HTTPException(404, "This export format is not available.")
    media = 'application/epub+zip' if format_name=='epub' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    suffix=format_name
    artifact=None
    if settings.data_backend=='supabase':
        revision={'title':project.title,'template':project.template,'chapters':project_view(project)['chapters'],'segments':project_view(project)['segments']}
        digest=hashlib.sha256(json.dumps(revision,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:48]
        kind=f'export-{format_name}-{digest}'
        artifact=settings.working_dir/project_id/(kind+'.'+suffix)
        with SessionLocal() as internal:
            saved=internal.scalar(select(StorageAsset).where(StorageAsset.project_id==project_id,StorageAsset.kind==kind))
            if saved and saved.manifest.get('status')=='ready':
                try:
                    restore_file(saved.manifest,artifact)
                    return FileResponse(artifact,media_type=media,filename=f'{safe_title}.{suffix}',headers={'Cache-Control':'private, no-store'})
                except Exception:
                    raise HTTPException(503,'The saved ebook is temporarily unavailable. Please retry.') from None
    if format_name == "docx":
        content, media, suffix = make_docx(project), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"
    elif format_name == "epub":
        content, media, suffix = make_epub(project), "application/epub+zip", "epub"
    else:
        raise HTTPException(404, "ଏହି ରପ୍ତାନି ଫର୍ମାଟ୍ ଉପଲବ୍ଧ ନାହିଁ।")
    if artifact:
        artifact.parent.mkdir(parents=True,exist_ok=True);artifact.write_bytes(content)
        try:persist_file(project_id,project.user_id,kind,artifact,'ebooks')
        except Exception:
            raise HTTPException(503,'The ebook could not be saved safely. Please retry the download.') from None
    return Response(content, media_type=media, headers={"Cache-Control":"private, no-store","Content-Disposition": f"attachment; filename=book.{suffix}; filename*=UTF-8''{quote(safe_title)}.{suffix}"})


@app.get("/api/projects/{project_id}/print")
def printable_book(project_id: str, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    if not _verification_report(project)["publish_ready"]:
        raise HTTPException(409, "ପ୍ରିଣ୍ଟ ପୂର୍ବରୁ ମୂଳ ଶିକ୍ଷା ସୂଚୀ ଯାଞ୍ଚ କରନ୍ତୁ ଏବଂ ସମ୍ପାଦିତ ଅଧ୍ୟାୟରେ ଉତ୍ସ ଅଂଶ ଉଦ୍ଧୃତ କରନ୍ତୁ।")
    chapters = []
    font_css = ""
    for family, filename in [("Noto Serif Oriya", "NotoSerifOriya.ttf"), ("Noto Sans Oriya", "NotoSansOriya.ttf")]:
        encoded = base64.b64encode((Path(__file__).parent / "static/fonts" / filename).read_bytes()).decode("ascii")
        font_css += f"@font-face{{font-family:'{family}';font-weight:100 900;src:url(data:font/ttf;base64,{encoded})}}"
    chapter_color, cover_color = {"classic": ("#365844", "#9B8757"), "spiritual": ("#586D52", "#A18B5B"), "modern": ("#3E5960", "#668D88")}.get(project.template, ("#365844", "#9B8757"))
    segments = {segment.id: segment for segment in project.segments}
    for chapter in sorted(project.chapters, key=lambda item: item.position):
        blocks = []
        for block in sorted(chapter.blocks, key=lambda item: item.position):
            sources = [segments[item] for item in block.source_segment_ids if item in segments]
            source_refs = ", ".join(f"{int(source.start_seconds // 3600):02d}:{int(source.start_seconds % 3600 // 60):02d}:{int(source.start_seconds % 60):02d}" for source in sources)
            blocks.append(f'<p>{html.escape(block.text)}</p><small class="source">ଉତ୍ସ ରେକର୍ଡିଂ: {html.escape(source_refs)}</small>')
        chapters.append(f'<section><p class="chapter-number">ଅଧ୍ୟାୟ {chapter.position:02d}</p><h2>{html.escape(chapter.title)}</h2>{"".join(blocks)}</section>')
    content = f'''<!doctype html><html lang="or"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(project.title)}</title><style>{font_css}
      *{{box-sizing:border-box}}body{{margin:0;background:#eceee9;color:#28382e;font-family:"Noto Serif Oriya",serif}}.toolbar{{position:sticky;top:0;background:#173e35;color:#fff;padding:12px 5%;display:flex;justify-content:space-between;align-items:center;font:12px "Noto Sans Oriya",sans-serif}}button{{background:#fff;color:#214b3d;border:0;border-radius:3px;padding:8px 13px;font:12px "Noto Sans Oriya",sans-serif;cursor:pointer}}main{{max-width:760px;margin:28px auto;background:#fff;padding:72px 86px;box-shadow:0 5px 30px #1d38211a}}header{{min-height:360px;display:flex;flex-direction:column;justify-content:center;text-align:center;border:1px solid #d4d1c3;padding:35px;position:relative;color:{cover_color}}}header:before{{content:"";position:absolute;inset:9px;border:1px solid #e6e0ce}}.brand{{font:11px "Noto Sans Oriya",sans-serif;color:#7e8e7e}}h1{{font-size:32pt;font-weight:500;line-height:1.6;margin:28px 0 10px;color:{chapter_color}}}.subtitle{{font:11px "Noto Sans Oriya",sans-serif;color:#8b927e}}section{{padding:52px 0 8px;page-break-before:always}}.chapter-number{{font:10px "Noto Sans Oriya",sans-serif;color:#718775;margin-bottom:8px}}h2{{font-size:24pt;font-weight:500;color:{chapter_color};border-bottom:1px solid #e6e9e1;padding-bottom:15px;margin:0 0 24px}}section>p:not(.chapter-number){{font-size:15pt;line-height:1.8;text-align:start;margin:0 0 8px;orphans:3;widows:3}}.source{{display:block;font:11pt "Noto Sans Oriya",sans-serif;color:#607263;margin:0 0 22px}}@page{{size:A5;margin:19mm 18mm}}@media(max-width:800px){{main{{margin:0;padding:35px 23px}}header{{min-height:270px}}h1{{font-size:28px}}}}@media print{{body{{background:white}}.toolbar{{display:none}}main{{max-width:none;margin:0;padding:0;box-shadow:none}}header{{min-height:250mm;border:0;page-break-after:always}}section{{padding:10mm 0 0}}h1{{font-size:32pt}}h2{{font-size:24pt}}}}
      </style></head><body><div class="toolbar"><span>କଥାରୁ ପୁସ୍ତକ · ପ୍ରିଣ୍ଟ ପୃଷ୍ଠା</span><button onclick="window.print()">PDF ଭାବେ ସଞ୍ଚୟ / ପ୍ରିଣ୍ଟ</button></div><main><header><div class="brand">କଥାରୁ ପୁସ୍ତକ</div><h1>{html.escape(project.title)}</h1><div class="subtitle">ଏକ ଡିଜିଟାଲ ଓଡ଼ିଆ ପୁସ୍ତକ</div></header>{"".join(chapters)}</main></body></html>'''
    return Response(content, media_type="text/html; charset=utf-8")


@app.post("/api/projects/{project_id}/retry", status_code=202)
def retry_project(project_id: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    refresh_provider_settings()
    project = _load_project(db, project_id)
    if project.status == "processing":
        raise HTTPException(409, "ଏହି ରେକର୍ଡିଂ ପୂର୍ବରୁ ପ୍ରକ୍ରିୟା ହେଉଛି।")
    project.error_message = None
    if project.stage == "transcription_failed" and not settings.sarvam_api_key:
        raise HTTPException(503, "ଟ୍ରାନ୍ସକ୍ରିପ୍ସନ୍ ଚାଲୁ ରଖିବା ପାଇଁ .env ଫାଇଲ୍‌ରେ SARVAM_API_KEY ଯୋଡ଼ନ୍ତୁ।")
    book_run=db.scalar(select(EditorialVersion.id).where(EditorialVersion.project_id==project_id,EditorialVersion.kind=='book_run'))
    if project.stage=='book_failed' or (book_run and project.stage in {'transcription_failed','audio_preprocessing_failed'}):
        require_cloud_permission(db,project_id)
        if not settings.sarvam_api_key:raise HTTPException(503,'Set SARVAM_API_KEY to resume this book. Your saved progress is kept.')
        project.status,project.stage='processing','book_queued';kind='make_book'
    elif project.stage=='upload_finalizing_failed':
        project.status,project.stage='processing','finalizing_upload'
        kind='finalize_upload'
    elif project.stage == "transcription_failed" and settings.sarvam_api_key:
        require_cloud_permission(db, project_id)
        project.status, project.stage = "processing", "transcription_queued"
        kind="transcribe"
    else:
        project.status, project.stage = "processing", "retry_queued"
        kind="prepare"
    db.commit()
    schedule_job(project_id,kind,background)
    return {"id": project_id, "status": "processing"}


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = _load_project(db, project_id)
    if project.status == "processing":
        raise HTTPException(409, "ପ୍ରକ୍ରିୟା ଚାଲିଥିବା ବେଳେ ପୁସ୍ତକ ବିଲୋପ କରିହେବ ନାହିଁ।")
    original_path = (settings.upload_dir/project_id/('original'+Path(project.original_filename).suffix.lower())).resolve() if settings.data_backend=='supabase' else Path(project.original_path).resolve()
    upload_root = settings.upload_dir.resolve()
    work_dir = (settings.working_dir / project_id).resolve()
    if upload_root not in original_path.parents or settings.working_dir.resolve() not in work_dir.parents:
        raise HTTPException(400, "Project file location failed the safe-delete check.")
    if settings.data_backend=="supabase":
        delete_project_objects(project_id)
        with SessionLocal() as internal:
            internal.execute(delete(ProcessingJob).where(ProcessingJob.project_id==project_id));internal.commit()
    else:
        db.execute(delete(ProcessingJob).where(ProcessingJob.project_id==project_id))
        db.execute(delete(StorageAsset).where(StorageAsset.project_id==project_id))
    db.execute(delete(EditorialVersion).where(EditorialVersion.project_id == project_id))
    db.execute(delete(ProjectPreferences).where(ProjectPreferences.project_id == project_id))
    db.delete(project)
    db.commit()
    original_path.unlink(missing_ok=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    return Response(status_code=204)
