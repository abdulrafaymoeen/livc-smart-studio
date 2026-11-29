"""
Candidate Filtering for LIVC

Filters video shots based on quality thresholds and duration requirements.
"""
import logging
from typing import List, TYPE_CHECKING

from src.constants import MIN_AESTHETIC_SCORE, MIN_DURATION

if TYPE_CHECKING:
    from src.models.shot import Shot

logger = logging.getLogger("LIVC.Filtering")


class CandidateFilter:
    """
    Filters out shots that don't meet quality standards.
    
    Features:
    - Minimum duration filtering
    - Aesthetic score thresholds
    - Relative scoring (adapts to low-quality projects)
    - Intent-based rescue for borderline shots
    """
    
    def __init__(
        self,
        min_aesthetic_score: float = MIN_AESTHETIC_SCORE,
        min_duration: float = MIN_DURATION
    ):
        self.min_aesthetic_score = min_aesthetic_score
        self.min_duration = min_duration
    
    def filter(self, shots: List['Shot']) -> List['Shot']:
        """
        Filters out shots that are:
        - Too short
        - Too ugly (low aesthetic score)
        
        LIVC UPDATE: Relative Scoring
        If the entire project is "Bad" (low scores), we lower our standards
        so we don't return nothing.
        
        Args:
            shots: List of Shot objects to filter
            
        Returns:
            List of shots that pass quality thresholds
        """
        if not shots:
            return []
        
        # 1. Determine Project Standards
        max_score = max(s.aesthetic_score for s in shots)
        
        # Default strict threshold from User Slider
        threshold = self.min_aesthetic_score
        
        # LIVC V2 Logic:
        # If user sets High Quality (e.g. > 5.0), be STRICT.
        # If user sets Low/Medium Quality, allow Relative Rescue for bad footage.
        
        if self.min_aesthetic_score < 5.0 and max_score < (self.min_aesthetic_score + 1.0):
            # Only apply rescue if the requested quality wasn't "Premium"
            threshold = max(1.0, max_score - 1.5)
            logger.info(
                f"Project Low Quality Detected (Max: {max_score:.2f}). "
                f"Lowering threshold to {threshold:.2f} (Rescue Mode)"
            )
        else:
            logger.info(
                f"Using strict quality threshold: {threshold:.2f} "
                f"(Max available: {max_score:.2f})"
            )
        
        valid = []
        for shot in shots:
            # Skip too-short shots
            if shot.duration < self.min_duration:
                continue
            
            # Check aesthetic threshold with intent rescue
            if shot.aesthetic_score < threshold:
                # Check if it has any strong intent > 0.3 as a savior
                if max(shot.intent_scores.values()) < 0.3:
                    continue
            
            valid.append(shot)
        
        logger.info(f"Filtered {len(shots)} shots down to {len(valid)} candidates.")
        return valid
