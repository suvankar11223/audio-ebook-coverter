"""Persistent leases. Sleeping/restarted hosts reclaim work after its lease expires."""
from datetime import datetime,timedelta,timezone
import threading
from uuid import uuid4

from sqlalchemy import select,or_,update,text

from app.database import SessionLocal
from app.models import ProcessingJob,Project


def enqueue(project_id,kind):
    with SessionLocal() as db:
        project=db.scalar(select(Project).where(Project.id==project_id).with_for_update())
        if not project:raise ValueError('Project not found')
        active=db.scalar(select(ProcessingJob).where(ProcessingJob.project_id==project_id,ProcessingJob.status.in_(['queued','running'])))
        if active:return active.id
        job=ProcessingJob(project_id=project_id,kind=kind,status='queued')
        db.add(job);db.commit();return job.id


def claim():
    now=datetime.now(timezone.utc)
    with SessionLocal() as db:
        if db.bind.dialect.name=='postgresql':
            db.execute(text('SELECT pg_advisory_xact_lock(982402)'))
            if db.scalar(select(ProcessingJob.id).where(ProcessingJob.status=='running',ProcessingJob.lease_until>now).limit(1)):return None
        statement=select(ProcessingJob).where(or_(ProcessingJob.status=='queued',(ProcessingJob.status=='running')&(ProcessingJob.lease_until<now))).order_by(ProcessingJob.created_at)
        if db.bind.dialect.name=='postgresql':statement=statement.with_for_update(skip_locked=True)
        job=db.scalar(statement.limit(1))
        if not job:return None
        if job.attempts>=5:
            job.status='failed';job.error='Automatic recovery limit reached; review and retry manually.'
            project=db.get(Project,job.project_id)
            if project:
                project.status='failed';project.error_message=job.error
                project.stage='transcription_failed' if job.kind=='transcribe' else 'audio_preprocessing_failed'
            job.lease_until=None;db.commit();return None
        job.status='running';job.attempts+=1;job.lease_token=str(uuid4());job.lease_until=now+timedelta(minutes=2)
        db.commit();return {'id':job.id,'project_id':job.project_id,'kind':job.kind,'token':job.lease_token}


def heartbeat(job,stop):
    while not stop.wait(20):
        with SessionLocal() as db:
            db.execute(update(ProcessingJob).where(ProcessingJob.id==job['id'],ProcessingJob.lease_token==job['token']).values(lease_until=datetime.now(timezone.utc)+timedelta(minutes=2)));db.commit()


def run_worker(stop):
    while not stop.is_set():
        try:
            # Repair the small crash window between accepting a request and enqueueing it.
            with SessionLocal() as db:
                active=select(ProcessingJob.project_id).where(ProcessingJob.status.in_(['queued','running']))
                stranded=db.scalars(select(Project).where(Project.status=='processing',Project.stage.in_(['queued','retry_queued','transcription_queued']),Project.id.not_in(active))).all()
                recover=[(row.id,'transcribe' if row.stage=='transcription_queued' else 'prepare') for row in stranded]
            for project_id,kind in recover:enqueue(project_id,kind)
            job=claim()
            if not job:stop.wait(3);continue
            from app.main import _run_preprocessing,_run_transcription
            heartbeat_stop=threading.Event();thread=threading.Thread(target=heartbeat,args=(job,heartbeat_stop),daemon=True);thread.start()
            try:
                (_run_preprocessing if job['kind']=='prepare' else _run_transcription)(job['project_id'])
                with SessionLocal() as db:
                    project=db.get(Project,job['project_id'])
                    row=db.get(ProcessingJob,job['id'])
                    if row and row.lease_token==job['token']:
                        row.status='failed' if not project or project.status=='failed' else 'completed'
                        row.error=project.error_message if project else 'Project removed';row.lease_until=None;db.commit()
            finally:heartbeat_stop.set();thread.join(timeout=2)
        except Exception:
            # Keep the process alive through a paused database; the durable lease is reclaimed later.
            stop.wait(10)
