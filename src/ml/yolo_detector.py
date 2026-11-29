"""
YOLO Object Detector - Semantic understanding of video frames.
Uses YOLOv8-nano for fast, local inference.
"""
import torch
import logging
from typing import List, Dict, Optional
from pathlib import Path
import numpy as np
from src.constants import DEFAULT_YOLO_CONFIDENCE

logger = logging.getLogger("LIVC.YOLO")

# Theme-relevant object categories (COCO class names)
THEME_CATEGORIES = {
    "FOOD": [
        "cake", "pizza", "sandwich", "bowl", "cup", "fork", "knife", "spoon",
        "bottle", "wine glass", "banana", "apple", "orange", "broccoli",
        "carrot", "hot dog", "donut"
    ],
    "ACTION": [
        "sports ball", "skateboard", "surfboard", "tennis racket", "baseball bat",
        "bicycle", "motorcycle", "snowboard", "skis", "frisbee"
    ],
    "PET": [
        "cat", "dog", "bird", "horse", "sheep", "cow", "elephant", "bear",
        "zebra", "giraffe"
    ],
    "PERSON": ["person"],
    "VEHICLE": [
        "car", "truck", "bus", "train", "airplane", "boat", "motorcycle", "bicycle"
    ],
}


class YOLODetector:
    """
    YOLOv8 wrapper for detecting objects in video frames.
    Enables theme detection and subject-aware smart cropping.
    """
    
    def __init__(self, model_size: str = "n"):
        """
        Initialize YOLO detector.
        
        Args:
            model_size: 'n' (nano), 's' (small), 'm' (medium). 
                        Nano recommended for speed on consumer hardware.
        """
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = None
        self.model_size = model_size
        self._load_model()
    
    def _load_model(self):
        """Load YOLOv8 model (downloads automatically if not cached)."""
        try:
            from ultralytics import YOLO
            
            model_name = f"yolov8{self.model_size}.pt"
            logger.info(f"Loading YOLOv8-{self.model_size} on {self.device}...")
            
            self.model = YOLO(model_name)
            self.model.to(self.device)
            logger.info("YOLO detector ready.")
            
        except ImportError:
            logger.error("ultralytics not installed. Run: pip install ultralytics")
            raise
        except Exception as e:
            logger.error(f"Failed to load YOLO model: {e}")
            raise
    
    def cleanup(self):
        """Cleanup GPU memory and model references."""
        if self.model is not None:
            try:
                if hasattr(self.model, 'model'):
                    del self.model.model
                del self.model
                self.model = None
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                logger.info("YOLO detector cleaned up.")
            except Exception as e:
                logger.warning(f"Error during YOLO cleanup: {e}")
    
    def __del__(self):
        """Ensure cleanup on object destruction."""
        self.cleanup()
    
    def detect(self, frame: np.ndarray, conf_threshold: float = DEFAULT_YOLO_CONFIDENCE) -> List[Dict]:
        """
        Detect objects in a single frame.
        
        Args:
            frame: BGR numpy array (OpenCV format)
            conf_threshold: Minimum confidence threshold
            
        Returns:
            List of detections, each containing:
                - class: Object class name (e.g., "pizza", "person")
                - confidence: Detection confidence (0-1)
                - bbox: Bounding box [x1, y1, x2, y2]
                - center: Center point [x, y]
                - area: Bounding box area in pixels
        """
        if self.model is None:
            logger.warning("YOLO model not loaded")
            return []
        
        try:
            results = self.model(frame, verbose=False, conf=conf_threshold)
            
            detections = []
            for r in results:
                boxes = r.boxes
                for box in boxes:
                    cls_id = int(box.cls[0])
                    cls_name = self.model.names[cls_id]
                    conf = float(box.conf[0])
                    bbox = box.xyxy[0].cpu().numpy().tolist()  # [x1, y1, x2, y2]
                    
                    width = bbox[2] - bbox[0]
                    height = bbox[3] - bbox[1]
                    center_x = (bbox[0] + bbox[2]) / 2
                    center_y = (bbox[1] + bbox[3]) / 2
                    
                    detections.append({
                        "class": cls_name,
                        "confidence": conf,
                        "bbox": bbox,
                        "center": [center_x, center_y],
                        "area": width * height
                    })
            
            # Sort by area (largest first - likely main subject)
            detections.sort(key=lambda x: x["area"], reverse=True)
            return detections
            
        except Exception as e:
            logger.error(f"YOLO detection failed: {e}")
            return []
    
    def detect_batch(self, frames: List[np.ndarray], conf_threshold: float = DEFAULT_YOLO_CONFIDENCE) -> List[List[Dict]]:
        """
        Detect objects in multiple frames (batch processing).
        
        Args:
            frames: List of BGR numpy arrays
            conf_threshold: Minimum confidence threshold
            
        Returns:
            List of detection lists, one per frame
        """
        return [self.detect(frame, conf_threshold) for frame in frames]
    
    def get_dominant_subject(self, detections: List[Dict]) -> Optional[Dict]:
        """
        Get the most prominent subject for smart cropping.
        
        Priority order:
        1. Person (most common subject for vlogs/videos)
        2. Pet (dog, cat)
        3. Food items
        4. Largest detection (fallback)
        
        Args:
            detections: List of detections from detect()
            
        Returns:
            The most important detection, or None if no detections
        """
        if not detections:
            return None
        
        # Priority order for subject importance
        priority_classes = [
            "person",
            "dog", "cat",
            "pizza", "cake", "sandwich", "bowl",
            "car", "motorcycle", "bicycle"
        ]
        
        for priority_class in priority_classes:
            for det in detections:
                if det["class"] == priority_class:
                    return det
        
        # Fallback to largest detection
        return detections[0]
    
    def aggregate_tags(self, detections: List[Dict]) -> List[str]:
        """
        Get unique class names from detections.
        
        Args:
            detections: List of detections from detect()
            
        Returns:
            List of unique class names
        """
        return list(set(d["class"] for d in detections))
    
    def infer_theme(self, tags: List[str]) -> str:
        """
        Infer content theme from detected object tags.
        
        Args:
            tags: List of detected object class names
            
        Returns:
            Theme string: "FOOD", "ACTION", "PET", "VLOG", or "GENERAL"
        """
        if not tags:
            return "GENERAL"
        
        tag_set = set(tags)
        
        # Check theme overlap with priority scoring
        food_overlap = len(tag_set & set(THEME_CATEGORIES["FOOD"]))
        action_overlap = len(tag_set & set(THEME_CATEGORIES["ACTION"]))
        pet_overlap = len(tag_set & set(THEME_CATEGORIES["PET"]))
        
        # Theme detection with thresholds
        # Food theme if 2+ food items OR specific food markers
        if food_overlap >= 2 or any(t in tags for t in ["pizza", "cake", "donut"]):
            return "FOOD"
        
        # Action theme if any action item detected
        if action_overlap >= 1:
            return "ACTION"
        
        # Pet theme if any pet detected
        if pet_overlap >= 1:
            return "PET"
        
        # Vlog theme if person is dominant
        if "person" in tags:
            return "VLOG"
        
        return "GENERAL"
    
    def analyze_frame(self, frame: np.ndarray) -> Dict:
        """
        Complete analysis of a single frame.
        
        Args:
            frame: BGR numpy array
            
        Returns:
            Dict containing:
                - detections: Raw detection list
                - tags: Unique class names
                - dominant_object: Most important subject
                - inferred_theme: Content theme
        """
        detections = self.detect(frame)
        tags = self.aggregate_tags(detections)
        dominant = self.get_dominant_subject(detections)
        theme = self.infer_theme(tags)
        
        return {
            "detections": detections,
            "tags": tags,
            "dominant_object": dominant,
            "inferred_theme": theme
        }


# Singleton instance for reuse across the application
_detector_instance: Optional[YOLODetector] = None


def get_yolo_detector(model_size: str = "n") -> YOLODetector:
    """
    Get or create singleton YOLO detector instance.
    
    Args:
        model_size: 'n', 's', or 'm'
        
    Returns:
        YOLODetector instance
    """
    global _detector_instance
    
    if _detector_instance is None:
        _detector_instance = YOLODetector(model_size)
    
    return _detector_instance

def cleanup_yolo_detector():
    """Cleanup the singleton YOLO detector instance."""
    global _detector_instance
    
    if _detector_instance is not None:
        _detector_instance.cleanup()
        _detector_instance = None
