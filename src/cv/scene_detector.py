from scenedetect import open_video, SceneManager
from scenedetect.detectors import ContentDetector, AdaptiveDetector
from pathlib import Path
import logging
from typing import List, Tuple
from src.constants import MIN_SCENE_LEN_FRAMES, SCENE_DETECTION_THRESHOLD

logger = logging.getLogger("LIVC.SceneDetector")

class SceneDetector:
    def __init__(self, threshold: float = SCENE_DETECTION_THRESHOLD, use_adaptive: bool = False):
        """
        Initialize scene detector.
        
        Args:
            threshold: ContentDetector threshold (lower = more sensitive, 20 is good default)
            use_adaptive: Whether to use AdaptiveDetector (currently broken, use False)
        
        Note: AdaptiveDetector was found to return 0 scenes on cooking videos.
              ContentDetector with threshold=20 properly detects ~12 scenes per video.
        """
        self.threshold = threshold
        self.use_adaptive = use_adaptive

    def detect_scenes(self, video_path: Path) -> List[Tuple[float, float]]:
        """
        Returns a list of (start_time, end_time) tuples in seconds.
        
        Uses ContentDetector by default (AdaptiveDetector was returning 0 scenes).
        """
        logger.info(f"Detecting scenes in {video_path.name} (detector={'adaptive' if self.use_adaptive else 'content'}, threshold={self.threshold})...")
        
        try:
            video = open_video(str(video_path))
            scene_manager = SceneManager()
            
            if self.use_adaptive:
                # NOTE: AdaptiveDetector was found to return 0 scenes on cooking videos
                # Keeping for reference but disabled by default
                scene_manager.add_detector(AdaptiveDetector(
                    adaptive_threshold=2.0,
                    min_scene_len=MIN_SCENE_LEN_FRAMES,
                    min_content_val=float(self.threshold),
                ))
            else:
                # ContentDetector works reliably for cooking/food videos
                # threshold=20 gives ~12 scenes per video (good balance)
                # threshold=15 gives more scenes, threshold=25 gives fewer
                scene_manager.add_detector(ContentDetector(
                    threshold=self.threshold,
                    min_scene_len=MIN_SCENE_LEN_FRAMES
                ))
            
            scene_manager.detect_scenes(video=video)
            
            scene_list = scene_manager.get_scene_list()
            
            # Convert FrameTimecodes to float seconds
            scenes_seconds = []
            for scene in scene_list:
                start, end = scene
                scenes_seconds.append((start.get_seconds(), end.get_seconds()))
                
            logger.info(f"Found {len(scenes_seconds)} scenes in {video_path.name}")
            return scenes_seconds
            
        except Exception as e:
            logger.error(f"Scene detection failed: {e}")
            return []

