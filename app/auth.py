"""Verify every cloud request with Supabase Auth; never authorize user metadata."""
from dataclasses import dataclass
from uuid import UUID

import httpx
from fastapi import Header, HTTPException, Request

from app.config import settings

LOCAL_USER = "00000000-0000-0000-0000-000000000001"


@dataclass(frozen=True)
class Actor:
    id: str
    token: str = ""


def current_actor(request: Request, authorization: str = Header(default="")) -> Actor:
    if settings.data_backend == "local":
        return Actor(LOCAL_USER)
    if request.method=='GET' and request.url.path.endswith('/audio') and request.query_params.get('ticket'):
        from app.media_tickets import verify
        try:return Actor(verify(request.query_params['ticket'],request.url.path.split('/')[-2]))
        except Exception:raise HTTPException(401,'Playback link expired; sign in and reopen the recording.') from None
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise HTTPException(503, "Cloud authentication is not configured.")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please sign in to continue.")
    token=authorization[7:]
    try:
        response=httpx.get(settings.supabase_url.rstrip("/")+"/auth/v1/user",headers={"apikey":settings.supabase_publishable_key,"Authorization":"Bearer "+token},timeout=10)
        if response.status_code in {401,403}:
            raise HTTPException(401,"Your session has expired. Please sign in again.")
        response.raise_for_status()
        user=response.json()
        if user.get("is_anonymous"):
            raise HTTPException(401,"A verified account is required.")
        return Actor(str(UUID(user["id"])),token)
    except HTTPException:
        raise
    except (ValueError,KeyError):
        raise HTTPException(401,"Invalid authentication response.") from None
    except httpx.HTTPError:
        raise HTTPException(503,"Sign-in service is temporarily unavailable. Please retry later.") from None
