"""Health, version, and fail-closed release controls for the current local pilot."""
import secrets
import shutil
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import engine

router = APIRouter()

# These are implementation gaps, not configurable claims of readiness.
PRODUCTION_BLOCKERS = ["hosted_staging_acceptance", "native_odia_acceptance_evidence", "browser_upload_resume", "long_recording_failure_and_load_acceptance"]


def dependency_checks() -> dict[str, bool]:
    checks = {"database": False, "storage": False, "ffmpeg": bool(shutil.which("ffmpeg")), "ffprobe": bool(shutil.which("ffprobe"))}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass
    probe = settings.data_dir / f".health-{uuid4().hex}"
    try:
        probe.write_bytes(b"ready")
        checks["storage"] = probe.read_bytes() == b"ready"
    except OSError:
        pass
    finally:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            checks["storage"] = False
    return checks


@router.get("/health/live")
async def live():
    return {"status": "alive"}


@router.get("/health/ready")
def ready():
    available = all(dependency_checks().values()) and settings.app_env != "production"
    return JSONResponse({"status": "ready" if available else "not_ready"}, status_code=200 if available else 503)


@router.get("/health/dependencies")
def dependencies(authorization: str = Header(default="")):
    expected = "Bearer " + settings.operator_token
    if not settings.operator_token or not secrets.compare_digest(authorization, expected):
        raise HTTPException(401, "Operator authentication required")
    return {"checks": dependency_checks(), "production_blockers": PRODUCTION_BLOCKERS}


@router.get("/api/v1/version")
def version():
    return {"service": "katharupustaka", "version": "0.2.0", "commit": settings.release_commit, "environment": settings.app_env}


@router.get("/api/v1/service-status")
def service_status():
    return {"mode": "cloud_preview" if settings.data_backend=='supabase' else "local_pilot", "public_release_ready": False, "transcription": "configured_not_validated" if settings.sarvam_api_key else "not_configured", "publishing": "epub_docx_browser_pdf", "registration": "supabase_email" if settings.data_backend=='supabase' else "not_available"}
