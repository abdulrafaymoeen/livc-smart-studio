"""
Theme Detection for LIVC

Detects the project theme (FOOD, ACTION, PET, VLOG, GENERAL) from YOLO tags and intent scores.
"""
import logging
from typing import List, TYPE_CHECKING

if TYPE_CHECKING:
    from src.models.shot import Shot

logger = logging.getLogger("LIVC.ThemeDetection")


# Theme-specific object categories
FOOD_TAGS = frozenset([
    "pizza", "cake", "sandwich", "bowl", "cup", "fork", "knife",
    "spoon", "bottle", "wine glass", "donut", "hot dog", "banana",
    "apple", "orange", "broccoli", "carrot", "dining table", "plate"
])

ACTION_TAGS = frozenset([
    "sports ball", "skateboard", "surfboard", "tennis racket",
    "baseball bat", "bicycle", "snowboard", "skis", "frisbee"
])

PET_TAGS = frozenset(["dog", "cat", "bird", "horse", "sheep", "cow"])


class ThemeDetector:
    """
    Detects content theme from YOLO tags and intent classifications.
    
    Priority: YOLO tags > Intent labels
    
    Themes:
        FOOD: Cooking videos, food content
        ACTION: Sports, activities, movement
        PET: Animal-focused content
        VLOG: Person-focused, daily life
        GENERAL: Fallback for ambiguous content
    """
    
    def detect(self, shots: List['Shot']) -> str:
        """
        Analyzes YOLO tags and intents to determine the Project Theme.
        
        Args:
            shots: List of Shot objects with yolo_tags and intent_scores
            
        Returns:
            Theme string: "FOOD", "ACTION", "PET", "VLOG", or "GENERAL"
        """
        if not shots:
            return "GENERAL"
        
        # Collect all YOLO tags across shots
        all_yolo_tags = []
        for s in shots:
            if hasattr(s, 'yolo_tags') and s.yolo_tags:
                all_yolo_tags.extend(s.yolo_tags)
        
        # If we have YOLO data, use it for theme detection
        if all_yolo_tags:
            theme = self._detect_from_yolo(all_yolo_tags, len(shots))
            if theme != "GENERAL":
                return theme
        
        # Fallback: Intent-based detection
        return self._detect_from_intents(shots)
    
    def _detect_from_yolo(self, tags: List[str], num_shots: int) -> str:
        """Detect theme from YOLO object tags."""
        tag_counts = {}
        for tag in tags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
        
        food_score = sum(tag_counts.get(t, 0) for t in FOOD_TAGS)
        action_score = sum(tag_counts.get(t, 0) for t in ACTION_TAGS)
        pet_score = sum(tag_counts.get(t, 0) for t in PET_TAGS)
        person_score = tag_counts.get("person", 0)
        
        # Threshold-based detection (lowered food threshold for cooking videos)
        if food_score >= 2 or any(t in tag_counts for t in ["pizza", "cake", "bowl", "plate"]):
            return "FOOD"
        if action_score >= 2:
            return "ACTION"
        if pet_score >= 2:
            return "PET"
        if person_score > num_shots * 0.5:
            return "VLOG"
        
        return "GENERAL"
    
    def _detect_from_intents(self, shots: List['Shot']) -> str:
        """Fallback: Detect theme from intent classifications."""
        intent_counts = {}
        total = 0
        
        for s in shots:
            best = s.get_best_intent()
            intent_counts[best] = intent_counts.get(best, 0) + 1
            total += 1
        
        if total == 0:
            return "GENERAL"
        
        # Food / Cooking intents
        food_score = (
            intent_counts.get("establishing", 0)
            + intent_counts.get("cooking", 0)
            + intent_counts.get("plated", 0)
        )
        if (food_score / total) > 0.3:
            return "FOOD"
        
        return "GENERAL"


# Singleton instance for convenience
_detector = None


def get_theme_detector() -> ThemeDetector:
    """Get or create singleton ThemeDetector instance."""
    global _detector
    if _detector is None:
        _detector = ThemeDetector()
    return _detector
