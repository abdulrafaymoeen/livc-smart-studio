"""
Timeline Routes for LIVC

Endpoints for timeline generation, rendering, sorting, and restoration.
"""
import traceback
from pathlib import Path

from fastapi import APIRouter, HTTPException

from src.server.config import (
    CurationRequest, TimelineRequest,
    logger, manager, find_project_video, resolve_project_path
)
from src.planning.curator import Curator, Shot
from src.assembly.composer import Composer
from src.utils.cache import CacheManager

router = APIRouter()


@router.post("/timeline/generate")
async def generate_timeline(req: CurationRequest):
    """
    Generates a timeline JSON but DOES NOT RENDER IT.
    For use with the interactive editor.
    """
    from src.server.routes.projects import project_manager
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project selected")

    project_root = Path(project_manager.active_project.source_path)
    cache = CacheManager(str(resolve_project_path(project_root, ".livc_cache")))
    
    all_shots = []
    # If req.folder is passed, assume it's relative to project root, unless it's "Root"
    search_dir = resolve_project_path(project_root, req.folder if req.folder != "Root" else "")
    
    video_files = list(search_dir.rglob("*.mp4")) + list(search_dir.rglob("*.mov"))

    for f in video_files:
        if not f.is_file() or not f.resolve().is_relative_to(project_root):
            continue
        cached = cache.get(f, "shots")
        if cached:
            for s in cached:
                all_shots.append(Shot(**{**s, "video_path": str(f.resolve())}))
    
    if not all_shots:
        raise HTTPException(status_code=400, detail=f"No analyzed videos found in {search_dir}.")

    # Save configuration
    config_path = resolve_project_path(project_root, search_dir / "render_config.json")
    try:
        import json
        
        config_data = {
            "duration": req.duration,
            "style": req.style,
            "toggles": req.toggles,
            "audio_path": req.audio_path
        }
        
        with open(config_path, "w") as f:
            json.dump(config_data, f, indent=2)
            
    except Exception as e:
        logger.warning(f"Failed to save project config: {e}")

    toggles = {**{"story_mode": True}, **(req.toggles or {})}
    curator = Curator()
    timeline = curator.generate_timeline(
        all_shots,
        target_duration=req.duration,
        style=req.style,
        toggles=toggles,
        audio_path=str(resolve_project_path(project_root, req.audio_path)) if req.audio_path else None
    )

    return [s.__dict__ for s in timeline]


@router.post("/timeline/render")
async def render_timeline(req: TimelineRequest):
    """
    Renders a specific list of shots (user edited timeline) into a video.
    """
    from src.server.routes.projects import project_manager
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project selected")
    
    project_root = Path(project_manager.active_project.source_path)

    if not req.shots:
        raise HTTPException(status_code=400, detail="Empty timeline.")
    
    timeline_shots = [Shot(**s) for s in req.shots]
    for shot in timeline_shots:
        shot.video_path = str(find_project_video(project_root, shot.video_path))
    
    await manager.broadcast({
        "type": "progress",
        "message": "Rendering custom timeline..."
    })
    
    # Determine output folder
    # We default to Project/Output
    target_dir = project_root / "Output"
    
    # Try to find subfolder based on shot path relative to project
    try:
        # Assuming first shot path is relative or absolute inside project
        first_path = Path(timeline_shots[0].video_path)
        # If absolute, make relative to project root
        if first_path.is_absolute():
            try:
                rel = first_path.relative_to(project_root)
            except ValueError:
                # If shot is outside project (shouldn't happen), just use root output
                rel = Path("")
        else:
            rel = first_path
            
        if rel.parent:
            target_dir = target_dir / rel.parent
            
    except (ValueError, AttributeError):
        pass
    
    target_dir = resolve_project_path(project_root, target_dir)
    output_name = req.output_filename or "timeline_render.mp4"
    if Path(output_name).name != output_name or any(c in output_name for c in "\\:") or Path(output_name).suffix.lower() != ".mp4":
        raise HTTPException(status_code=400, detail="Enter an MP4 filename without a directory.")
    resolve_project_path(target_dir, output_name)
    target_dir.mkdir(parents=True, exist_ok=True)
    composer = Composer(target_dir, aspect_ratio=req.aspect_ratio)
    
    # Validate audio path
    audio_path = req.audio_path
    if audio_path:
        audio_file = resolve_project_path(project_root, audio_path)
        audio_path = str(audio_file) if audio_file.is_file() else None
    
    try:
        out_file = composer.render(
            timeline_shots,
            output_filename=output_name,
            audio_path=audio_path,
            silence_mode=req.silence_mode,
            add_transitions=True,
            aspect_ratio=req.aspect_ratio,
            beat_sync_mode=req.beat_sync_mode,
            crop_fit=req.crop_fit,
            toggles=req.toggles
        )
        
        # Calculate relative URL relative to project Root (for /stream/{path})
        rel_url = out_file.relative_to(project_root).as_posix()
        
        await manager.broadcast({
            "type": "render_complete",
            "url": f"/api/stream/{rel_url}"
        })
        return {"status": "success", "video_url": f"/api/stream/{rel_url}"}
        
    except Exception as e:
        logger.error(f"Render failed: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail=f"Render Error: {str(e)}"
        )


@router.post("/timeline/autosort")
async def autosort_timeline(req: TimelineRequest):
    """
    Reorders the submitted timeline using AI Smart Sort.
    """
    shots_obj = [Shot(**s) for s in req.shots]
    curator = Curator()
    theme = curator.detect_project_theme(shots_obj)
    sorted_shots = curator.smart_sort(shots_obj, theme=theme)
    return [s.__dict__ for s in sorted_shots]


@router.get("/timeline/restore")
async def restore_timeline():
    """
    Returns ALL currently analyzed shots from the workspace.
    Used to restore state on page reload.
    """
    from src.server.routes.projects import project_manager
    if not project_manager.active_project:
        # Return empty list if no project, or error
        return []

    project_root = Path(project_manager.active_project.source_path)
    cache = CacheManager(str(resolve_project_path(project_root, ".livc_cache")))
    all_shots = []
    
    video_files = list(project_root.rglob("*.mp4")) + list(project_root.rglob("*.mov"))
    
    for f in video_files:
        if not f.is_file() or not f.resolve().is_relative_to(project_root):
            continue
        cached = cache.get(f, "shots")
        if cached:
            for s in cached:
                all_shots.append(Shot(**{**s, "video_path": str(f.resolve())}))
    
    # Sort chronologically
    all_shots.sort(key=lambda s: (
        s.creation_time or 0,
        s.video_path,
        s.start
    ))
    
    return [s.__dict__ for s in all_shots]


@router.get("/shots/{filename_part:path}")
async def get_shots_for_file(filename_part: str):
    """
    Retrieves analyzed shots for a specific file.
    Used for Live Timeline updates.
    """
    from src.server.routes.projects import project_manager
    if not project_manager.active_project:
         raise HTTPException(status_code=400, detail="No active project selected")

    project_root = Path(project_manager.active_project.source_path)
    cache = CacheManager(str(resolve_project_path(project_root, ".livc_cache")))
    found_file = find_project_video(project_root, filename_part)
    
    shots_data = cache.get(found_file, "shots")
    if not shots_data:
        return []
    
    return shots_data
