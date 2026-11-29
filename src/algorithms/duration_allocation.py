"""
Duration Allocation Algorithm for LIVC

Calculates duration allocations for shots based on quality weights and constraints.
"""
import logging
from typing import Dict, List, Tuple, TYPE_CHECKING

from src.constants import (
    MIN_SHOT_DURATION, BEAT_SYNC_MIN_DURATION,
    SOFT_CAP_SHORT, SOFT_CAP_MEDIUM, SOFT_CAP_LONG
)

if TYPE_CHECKING:
    from src.models.shot import Shot

logger = logging.getLogger("LIVC.DurationAllocation")


class DurationAllocator:
    """
    Allocates duration to shots based on quality weights and constraints.
    
    Features:
    - Quality-weighted allocation
    - Role-based weight modifiers
    - Soft caps to prevent overly long clips
    - Beat sync support
    - Minimum duration enforcement
    """
    
    def __init__(self, beat_analyzer=None):
        self._beat_analyzer = beat_analyzer
    
    def set_beat_analyzer(self, beat_analyzer):
        """Set beat analyzer for beat sync."""
        self._beat_analyzer = beat_analyzer
    
    def calculate_weights(
        self,
        shots: List['Shot'],
        use_narrative_weights: bool = True,
        highlight_mode: bool = False,
        theme: str = "GENERAL"
    ) -> Dict[Tuple[str, float], float]:
        """
        Calculate quality weights for each shot.
        
        Args:
            shots: List of shots
            use_narrative_weights: Whether to apply role-based modifiers
            highlight_mode: Whether to boost HERO shots extra
            theme: Content theme for stage-based weights
            
        Returns:
            Dict mapping (video_path, start) -> weight
        """
        weights = {}
        
        for i, s in enumerate(shots):
            shot_key = (s.video_path, s.start)
            
            # Base weight from aesthetic score
            w = s.aesthetic_score if use_narrative_weights else 1.0
            
            # Role-based modifiers
            role = s.get_role()
            if highlight_mode and role == "HERO":
                w *= 1.3
            
            if use_narrative_weights:
                if role == "HERO":
                    w *= 1.2
                elif role == "TRANSITION":
                    w *= 0.6
                elif role in ("INTRO", "ESTABLISHING"):
                    w *= 0.8
            
            # Apply cooking stage duration weight for FOOD theme
            if theme == "FOOD":
                w *= s.stage_duration_weight
            
            # Continuity weights (bookend shots)
            if i == 0 or i == len(shots) - 1:
                w *= 1.1
            
            weights[shot_key] = w
        
        return weights
    
    def allocate(
        self,
        shots: List['Shot'],
        target_duration: float,
        weights: Dict[Tuple[str, float], float],
        beat_sync: bool = False,
        audio_path: str = None
    ) -> Tuple[Dict[Tuple[str, float], float], bool, int]:
        """
        Allocate durations to shots based on weights.
        
        Args:
            shots: List of shots
            target_duration: Total target duration
            weights: Pre-calculated weights
            beat_sync: Whether to snap to beats
            audio_path: Path to audio for beat sync
            
        Returns:
            Tuple of (allocations dict, has_violations, worst_idx)
        """
        total_weight = sum(weights.values())
        if total_weight == 0:
            total_weight = 1.0
        
        # Determine soft cap based on target
        soft_cap = self._get_soft_cap(target_duration)
        
        allocs = {}
        alloc_sum = 0
        violation = False
        worst_idx = -1
        worst_w = 9999.0
        
        for i, s in enumerate(shots):
            shot_key = (s.video_path, s.start)
            dur = target_duration * (weights[shot_key] / total_weight)
            
            # Apply soft cap
            if dur > soft_cap:
                dur = soft_cap
            
            # Beat sync
            dur = self._apply_beat_sync(
                dur, alloc_sum, soft_cap, beat_sync, audio_path
            )
            
            allocs[shot_key] = dur
            alloc_sum += dur
            
            # Track violations
            if dur < MIN_SHOT_DURATION:
                violation = True
                if weights[shot_key] < worst_w:
                    worst_w = weights[shot_key]
                    worst_idx = i
        
        # Normalize to hit target
        allocs = self._normalize(allocs, shots, target_duration, alloc_sum)
        
        # Re-check violations after normalization
        for s in shots:
            shot_key = (s.video_path, s.start)
            if allocs[shot_key] < MIN_SHOT_DURATION:
                violation = True
        
        return allocs, violation, worst_idx
    
    def _get_soft_cap(self, target_duration: float) -> float:
        """Determine soft cap based on target duration."""
        if target_duration < SOFT_CAP_SHORT:
            return SOFT_CAP_SHORT
        elif target_duration < 60.0:
            return SOFT_CAP_MEDIUM
        return SOFT_CAP_LONG
    
    def _apply_beat_sync(
        self,
        dur: float,
        timeline_pos: float,
        soft_cap: float,
        beat_sync: bool,
        audio_path: str
    ) -> float:
        """Apply beat synchronization to duration."""
        if not beat_sync:
            return dur
        
        if audio_path and self._beat_analyzer:
            beats = self._beat_analyzer.beat_timestamps
            if beats:
                min_dur = BEAT_SYNC_MIN_DURATION
                
                # Find nearest beat boundary after min_dur
                nearest_beat = None
                for beat_time in beats:
                    if beat_time >= timeline_pos + min_dur:
                        nearest_beat = beat_time
                        break
                
                if nearest_beat:
                    beat_aligned_dur = nearest_beat - timeline_pos
                    if beat_aligned_dur <= soft_cap * 1.2:
                        return max(BEAT_SYNC_MIN_DURATION, beat_aligned_dur)
        
        # Fallback: simple rhythmic rounding (multiples of 0.5s)
        dur = round(dur * 2) / 2
        if dur < BEAT_SYNC_MIN_DURATION:
            dur = BEAT_SYNC_MIN_DURATION
        
        return dur
    
    def _normalize(
        self,
        allocs: Dict[Tuple[str, float], float],
        shots: List['Shot'],
        target: float,
        current_sum: float
    ) -> Dict[Tuple[str, float], float]:
        """Normalize allocations to hit target duration."""
        if current_sum > 0 and abs(current_sum - target) > 0.1:
            scale = target / current_sum
            for s in shots:
                shot_key = (s.video_path, s.start)
                allocs[shot_key] *= scale
        return allocs
