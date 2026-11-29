"""
Curation Routes for LIVC

Endpoint for video curation and rendering using new 4-phase pipeline.
"""
import traceback
from pathlib import Path

from fastapi import APIRouter, HTTPException

from src.server.config import (
    CurationRequest, logger, manager, resolve_project_path
)
from src.planning.curator import Curator, Shot
from src.planning.timeline_planner import create_timeline_plan
from src.assembly.render_validator import create_render_manifest
from src.assembly.composer import Composer
from src.utils.cache import CacheManager

router = APIRouter()


@router.post("/curate")
async def curator_endpoint(req: CurationRequest):
    """
    Curate and render videos based on AI analysis.
    
    Uses 4-phase pipeline:
    1. Load analyzed shots (from cache)
    2. Plan timeline (TimelinePlanner)
    3. Validate & prepare (RenderValidator)
    4. Render (Composer)
    """
    # Import locally to avoid circular imports if any, or verify path
    from src.server.routes.projects import project_manager

    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project selected")

    project_root = Path(project_manager.active_project.source_path)
    
    # Setup paths relative to project
    search_dir = resolve_project_path(project_root, req.folder if req.folder != "Root" else "")
    output_dir = resolve_project_path(project_root, "Output")
    audio_path = str(resolve_project_path(project_root, req.audio_path)) if req.audio_path else None
    
    # Initialize project-local cache
    cache = CacheManager(str(resolve_project_path(project_root, ".livc_cache")))

    # Gather analyzed shots
    all_shots = []
    # Search for video files
    video_files = list(search_dir.rglob("*.mp4")) + list(search_dir.rglob("*.mov"))

    for f in video_files:
        if not f.is_file() or not f.resolve().is_relative_to(project_root):
            continue
        cached = cache.get(f, "shots")
        if cached:
            for s in cached:
                all_shots.append(Shot(**{**s, "video_path": str(f.resolve())}))
    
    # ... (rest is logic, but we need to update output dir usage)
    
    if not all_shots:
        raise HTTPException(
            status_code=400,
            detail=f"No analyzed videos found in {search_dir}"
        )

    # Phase 2: Generate timeline with Curator
    toggles = {**{"story_mode": True}, **(req.toggles or {})}
    # Initialize with request params
    curator = Curator(
        min_aesthetic_score=req.aesthetic_score,
        min_duration=req.min_duration
    )
    timeline = curator.generate_timeline(
        all_shots,
        target_duration=req.duration,
        style=req.style,
        toggles=toggles
    )
    
    if not timeline:
        raise HTTPException(
            status_code=400,
            detail="Could not generate a valid timeline."
        )
    
    # Phase 2b: Create detailed timeline plan
    plan = create_timeline_plan(
        shots=timeline,
        target_duration=req.duration,
        silence_mode=req.silence_mode or "off",
        audio_path=audio_path,
        beat_sync_mode=req.beat_sync_mode or "off",
        toggles=toggles
    )
    
    await manager.broadcast({
        "type": "progress", 
        "message": f"Timeline planned: {len(plan.clips)} clips, ~{plan.total_duration:.1f}s"
    })
    
    # Render output config
    target_output_dir = resolve_project_path(output_dir, search_dir.relative_to(project_root))
    resolve_project_path(target_output_dir, "curated_video.mp4")
    target_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Save render configuration
    import json
    config_path = resolve_project_path(project_root, search_dir / "render_config.json")
    try:
        with open(config_path, "w") as f:
            json.dump(req.dict(), f, indent=2)
        logger.info(f"Saved render config to {config_path}")
    except Exception as e:
        logger.warning(f"Failed to save render config: {e}")
    
    await manager.broadcast({"type": "progress", "message": "Rendering video..."})
    composer = Composer(target_output_dir)
    
    try:
        out_file = composer.render(
            timeline,
            output_filename="curated_video.mp4",
            add_transitions=True,
            aspect_ratio=req.aspect_ratio,
            silence_mode=req.silence_mode,
            audio_path=audio_path,
            beat_sync_mode=req.beat_sync_mode,
            crop_fit=req.crop_fit
        )
        
        # Calculate relative path from PROJECT ROOT for the URL
        # The stream endpoint maps project_root / filename -> file
        # So we need filename = Output/curated_video.mp4
        
        rel_url = out_file.relative_to(project_root).as_posix()
        
        await manager.broadcast({
            "type": "render_complete",
            "url": f"/api/stream/{rel_url}"
        })
        return {"status": "success", "video_url": f"/api/stream/{rel_url}"}
        
    except Exception as e:
        traceback.print_exc()
        logger.error(f"Curation Failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Curation Error: {str(e)}"
        )
