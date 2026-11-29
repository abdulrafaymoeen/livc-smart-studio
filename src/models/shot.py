"""
Shot Data Model for LIVC

Represents a video shot/segment with all its metadata, quality scores, and intent classification.
"""
import os
from typing import List, Dict, TYPE_CHECKING

from src.models.cooking_stage import CookingStage, STAGE_DURATION_WEIGHTS

# Canonical roles for narrative order. Slot order: INTRO → ESTABLISHING → PROCESS → TRANSITION → HERO → END.
# Model intents (from IntentClassifier) map to these roles only.
MODEL_INTENT_TO_ROLE: Dict[str, str] = {
    "intro": "INTRO",
    "establishing": "ESTABLISHING",
    "cooking": "PROCESS",
    "atmosphere": "PROCESS",
    "plated": "HERO",
    "end": "END",
}


class Shot:
    """
    Represents a video shot/segment with metadata and quality scores.
    
    Attributes:
        video_path: Path to the source video file
        start: Start time in seconds
        end: End time in seconds
        duration: Duration in seconds (end - start)
        aesthetic_score: Visual quality score (0-10)
        intent_scores: Dict of intent label -> score
        technical_score: Technical quality (blur, etc.)
        creation_time: File creation timestamp
        yolo_tags: Object detection tags
        dominant_object: Most prominent detected object
    """
    
    def __init__(self, 
                 video_path: str, 
                 start: float, 
                 end: float, 
                 aesthetic_score: float, 
                 intent_scores: Dict[str, float],
                 technical_score: float,
                 creation_time: float = 0.0,
                 yolo_tags: List[str] = None,
                 dominant_object: Dict = None,
                 audio_profile: Dict = None,
                 **kwargs):
        self.video_path = video_path
        self.start = start
        self.end = end
        self.duration = end - start
        self.aesthetic_score = aesthetic_score
        self.intent_scores = intent_scores
        self.technical_score = technical_score
        self.creation_time = creation_time
        self.yolo_tags = yolo_tags or []
        self.dominant_object = dominant_object
        self.audio_profile = audio_profile  # AudioProfile as dict
        self.used = False
        self.source = kwargs.get('source', None)
        
        # Normalize path for safer sorting
        self.filename = os.path.basename(video_path)
    
    @property
    def effective_duration(self) -> float:
        """Duration after silence removal (from audio_profile)."""
        if self.audio_profile and 'effective_duration' in self.audio_profile:
            return self.audio_profile['effective_duration']
        return self.duration
    
    @property
    def silence_regions(self) -> List:
        """Silence regions from audio_profile."""
        if self.audio_profile and 'silence_regions' in self.audio_profile:
            return self.audio_profile['silence_regions']
        return []

    def get_best_intent(self) -> str:
        """Returns the highest-scoring intent label."""
        if not self.intent_scores:
            return "cooking"  # safe default for narrative middle
        return max(self.intent_scores, key=self.intent_scores.get)

    def get_role(self) -> str:
        """
        Maps model intent (from IntentClassifier) to canonical narrative role.
        Uses only labels the model actually returns: intro, establishing, cooking, plated, atmosphere, end.
        """
        intent = self.get_best_intent()
        return MODEL_INTENT_TO_ROLE.get(intent, "PROCESS")
    
    def get_cooking_stage(self) -> CookingStage:
        """
        Detects cooking stage from YOLO tags and intent for FOOD theme narrative ordering.
        Stage detection priority: YOLO tags > Intent > Aesthetic heuristics
        """
        tags = set(t.lower() for t in self.yolo_tags) if self.yolo_tags else set()
        intent = self.get_best_intent()
        
        # PREP: Empty containers, setup items, no visible food
        prep_items = {'bowl', 'plate', 'cutting board', 'knife', 'spoon', 'fork', 'pot', 'pan'}
        raw_food = {'apple', 'banana', 'orange', 'carrot', 'broccoli', 'tomato', 'onion', 
                   'egg', 'meat', 'chicken', 'fish', 'vegetable', 'lettuce'}
        cooked_indicators = {'pizza', 'cake', 'sandwich', 'donut', 'hot dog', 'pasta', 'rice'}
        cooking_action = {'oven', 'stove', 'microwave', 'fire', 'steam', 'pot', 'pan'}
        
        has_prep_items = bool(tags & prep_items)
        has_raw_food = bool(tags & raw_food)
        has_cooked_food = bool(tags & cooked_indicators)
        has_person = 'person' in tags
        has_cooking_action = bool(tags & cooking_action)
        
        # HERO: High aesthetic + plated intent OR close-up food without person
        if intent == 'plated' and self.aesthetic_score >= 5.0:
            return CookingStage.HERO
        if has_cooked_food and not has_person and self.aesthetic_score >= 4.5:
            return CookingStage.HERO
        
        # PLATING: Person + finished food + utensils (arranging)
        if has_cooked_food and has_person and (has_prep_items or 'fork' in tags or 'spoon' in tags):
            return CookingStage.PLATING
        
        # COOKING: Person + heat source/cooking action
        if has_person and has_cooking_action:
            return CookingStage.COOKING
        if intent == 'cooking' or intent == 'atmosphere':
            return CookingStage.COOKING
        
        # INGREDIENTS: Raw food visible
        if has_raw_food:
            return CookingStage.INGREDIENTS
        
        # PREP: Just containers/utensils, no food
        if has_prep_items and not has_raw_food and not has_cooked_food:
            return CookingStage.PREP
        if intent == 'establishing' or intent == 'intro':
            return CookingStage.PREP
        
        return CookingStage.UNKNOWN
    
    @property
    def cooking_stage(self) -> CookingStage:
        """Cached cooking stage for FOOD theme ordering."""
        if not hasattr(self, '_cooking_stage'):
            self._cooking_stage = self.get_cooking_stage()
        return self._cooking_stage
    
    @property
    def stage_duration_weight(self) -> float:
        """Duration multiplier based on cooking stage."""
        return STAGE_DURATION_WEIGHTS.get(self.cooking_stage, 0.8)
    
    def to_dict(self) -> Dict:
        """Convert shot to dictionary for serialization."""
        return {
            'video_path': self.video_path,
            'start': self.start,
            'end': self.end,
            'aesthetic_score': self.aesthetic_score,
            'intent_scores': self.intent_scores,
            'technical_score': self.technical_score,
            'creation_time': self.creation_time,
            'yolo_tags': self.yolo_tags,
            'dominant_object': self.dominant_object,
            'audio_profile': self.audio_profile,
            'source': getattr(self, 'source', None), 
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Shot':
        """Create a Shot from a dictionary."""
        return cls(**data)
    
    def __repr__(self) -> str:
        return f"Shot({self.filename}, {self.start:.1f}s-{self.end:.1f}s, aes={self.aesthetic_score:.2f})"
