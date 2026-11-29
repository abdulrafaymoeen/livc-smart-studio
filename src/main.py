import sys
import os
import logging
from pathlib import Path
import shutil
import numpy as np
import cv2

# Add src to path if needed
sys.path.append(str(Path(__file__).parent.parent))

from src.cv.analyzer import VideoLoader, TechnicalAnalyzer
from src.cv.scene_detector import SceneDetector
from src.ml.vision_engine import VisionEngine
from src.ml.aesthetic import AestheticScorer
from src.ml.intent import IntentClassifier
from src.planning.curator import Curator, Shot
from src.assembly.composer import Composer
from src.utils.cache import CacheManager
from src.constants import MIN_SCENE_DURATION

# Configure logging
try:
    from rich.logging import RichHandler
    logging.basicConfig(
        level="INFO",
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True)]
    )
except ImportError:
    logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("LIVC")

import argparse

def main():
    parser = argparse.ArgumentParser(description="LIVC - Local Intelligent Video Curator")
    parser.add_argument("--input", default="input_videos", help="Input directory")
    parser.add_argument("--output", default="output_videos", help="Output directory")
    parser.add_argument("--clear-cache", action="store_true", help="Clear analysis cache")
    parser.add_argument("--duration", type=float, default=60.0, help="Target video duration in seconds")
    args = parser.parse_args()

    # 1. Setup & Checks
    root_dir = Path(__file__).parent.parent
    
    # Resolve paths relative to root if not absolute
    input_dir = Path(args.input) if Path(args.input).is_absolute() else root_dir / args.input
    output_dir = Path(args.output) if Path(args.output).is_absolute() else root_dir / args.output
    models_dir = root_dir / "models"
    
    # Ensure dirs exist
    input_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    
    cache = CacheManager(cache_dir=str(root_dir / ".cache"))
    
    if args.clear_cache:
        logger.info("Clearing cache...")
        cache.clear()
    
    # 2. Initialize Engines
    logger.info("Initializing AI Engines...")
    try:
        scene_detector = SceneDetector()
        vision = VisionEngine()
        aesthetic = AestheticScorer(models_dir)
        intent = IntentClassifier(vision)
    except Exception as e:
        logger.critical(f"Engine initialization failed: {e}")
        return

    # 3. Process Inputs
    video_files = list(input_dir.glob("*.mp4")) + list(input_dir.glob("*.mov"))
    if not video_files:
        logger.warning(f"No video files found in {input_dir}. Please add some videos.")
        return

    all_shots = []

    for v_path in video_files:
        logger.info(f"Processing {v_path.name}...")
        
        # Check cache
        cached_shots = cache.get(v_path, "shots")
        if cached_shots:
            logger.info("Loaded analysis from cache.")
            for s in cached_shots:
                all_shots.append(Shot(**s))
            continue

        # New Analysis
        try:
            # Detect Scenes
            scenes = scene_detector.detect_scenes(v_path)
            logger.info(f"Scene detection result for {v_path.name}: {len(scenes)} scenes found")
            if not scenes: 
                logger.warning(f"No scenes detected in {v_path.name}, using fallback")
                # Fallback: Treat whole video as one scene
                with VideoLoader(v_path) as loader:
                    meta = loader.get_metadata()
                    duration = meta["frame_count"] / meta["fps"]
                    scenes = [(0.0, duration)]
                    logger.info(f"Using fallback scene: (0.0, {duration:.2f})")

            # Analyze Scenes
            video_shots = []
            with VideoLoader(v_path) as loader:
                for start, end in scenes:
                    if (end - start) < MIN_SCENE_DURATION: # Skip tiny fragments
                        continue
                        
                    # Sample middle frame
                    mid_point = (start + end) / 2
                    loader.cap.set(cv2.CAP_PROP_POS_MSEC, mid_point * 1000)
                    ret, frame = loader.cap.read()
                    
                    if not ret:
                        logger.warning(f"Could not read frame at {mid_point}s")
                        continue

                    # AI Analysis
                    emb = vision.encode_frames([frame])
                    aes_score = aesthetic.score(emb).item()
                    intents = intent.classify(emb)[0]
                    tech = TechnicalAnalyzer.analyze_frame(frame)
                    
                    shot_data = Shot(
                        video_path=str(v_path),
                        start=start,
                        end=end,
                        aesthetic_score=aes_score,
                        intent_scores=intents,
                        technical_score=tech["blur_score"]
                    )
                    video_shots.append(shot_data)
                    all_shots.append(shot_data)
            
            # Cache results
            shot_dicts = []
            for s in video_shots:
                d = s.__dict__.copy()
                shot_dicts.append(d)
            cache.set(v_path, "shots", shot_dicts)
            
        except Exception as e:
            logger.error(f"Failed to process {v_path.name}: {e}")
            continue

    if not all_shots:
        logger.error("No valid shots found.")
        return

    # 4. Curate
    logger.info(f"Curating from pool of {len(all_shots)} segments...")
    curator = Curator()
    timeline = curator.generate_timeline(all_shots, target_duration=args.duration)
    
    if not timeline:
        logger.warning("Curator produced empty timeline (requirements too strict?).")
        return

    # 5. Assemble
    logger.info("Assembling final video...")
    composer = Composer(output_dir)
    try:
        out_file = composer.render(timeline)
        logger.info(f"SUCCESS! Video saved to: {out_file}")
    except Exception as e:
        logger.error(f"Assembly failed: {e}")

if __name__ == "__main__":
    main()
