"""Account-free private workspaces. No email, password, login, or Auth provider.

A signed HttpOnly cookie separates visitors. A private recovery link can transfer
access to another device; knowing a project ID alone never grants access.
"""
import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import time
from uuid import UUID,uuid4
from urllib.parse import urlsplit

from fastapi import HTTPException,Request,Response

from app.config import settings

LOCAL_USER='00000000-0000-0000-0000-000000000001'
COOKIE='katharu_workspace'
LIFETIME=365*24*60*60


@dataclass(frozen=True)
class Actor:
    id:str


def issue(workspace_id):
    if len(settings.workspace_signing_key)<32:
        raise HTTPException(503,'Private workspace storage is not configured.')
    payload=base64.urlsafe_b64encode(json.dumps({'workspace':str(UUID(workspace_id)),'expires':int(time.time())+LIFETIME},separators=(',',':')).encode()).decode().rstrip('=')
    signature=hmac.new(settings.workspace_signing_key.encode(),('workspace:'+payload).encode(),hashlib.sha256).hexdigest()
    return payload+'.'+signature


def verify(token):
    if len(settings.workspace_signing_key)<32:raise ValueError('Workspace key is unavailable')
    if len(token)>1024:raise ValueError('Invalid recovery link')
    payload,signature=token.split('.',1)
    expected=hmac.new(settings.workspace_signing_key.encode(),('workspace:'+payload).encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):raise ValueError('Invalid recovery link')
    data=json.loads(base64.urlsafe_b64decode(payload+'='*(-len(payload)%4)))
    if data['expires']<=time.time():raise ValueError('Recovery link expired')
    return str(UUID(data['workspace']))


def save_cookie(response,workspace_id):
    response.set_cookie(COOKIE,issue(workspace_id),max_age=LIFETIME,httponly=True,secure=settings.app_env in {'staging','production'},samesite='strict',path='/')
    response.headers['Cache-Control']='private, no-store'


def current_actor(request:Request,response:Response)->Actor:
    if settings.data_backend=='local':return Actor(LOCAL_USER)
    if request.method not in {'GET','HEAD','OPTIONS'}:
        origin=request.headers.get('origin')
        if origin and urlsplit(origin).netloc!=request.headers.get('host'):
            raise HTTPException(403,'Open this action from your book workspace.')
    token=request.cookies.get(COOKIE,'')
    try:workspace_id=verify(token)
    except (ValueError,KeyError,TypeError):workspace_id=str(uuid4())
    save_cookie(response,workspace_id)
    return Actor(workspace_id)
