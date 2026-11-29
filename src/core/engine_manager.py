import logging
from pathlib import Path
from typing import Optional

from src.cv.scene_detector import SceneDetector
from src.ml.vision_engine import VisionEngine
from src.ml.aesthetic import AestheticScorer
from src.ml.intent import IntentClassifier

logger = logging.getLogger("LIVC.EngineManager")

class EngineManager:
    _instance = None
    
    def __init__(self):
        self.scene_detector: Optional[SceneDetector] = None
        self.vision: Optional[VisionEngine] = None
        self.aesthetic: Optional[AestheticScorer] = None
        self.intent: Optional[IntentClassifier] = None
        self.initialized = False

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = EngineManager()
        return cls._instance

    def initialize(self, models_dir: Path):
        if self.initialized:
            return

        logger.info("Initializing EngineManager...")
        try:
            self.scene_detector = SceneDetector()
            self.vision = VisionEngine() # Heavy: Loads OpenCLIP to GPU
            self.aesthetic = AestheticScorer(models_dir) # Downloads weights if needed
            self.intent = IntentClassifier(self.vision)
            self.initialized = True
            logger.info("Engines ready.")
        except Exception as e:
            logger.critical(f"Failed to initialize engines: {e}")
            raise

# Global accessor
def get_engines() -> EngineManager:
    return EngineManager.get_instance()
