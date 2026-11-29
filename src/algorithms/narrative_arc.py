"""
Narrative Arc Builder for LIVC

Constructs story arcs by extracting specialized segments (hook, intro) and
assembling the final timeline.
"""
import logging
from typing import List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from src.models.shot import Shot

logger = logging.getLogger("LIVC.NarrativeArc")


class NarrativeArcBuilder:
    """
    Builds narrative arc by extracting specialized segments.
    
    Features:
    - Hook extraction (high-impact opener)
    - Intro extraction (context/establishing)
    - Story pool management
    """
    
    def extract_hook(
        self,
        shots: List['Shot'],
        duration: float = 2.0,
        allow_reuse: bool = False
    ) -> Tuple[Optional['Shot'], List['Shot']]:
        """
        Extract the best hook shot (high-energy opener).
        
        Args:
            shots: Pool of available shots
            duration: Target hook duration
            allow_reuse: Whether to allow hook shot in story pool
            
        Returns:
            Tuple of (hook_shot, remaining_pool)
        """
        if not shots:
            return None, shots
        
        # Find highest aesthetic score
        candidates = sorted(shots, key=lambda s: s.aesthetic_score, reverse=True)
        best = candidates[0]
        
        # Create trimmed hook
        hook = self._slice_shot(best, duration)
        
        # Update pool
        remaining = list(shots)
        if not allow_reuse:
            remaining.remove(best)
            logger.info(f"Hook Mode: Selected {best.filename} as opener (unique).")
        else:
            logger.info(f"Hook Mode: Selected {best.filename} as opener (reuse allowed).")
        
        return hook, remaining
    
    def extract_intro(
        self,
        shots: List['Shot'],
        duration: float = 3.0
    ) -> Tuple[Optional['Shot'], List['Shot']]:
        """
        Extract the best intro/establishing shot.
        
        Args:
            shots: Pool of available shots
            duration: Target intro duration
            
        Returns:
            Tuple of (intro_shot, remaining_pool)
        """
        if not shots:
            return None, shots
        
        # Prefer INTRO/ESTABLISHING roles
        intro_candidates = [
            s for s in shots 
            if s.get_role() in ("INTRO", "ESTABLISHING")
        ]
        
        # Fallback to any shot
        if not intro_candidates:
            intro_candidates = shots
        
        # Sort by aesthetic score
        intro_candidates.sort(key=lambda s: s.aesthetic_score, reverse=True)
        best = intro_candidates[0]
        
        # Create trimmed intro
        intro = self._slice_shot(best, duration)
        
        # Update pool
        remaining = list(shots)
        if best in remaining:
            remaining.remove(best)
        
        logger.info(f"Intro Mode: Selected {best.filename} as context.")
        return intro, remaining
    
    def assemble_timeline(
        self,
        hook: Optional['Shot'],
        intro: Optional['Shot'],
        story: List['Shot']
    ) -> List['Shot']:
        """
        Assemble final timeline: Hook → Intro → Story.
        
        Args:
            hook: Optional hook shot
            intro: Optional intro shot
            story: List of story shots
            
        Returns:
            Complete timeline
        """
        timeline = []
        if hook:
            timeline.append(hook)
        if intro:
            timeline.append(intro)
        timeline.extend(story)
        
        logger.info(f"Narrative Assembly Complete: {len(timeline)} shots.")
        return timeline
    
    def _slice_shot(self, shot: 'Shot', target_duration: float) -> 'Shot':
        """
        Creates a sub-clip of EXACTLY target_duration (or shot.duration if smaller).
        
        Tries to find the 'best window' using center crop approach.
        """
        from src.models.shot import Shot
        
        if shot.duration <= target_duration:
            return shot
        
        # Center crop approach
        midpoint = shot.start + (shot.duration / 2.0)
        new_start = midpoint - (target_duration / 2.0)
        
        # Clamp bounds
        if new_start < shot.start:
            new_start = shot.start
        
        new_end = new_start + target_duration
        if new_end > shot.end:
            new_end = shot.end
            new_start = new_end - target_duration
            if new_start < shot.start:
                new_start = shot.start
                new_end = shot.start + target_duration
        
        return Shot(
            video_path=shot.video_path,
            start=new_start,
            end=new_end,
            aesthetic_score=shot.aesthetic_score,
            intent_scores=shot.intent_scores,
            technical_score=shot.technical_score,
            creation_time=shot.creation_time,
            yolo_tags=shot.yolo_tags,
            dominant_object=shot.dominant_object
        )
