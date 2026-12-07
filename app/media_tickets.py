"""Short-lived, purpose-bound playback tickets; never use them for other APIs."""
import base64
import hashlib
import hmac
import json
import time
from uuid import UUID

from app.config import settings


def issue(user_id,project_id):
    payload=base64.urlsafe_b64encode(json.dumps({'user':user_id,'project':project_id,'exp':int(time.time())+120},separators=(',',':')).encode()).decode().rstrip('=')
    signature=hmac.new(settings.supabase_secret_key.encode(),payload.encode(),hashlib.sha256).hexdigest()
    return payload+'.'+signature


def verify(ticket,project_id):
    if not settings.supabase_secret_key:raise ValueError('Playback is not configured')
    payload,signature=ticket.split('.',1)
    expected=hmac.new(settings.supabase_secret_key.encode(),payload.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):raise ValueError('Invalid playback ticket')
    data=json.loads(base64.urlsafe_b64decode(payload+'='*(-len(payload)%4)))
    if data['project']!=project_id or data['exp']<=time.time():raise ValueError('Playback ticket expired')
    return str(UUID(data['user']))
