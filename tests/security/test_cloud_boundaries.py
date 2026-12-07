from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.database import Base,SessionLocal,engine
from app.main import app
from app.models import Project
from app import private_workspace


def test_recovery_links_expire_and_cannot_be_forged(monkeypatch):
    owner=str(uuid4());token=private_workspace.issue(owner)
    assert private_workspace.verify(token)==owner
    with pytest.raises(ValueError):private_workspace.verify(token+'x')
    monkeypatch.setattr(private_workspace.time,'time',lambda:4_000_000_000)
    with pytest.raises(ValueError):private_workspace.verify(token)


def test_no_login_required_but_other_browser_cannot_read_or_change_private_books(monkeypatch):
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings,'data_backend','supabase')
    with SessionLocal() as db:
        owner=str(uuid4());row=Project(user_id=owner,original_filename='sample.wav',original_path='sample.wav',file_size=1)
        db.add(row);db.commit();pid=row.id
    first=TestClient(app);other=TestClient(app)
    try:
        first.cookies.set(private_workspace.COOKIE,private_workspace.issue(owner))
        bootstrap=other.get('/api/workspace')
        assert bootstrap.status_code==200 and bootstrap.json()['accounts_required'] is False
        cookie=bootstrap.headers['set-cookie'].lower();assert 'httponly' in cookie and 'samesite=strict' in cookie
        assert first.get('/api/projects/'+pid).status_code==200
        assert other.get('/api/projects/'+pid).status_code==404
        assert other.delete('/api/projects/'+pid).status_code==404
        assert first.delete('/api/projects/'+pid,headers={'Origin':'https://attacker.invalid'}).status_code==403
        saved=first.get('/api/workspace/recovery').json()['token']
        assert other.post('/api/workspace/restore',json={'token':saved+'x'}).status_code==400
        assert other.post('/api/workspace/restore',json={'token':saved}).status_code==200
        assert other.get('/api/projects/'+pid).status_code==200
        assert first.get('/api/workspace/recovery').headers['cache-control']=='private, no-store'
    finally:
        first.close();other.close()
        with SessionLocal() as db:db.delete(db.get(Project,pid));db.commit()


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
