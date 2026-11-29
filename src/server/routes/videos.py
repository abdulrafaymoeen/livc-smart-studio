"""
Video Routes for LIVC

Endpoints for listing, streaming, and thumbnailing videos.
"""
import traceback
from pathlib import Path

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.server.config import (
    VideoItem, INPUT_DIR, CACHE_DIR, logger, find_project_video, resolve_project_path
)
from src.utils.cache import CacheManager
from src.constants import THUMBNAIL_MAX_WIDTH
from src.core.project_manager import project_manager

router = APIRouter()


@router.get("/videos", response_model=list[VideoItem])
async def list_videos():
    """List all video files in the active project directory."""
    try:
        # Check active project
        if not project_manager.active_project:
            return []

        project_path = Path(project_manager.active_project.source_path)
        
        # Ensure input directory exists (it should, as per project creation)
        if not project_path.exists():
            return []
        
        videos = []
        # Use project-local cache
        cache = CacheManager(str(resolve_project_path(project_path, ".livc_cache")))
        
        # Recursive search for video files
        video_files = [
            f for f in project_path.rglob("*")
            if f.suffix.lower() in {".mp4", ".mov"} and f.is_file()
            and f.resolve().is_relative_to(project_path)
        ]
        
        # Sort by creation time (oldest first)
        video_files.sort(key=lambda f: f.stat().st_ctime)

        for f in video_files:
            max_score = 0.0
            status = "unprocessed"
            
            try:
                shots = cache.get(f, "shots")
                if shots:
                    status = "analyzed"
                    max_score = max((s.get("aesthetic_score", 0.0) for s in shots), default=0.0)
            except (KeyError, TypeError) as e:
                logger.debug(f"Cache read error for {f.name}: {e}")
            
            try:
                rel_path = f.relative_to(project_path)
            except ValueError:
                # File outside project path? unlikely if grabbed via rglob
                continue
            
            videos.append(VideoItem(
                filename=str(rel_path.as_posix()),
                size_mb=round(f.stat().st_size / (1024 * 1024), 2),
                status=status,
                folder=str(rel_path.parent.as_posix()) if rel_path.parent.name else "",
                max_score=round(max_score, 1)
            ))
        
        return videos
        
    except Exception as e:
        logger.warning(f"Error listing videos: {e}")
        logger.error(traceback.format_exc())
        return []


from src.models.shot import Shot
from src.models.cooking_stage import CookingStage

@router.get("/stats")
async def get_stats(folder: str = None):
    """
    Returns detailed duration stats for the UI to constrain sliders.
    """
    from src.constants import MIN_FRAME_QUALITY
    
    cache = CacheManager(str(CACHE_DIR))
    stats = {
        "total_duration": 0.0,
        "hero_duration": 0.0,
        "hook_duration": 0.0,
        "intro_duration": 0.0
    }
    
    if INPUT_DIR.exists():
        video_files = list(INPUT_DIR.rglob("*.mp4")) + list(INPUT_DIR.rglob("*.mov"))
        
        # Filter by folder if requested
        if folder:
             # Normalize folder path logic (folder is typically just the subfolder name)
             # video file parent folder name match
             video_files = [f for f in video_files if f.parent.name == folder]

        for f in video_files:
            cached_shots = cache.get(f, "shots")
            if cached_shots:
                for s_dict in cached_shots:
                    # Hydrate Shot object to use property logic
                    try:
                        shot = Shot.from_dict(s_dict)
                        dur = shot.end - shot.start
                        
                        if shot.aesthetic_score > MIN_FRAME_QUALITY:
                            stats["total_duration"] += dur
                            
                        # Categorical Stats
                        stage = shot.cooking_stage
                        
                        if stage in (CookingStage.HERO, CookingStage.PLATING):
                            stats["hero_duration"] += dur
                            
                        # Hook: High aesthetic or specific role? 
                        # Using heuristic: Aesthetic > 7.0 is usually Hook-worthy
                        if shot.aesthetic_score >= 7.0:
                            stats["hook_duration"] += dur
                            
                        # Intro: Prep or Intro intent
                        if stage == CookingStage.PREP or shot.get_role() == "INTRO":
                            stats["intro_duration"] += dur
                            
                    except Exception as e:
                        logger.debug(f"Stats calc failed for shot: {e}")
                        continue
    
    # Rounding
    for k in stats:
        stats[k] = round(stats[k], 1)
        
    return stats


