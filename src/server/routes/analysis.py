"""
Analysis Routes for LIVC

Endpoint for video analysis with AI/ML models.
Enhanced with audio profiling for 4-phase pipeline.
"""
import json
import traceback
from pathlib import Path

from fastapi import APIRouter, HTTPException

from src.server.config import (
    INPUT_DIR, logger, manager, find_project_video, resolve_project_path
)
from src.core.engine_manager import get_engines
from src.cv.analyzer import VideoLoader, TechnicalAnalyzer
from src.cv.frame_analyzer import FrameAnalyzer
from src.cv.audio_analyzer import AudioAnalyzer
from src.models.shot import Shot
from src.utils.cache import CacheManager
from src.ml.yolo_detector import get_yolo_detector
from src.constants import MIN_SCENE_DURATION

router = APIRouter()

# Per-project cache manager
cache = CacheManager(str(INPUT_DIR))


@router.post("/analyze/{filename:path}")
async def analyze_video(filename: str):
    """
    Phase 1: Deep Analysis
    
    Analyzes video with AI/ML models including:
    - Scene detection
    - Visual quality scoring
    - Intent classification
    - YOLO object detection
    - Audio profiling (silence, energy)
    
    All results cached in project's .livc_cache/ folder.
    """
    from src.server.routes.projects import project_manager
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project selected")

    project_root = Path(project_manager.active_project.source_path)
    # Re-init cache for this project
    cache = CacheManager(str(resolve_project_path(project_root, ".livc_cache")))
    
    file_path = find_project_video(project_root, filename)
    
    engines = get_engines()
    
    # Ensure engines are initialized
    if not engines.initialized:
        logger.info("Initializing AI Engines...")
        # Use project cache dir or global models dir? 
        # For now, use global models dir from config or default. 
        # EngineManager expects a Path for models.
        from src.server.config import MODELS_DIR
        engines.initialize(MODELS_DIR)

    audio_analyzer = AudioAnalyzer()
    
    try:
        await manager.broadcast({"type": "progress", "message": f"Analyzing {filename}"})
        
        # 1. Scene Detection
        scenes = engines.scene_detector.detect_scenes(file_path)
        if not scenes:
            loader = VideoLoader(file_path)
            meta = loader.get_metadata()
            scenes = [(0.0, meta["frame_count"] / meta["fps"])]
            loader.close()
        
        # 2. Analyze with Enhanced Frame Scoring + Audio
        shots = []
        loader = VideoLoader(file_path)
        frame_analyzer = FrameAnalyzer()
        
        total_scenes = len(scenes)
        for idx, (start, end) in enumerate(scenes):
            if (end - start) < MIN_SCENE_DURATION:
                continue
            
            # Skip poor quality scenes
            if frame_analyzer.should_skip_scene(file_path, start, end):
                logger.debug(f"Skipping poor quality scene {start:.1f}-{end:.1f}")
                continue
            
            # Get best frames for analysis
            best_frames, frame_scores = frame_analyzer.get_best_frames_in_scene(
                file_path, start, end, 3
            )
            
            if not best_frames:
                continue
            
            best_frame = best_frames[0]
            frame_quality = frame_scores[0]
            
            # GPU Inference
            emb = engines.vision.encode_frames([best_frame])
            aes = engines.aesthetic.score(emb).item()
            ints = engines.intent.classify(emb)[0]
            tech = TechnicalAnalyzer.analyze_frame(best_frame)
            
            # YOLO Object Detection
            yolo_tags = []
            dominant_object = None
            try:
                yolo = get_yolo_detector()
                yolo_result = yolo.analyze_frame(best_frame)
                yolo_tags = yolo_result.get("tags", [])
                dominant_object = yolo_result.get("dominant_object")
            except Exception as yolo_err:
                logger.warning(f"YOLO detection skipped: {yolo_err}")
            
            # Audio profiling for this scene/clip
            audio_profile = None
            try:
                profile = audio_analyzer.analyze_video_audio(file_path, start, end)
                audio_profile = profile.to_dict()
            except Exception as audio_err:
                logger.warning(f"Audio analysis skipped: {audio_err}")
            
            creation_time = file_path.stat().st_ctime
            combined_score = (aes * 0.7) + (frame_quality * 0.3)
            
            shot = Shot(
                video_path=str(file_path),
                start=start,
                end=end,
                aesthetic_score=combined_score,
                intent_scores=ints,
                technical_score=tech["blur_score"],
                creation_time=creation_time,
                yolo_tags=yolo_tags,
                dominant_object=dominant_object,
                audio_profile=audio_profile
            )
            shots.append(shot.to_dict())
            
            if idx % 5 == 0:
                await manager.broadcast({
                    "type": "progress",
                    "message": f"Analyzing {filename}",
                    "percent": int((idx / total_scenes) * 100)
                })
        
        loader.close()
        cache.set(file_path, "shots", shots)
        
        # Export analysis to local project file
        _save_project_file(file_path, shots)
        
        await manager.broadcast({
            "type": "complete",
            "message": f"Analysis complete for {filename}"
        })
        return {"status": "success", "shots_found": len(shots)}
        
    except Exception as e:
        logger.error(f"Analysis Failed: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


def _save_project_file(file_path: Path, shots: list):
    """Save analysis results to local project JSON file."""
    try:
        project_file = resolve_project_path(file_path.parent, "livc_project.json")
        project_data = {}
        
        if project_file.exists():
            try:
                with open(project_file, 'r') as f:
                    project_data = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.debug(f"Project file corrupted, creating new: {e}")
        
        # Simplify shots for human readability
        readable_shots = []
        for s in shots:
            readable_shots.append({
                "range": [round(s['start'], 2), round(s['end'], 2)],
                "duration": round(s['end'] - s['start'], 2),
                "score": round(s['aesthetic_score'], 2),
                "intents": {k: round(v, 2) for k, v in s['intent_scores'].items() if v > 0.2},
                "yolo_tags": s.get('yolo_tags', []),
                "creation_time": s.get('creation_time', 0)
            })
        
        project_data[file_path.name] = {
            "last_analyzed": str(file_path.stat().st_ctime),
            "shot_count": len(shots),
            "scenes": readable_shots
        }
        
        with open(project_file, 'w') as f:
            json.dump(project_data, f, indent=2, sort_keys=True)
        
        logger.info(f"Updated project config at {project_file}")
        
    except Exception as e:
        logger.error(f"Failed to update project file: {e}")
