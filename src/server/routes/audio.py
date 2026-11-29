"""
Audio Routes for LIVC

Endpoint for audio file uploads.
"""
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, File, UploadFile, Form

from src.server.config import logger, resolve_project_path
from src.constants import AUDIO_CHUNK_SIZE
from src.core.project_manager import project_manager

router = APIRouter()


@router.post("/upload/audio")
async def upload_audio(file: UploadFile = File(...), folder: str = Form("")):
    """
    Uploads an audio file for use in the timeline.
    Saves to project-local .livc/uploads folder.
    """
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="Select a project before uploading audio.")
    root = Path(project_manager.active_project.source_path)
    project_dir = resolve_project_path(root, folder if folder != "Root" else "")
    upload_dir = resolve_project_path(root, project_dir / ".livc" / "uploads")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".aac", ".aif", ".aiff", ".flac", ".m4a", ".mp3", ".mp4", ".ogg", ".opus", ".wav", ".webm", ".wma"}:
        raise HTTPException(status_code=400, detail="Select a supported audio file.")
    file_path = upload_dir / f"{uuid4().hex}{suffix}"
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
        with file_path.open("xb") as f:
            while content := await file.read(AUDIO_CHUNK_SIZE):
                f.write(content)
        
        return {"path": str(file_path.absolute())}
        
    except OSError:
        logger.exception("Audio upload could not be saved.")
        raise HTTPException(status_code=500, detail="Audio upload could not be saved.") from None