@router.get("/config")
async def get_project_config(folder: str = ""):
    """
    Get saved project configuration (render_config.json).
    Returns saved toggles, duration, and other settings.
    """
    import json
    
    if not project_manager.active_project:
        return {}
    root = Path(project_manager.active_project.source_path)
    selected = resolve_project_path(root, folder if folder != "Root" else "")
    config_path = resolve_project_path(root, selected / "render_config.json")
    
    if config_path and config_path.exists():
        try:
            with open(config_path, "r") as f:
                config = json.load(f)
            return config
        except Exception as e:
            logger.warning(f"Failed to load config: {e}")
            return {}
    
    return {}  # No config exists yet


@router.get("/stream/{filename:path}")
async def stream_video(filename: str):
    """Stream a video file with proper Range header support."""
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project")
    
    project_path = Path(project_manager.active_project.source_path)
    file_path = find_project_video(project_path, filename)
    
    # Check file size - 416 happens when file is empty or still being written
    file_size = file_path.stat().st_size
    if file_size == 0:
        raise HTTPException(status_code=416, detail="File is empty or still being written")
    
    # Use stat_result for proper Range header handling
    return FileResponse(
        file_path, 
        media_type="video/mp4",
        stat_result=file_path.stat()  # Enables proper Range header handling
    )


@router.get("/thumbnail/{filename:path}")
async def get_thumbnail(filename: str):
    """Get or generate a thumbnail for a video."""
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project")
    
    project_path = Path(project_manager.active_project.source_path)
    file_path = find_project_video(project_path, filename)

    # Use CacheManager to get project-local path
    cache = CacheManager(str(resolve_project_path(project_path, ".livc_cache")))
    thumb_path = resolve_project_path(project_path, cache.get_thumbnail_path(file_path, time_offset=0.0))
    
    if thumb_path.exists():
        try:
            return FileResponse(thumb_path, media_type="image/jpeg")
        except RuntimeError:
            pass
    
    logger.info(f"Generating thumbnail for {filename}")
    
    # Generate thumbnail
    cap = cv2.VideoCapture(str(file_path))
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    target_sec = min(5.0, duration / 2)
    
    cap.set(cv2.CAP_PROP_POS_MSEC, target_sec * 1000)
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        raise HTTPException(status_code=500, detail="Could not capture frame")
    
    # Resize for thumbnail
    h, w = frame.shape[:2]
    aspect = w / h
    new_w = THUMBNAIL_MAX_WIDTH
    new_h = int(new_w / aspect)
    frame = cv2.resize(frame, (new_w, new_h))
    
    # Save to cache (Project Local)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(thumb_path), frame)
    
    return FileResponse(thumb_path, media_type="image/jpeg")


@router.get("/scene_thumbnail/{filename:path}")
async def get_scene_thumbnail(filename: str, start: float = 0.0):
    """
    Get or generate a thumbnail for a specific scene in a video.
    """
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project")
    
    project_path = Path(project_manager.active_project.source_path)
    file_path = find_project_video(project_path, filename)

    # Round to 2 decimal places for consistent cache hits
    start = round(start, 2)
    
    # Use CacheManager to get project-local path
    cache = CacheManager(str(resolve_project_path(project_path, ".livc_cache")))
    thumb_path = resolve_project_path(project_path, cache.get_thumbnail_path(file_path, time_offset=start))
    
    if thumb_path.exists():
        return FileResponse(thumb_path, media_type="image/jpeg")
    
    logger.info(f"Generating scene thumbnail for {filename} at {start:.2f}s")
    
    # Generate thumbnail at scene start time
    cap = cv2.VideoCapture(str(file_path))
    target_ms = (start + 0.5) * 1000
    cap.set(cv2.CAP_PROP_POS_MSEC, target_ms)
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        raise HTTPException(status_code=500, detail="Could not capture frame")
    
    # Resize for thumbnail
    h, w = frame.shape[:2]
    aspect = w / h
    new_w = THUMBNAIL_MAX_WIDTH
    new_h = int(new_w / aspect)
    frame = cv2.resize(frame, (new_w, new_h))
    
    # Save to cache
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(thumb_path), frame)
    
    return FileResponse(thumb_path, media_type="image/jpeg")
