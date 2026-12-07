from collections.abc import Generator

import json
from fastapi import Depends
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria

from app.config import settings
from app.auth import Actor, current_actor


class Base(DeclarativeBase):
    pass


if settings.database_url.startswith("sqlite"):
    engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=3, max_overflow=2, pool_timeout=15, connect_args={"prepare_threshold":None,"connect_timeout":10})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


@event.listens_for(Session,"after_begin")
def set_request_role(session, transaction, connection):
    actor=session.info.get("actor_id")
    if actor and connection.dialect.name=="postgresql":
        connection.execute(text("SELECT set_config('request.jwt.claims', :claims, true)"),{"claims":json.dumps({"sub":actor,"role":"authenticated"})})
        connection.execute(text("SET LOCAL ROLE authenticated"))


@event.listens_for(Session,"do_orm_execute")
def apply_owner_filter(execute_state):
    if execute_state.is_select and execute_state.session.info.get("actor_id"):
        from app.models import Project
        execute_state.statement=execute_state.statement.options(with_loader_criteria(Project,Project.user_id==execute_state.session.info["actor_id"],include_aliases=True))


def get_db(actor: Actor = Depends(current_actor)) -> Generator[Session, None, None]:
    db = SessionLocal()
    db.info["actor_id"]=actor.id
    db.info["actor_token"]=actor.token
    try:
        yield db
    finally:
        db.close()
