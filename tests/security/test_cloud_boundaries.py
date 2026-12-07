from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from sqlalchemy import select

from app.auth import current_actor
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models import Project
from app import media_tickets


def test_playback_tickets_expire_and_are_bound_to_one_recording(monkeypatch):
    monkeypatch.setattr(settings,'supabase_secret_key','test-signing-key')
    owner,project=str(uuid4()),str(uuid4())
    token=media_tickets.issue(owner,project)
    assert media_tickets.verify(token,project)==owner
    for altered,pid in [(token+'x',project),(token,str(uuid4()))]:
        with pytest.raises(ValueError):media_tickets.verify(altered,pid)
    monkeypatch.setattr(media_tickets.time,'time',lambda:4_000_000_000)
    with pytest.raises(ValueError):media_tickets.verify(token,project)


def test_cloud_auth_does_not_accept_forged_bearer_or_playback_for_other_routes(monkeypatch):
    monkeypatch.setattr(settings,'data_backend','supabase')
    request=Request({'type':'http','method':'GET','path':'/api/projects','query_string':b'ticket=forged','headers':[]})
    with pytest.raises(HTTPException) as error:current_actor(request,'')
    assert error.value.status_code==401


def test_sessions_hide_other_owners_on_repeated_transactions():
    Base.metadata.create_all(engine)
    owner,other=str(uuid4()),str(uuid4())
    with SessionLocal() as root:
        row=Project(user_id=owner,original_filename='sample.wav',original_path='sample.wav',file_size=1)
        root.add(row);root.commit();pid=row.id
    try:
        with SessionLocal() as user:
            user.info['actor_id']=other
            assert user.get(Project,pid) is None
            user.commit()
            assert user.scalar(select(Project).where(Project.id==pid)) is None
        with SessionLocal() as user:
            user.info['actor_id']=owner
            assert user.get(Project,pid).id==pid
    finally:
        with SessionLocal() as root:root.delete(root.get(Project,pid));root.commit()
