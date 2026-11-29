"""
Shared Server Configuration for LIVC

Common imports, paths, and utilities shared across route modules.
"""
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

from fastapi import HTTPException, WebSocket
from pydantic import BaseModel

# Setup Logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("LIVC.Server")

# Configuration paths
ROOT_DIR = Path(__file__).parent.parent.parent
INPUT_DIR = ROOT_DIR / "input_videos"
OUTPUT_DIR = ROOT_DIR / "output_videos"
MODELS_DIR = ROOT_DIR / "models"
CACHE_DIR = ROOT_DIR / ".cache"


def resolve_project_path(root: Path, path: str | Path = "") -> Path:
    """Resolve a path without leaving the selected project directory."""
    root = root.resolve()
    try:
        target = (root / path).resolve()
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid project path.") from None
    if not target.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Select a path inside the project folder.")
    return target


def find_project_video(root: Path, filename: str) -> Path:
    target = resolve_project_path(root, filename)
    if target.is_file() and target.suffix.lower() in {".mp4", ".mov"}:
        return target
    if filename and Path(filename).name == filename:
        for candidate in root.rglob("*"):
            if candidate.name == filename and candidate.is_file():
                candidate = resolve_project_path(root, candidate)
                if candidate.suffix.lower() in {".mp4", ".mov"}:
                    return candidate
    raise HTTPException(status_code=404, detail="Video not found in the project folder.")


# Request/Response Models
class VideoItem(BaseModel):
    """Represents a video file in the workspace."""
    filename: str
    size_mb: float
    status: str = "unprocessed"
    folder: str = ""
    max_score: float = 0.0


class CurationRequest(BaseModel):
    """Request model for curation endpoints."""
    duration: float = 60.0
    style: str = "auto"
    folder: str = ""  # Optional folder filter
    toggles: Dict[str, bool] = {}  # hook_mode, intro_mode, highlight_mode, etc.
    audio_path: Optional[str] = None  # Background music file path
    aspect_ratio: str = "16:9"  # Target aspect ratio
    # Silence toggle: "off" = keep audio, "mute_all" = remove all audio, "remove_silent" = cut silent parts
    silence_mode: str = "off"
    # Beat sync: "off" = disabled, "shake" = screen shake on beats, "scene_cut" = cut to next scene on beat
    beat_sync_mode: str = "off"
    # Crop fit: True = fill (crop), False = contain (letterbox)
    crop_fit: bool = True

    # New Slider Fields
    min_duration: float = 1.0
    aesthetic_score: float = 4.0


class TimelineRequest(BaseModel):
    """Request model for timeline operations."""
    shots: List[Dict[str, Any]]
    output_filename: str = "curated_video.mp4"
    audio_path: Optional[str] = None
    # Silence toggle: "off" = keep audio, "mute_all" = remove all audio, "remove_silent" = cut silent parts
    silence_mode: str = "off"
    aspect_ratio: str = "16:9"
    # Beat sync: "off" = disabled, "shake" = screen shake on beats, "scene_cut" = cut to next scene on beat
    beat_sync_mode: str = "off"
    # Crop fit: True = fill (crop), False = contain (letterbox)
    crop_fit: bool = True
    # Feature toggles (stabilization, color_grade, etc.)
    toggles: Dict[str, bool] = {}


# WebSocket Connection Manager
class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict):
        """Broadcast message to all connected clients."""
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass  # Ignore dead connections


# Shared manager instance
manager = ConnectionManager()
