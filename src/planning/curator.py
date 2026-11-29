"""
Curator Facade for LIVC

This module provides backward compatibility with the original Curator API.
All logic has been refactored into:
    - src.models.shot (Shot class)
    - src.models.cooking_stage (CookingStage enum)
    - src.curation.* (filtering, sorting, theme_detection, timeline)
    - src.algorithms.* (duration_allocation, narrative_arc)
"""
import logging
from typing import List, Dict, Optional

# Re-export Shot for backward compatibility
from src.models.shot import Shot, MODEL_INTENT_TO_ROLE
from src.models.cooking_stage import CookingStage, STAGE_DURATION_WEIGHTS

# Import new modular components
from src.curation.filtering import CandidateFilter
from src.curation.sorting import NarrativeSorter, ChronologicalSorter
from src.curation.theme_detection import ThemeDetector
from src.curation.timeline import TimelineGenerator
from src.constants import MIN_AESTHETIC_SCORE, MIN_DURATION

logger = logging.getLogger("LIVC.Curator")

# Re-export for backward compatibility
__all__ = [
    "Shot",
    "Curator",
    "CookingStage",
    "STAGE_DURATION_WEIGHTS",
    "MODEL_INTENT_TO_ROLE",
]


class Curator:
    """
    Facade for backward compatibility with original Curator API.
    
    Delegates to modular components:
        - CandidateFilter: Shot filtering
        - ThemeDetector: Theme detection
        - NarrativeSorter/ChronologicalSorter: Shot ordering
        - TimelineGenerator: Full pipeline orchestration
    """
    
    def __init__(
        self,
        min_aesthetic_score: float = MIN_AESTHETIC_SCORE,
        min_duration: float = MIN_DURATION
    ):
        self.min_aesthetic_score = min_aesthetic_score
        self.min_duration = min_duration
        
        # Initialize modular components
        self._filter = CandidateFilter(min_aesthetic_score, min_duration)
        self._theme_detector = ThemeDetector()
        self._narrative_sorter = NarrativeSorter()
        self._chrono_sorter = ChronologicalSorter()
        self._timeline_gen = TimelineGenerator(
            candidate_filter=self._filter,
            theme_detector=self._theme_detector,
            narrative_sorter=self._narrative_sorter,
            chronological_sorter=self._chrono_sorter
        )
    
    def detect_project_theme(self, shots: List[Shot]) -> str:
        """
        Analyzes YOLO tags and intents to determine the Project Theme.
        
        Delegates to ThemeDetector.
        """
        return self._theme_detector.detect(shots)
    
    def filter_candidates(self, shots: List[Shot]) -> List[Shot]:
        """
        Filters out shots that are too short or too ugly.
        
        Delegates to CandidateFilter.
        """
        return self._filter.filter(shots)
    
    def generate_timeline(
        self,
        shots: List[Shot],
        target_duration: float = 60.0,
        style: str = "auto",
        toggles: Optional[Dict] = None,
        audio_path: str = None
    ) -> List[Shot]:
        """
        Generates a timeline using the LIVC Curation Constitution.
        
        Delegates to TimelineGenerator.
        """
        return self._timeline_gen.generate(
            shots, target_duration, style, toggles, audio_path
        )
    
    def sort_chronological(self, shots: List[Shot]) -> List[Shot]:
        """
        Sort shots by creation time.
        
        Delegates to ChronologicalSorter.
        """
        return self._chrono_sorter.sort(shots)
    
    def smart_sort(self, shots: List[Shot], theme: str = "GENERAL") -> List[Shot]:
        """
        Narrative order with theme-specific arcs.
        
        Delegates to NarrativeSorter.
        """
        return self._narrative_sorter.sort(shots, theme)
    
    def _slice_shot(self, shot: Shot, target_duration: float) -> Shot:
        """
        Creates a sub-clip of EXACTLY target_duration.
        
        Uses NarrativeArcBuilder logic internally.
        """
        from src.algorithms.narrative_arc import NarrativeArcBuilder
        builder = NarrativeArcBuilder()
        return builder._slice_shot(shot, target_duration)
    
    def _select_best_shot(self, candidates: List[Shot], intent: str) -> Optional[Shot]:
        """Legacy Helper (kept for backward compatibility)."""
        return None
