"""
Timeline Planner for LIVC Pipeline

Phase 2 of the 4-phase architecture:
- Receives analyzed shots with audio profiles
- Generates TimelinePlan with effective durations
- Applies beat snapping when music is provided
- Calculates accurate output duration considering silence removal

Fast and reactive - called on every setting change.
"""
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum

from src.models.shot import Shot
from src.cv.audio_analyzer import BeatProfile, detect_music_beats

logger = logging.getLogger("LIVC.TimelinePlanner")


class TransitionType(Enum):
    """Types of transitions between clips."""
    CUT = "cut"
    FADE = "fade"
    CROSSFADE = "crossfade"
    WIPE = "wipe"


@dataclass
class Transition:
    """Transition specification."""
    type: TransitionType = TransitionType.FADE
    duration: float = 0.2
    
    def to_dict(self) -> Dict:
        return {"type": self.type.value, "duration": self.duration}


@dataclass
class ClipPlan:
    """
    A planned clip in the timeline.
    
    Contains both original shot reference and adjusted timing
    for beat sync, silence removal, etc.
    """
    shot: Shot
    
    # Adjusted timing (may differ from shot.start/end for beat snapping)
    in_point: float
    out_point: float
    
    # After processing
    effective_duration: float  # Duration after silence removal
    output_duration: float  # Final contribution to output
    
    # Transitions
    transition_in: Transition = field(default_factory=Transition)
    transition_out: Transition = field(default_factory=Transition)
    
    # Flags
    beat_snapped: bool = False
    is_hook: bool = False
    is_intro: bool = False
    
    def to_dict(self) -> Dict:
        return {
            "shot": self.shot.to_dict(),
            "in_point": self.in_point,
            "out_point": self.out_point,
            "effective_duration": self.effective_duration,
            "output_duration": self.output_duration,
            "transition_in": self.transition_in.to_dict(),
            "transition_out": self.transition_out.to_dict(),
            "beat_snapped": self.beat_snapped,
            "is_hook": self.is_hook,
            "is_intro": self.is_intro
        }


@dataclass
class TimelinePlan:
    """
    Complete timeline plan ready for rendering.
    
    Contains all clips with adjusted timing, transitions,
    and accurate duration calculations.
    """
    clips: List[ClipPlan] = field(default_factory=list)
    
    # Calculated totals
    total_duration: float = 0.0  # Actual output duration
    target_duration: float = 0.0  # User-requested duration
    
    # Beat sync
    beat_sync_enabled: bool = False
    beat_profile: Optional[BeatProfile] = None
    
    # Silence handling
    silence_mode: str = "off"  # off, mute_all, remove_silent
    total_silence_removed: float = 0.0
    
    # Audio
    audio_path: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "clips": [c.to_dict() for c in self.clips],
            "total_duration": self.total_duration,
            "target_duration": self.target_duration,
            "beat_sync_enabled": self.beat_sync_enabled,
            "silence_mode": self.silence_mode,
            "total_silence_removed": self.total_silence_removed,
            "audio_path": self.audio_path
        }


class TimelinePlanner:
    """
    Intelligent timeline planning engine.
    
    Takes analyzed shots and user settings, produces a TimelinePlan
    with accurate timing calculations and beat alignment.
    """
    
    def __init__(self):
        self.beat_snap_tolerance = 0.15  # Snap within 150ms
    
    def generate_plan(
        self,
        shots: List[Shot],
        target_duration: float = 60.0,
        silence_mode: str = "off",
        audio_path: Optional[str] = None,
        beat_sync_mode: str = "off",
        toggles: Optional[Dict] = None
    ) -> TimelinePlan:
        """
        Generate a timeline plan from shots.
        
        Args:
            shots: List of analyzed shots
            target_duration: Target output duration in seconds
            silence_mode: "off", "mute_all", or "remove_silent"
            audio_path: Path to background music file
            beat_sync_mode: "off", "shake", or "scene_cut"
            toggles: Feature toggles (hook_mode, intro_mode, etc.)
            
        Returns:
            TimelinePlan ready for rendering
        """
        toggles = toggles or {}
        
        plan = TimelinePlan(
            target_duration=target_duration,
            silence_mode=silence_mode,
            audio_path=audio_path,
            beat_sync_enabled=beat_sync_mode != "off"
        )
        
        # Load beat profile if music provided and beat sync enabled
        if audio_path and beat_sync_mode == "scene_cut":
            audio_file = Path(audio_path)
            if audio_file.exists():
                plan.beat_profile = detect_music_beats(audio_file)
            else:
                logger.warning(f"Audio file not found: {audio_path}, beat sync disabled")
        
        # Calculate effective durations for all shots
        clip_plans = []
        for shot in shots:
            effective_dur = self._calculate_effective_duration(shot, silence_mode)
            
            clip_plan = ClipPlan(
                shot=shot,
                in_point=shot.start,
                out_point=shot.end,
                effective_duration=effective_dur,
                output_duration=effective_dur
            )
            clip_plans.append(clip_plan)
        
        # Apply duration trimming to fit target FIRST (roughly)
        clip_plans = self._trim_to_target(clip_plans, target_duration)
        
        # Then apply beat snapping if enabled (might slightly adjust total duration)
        if plan.beat_profile and beat_sync_mode == "scene_cut":
            clip_plans = self._apply_beat_snap(clip_plans, plan.beat_profile)
        
        # Set transitions based on content relationships
        clip_plans = self._set_transitions(clip_plans, toggles)
        
        # Calculate final totals
        plan.clips = clip_plans
        plan.total_duration = sum(c.output_duration for c in clip_plans)
        plan.total_silence_removed = sum(
            c.shot.duration - c.effective_duration for c in clip_plans
        ) if silence_mode == "remove_silent" else 0.0
        
        logger.info(
            f"Timeline plan: {len(clip_plans)} clips, "
            f"target={target_duration:.1f}s, actual={plan.total_duration:.1f}s"
        )
        
        return plan
    
    def _calculate_effective_duration(self, shot: Shot, silence_mode: str) -> float:
        """Calculate duration after silence processing."""
        if silence_mode == "mute_all":
            # Audio will be silent but video length unchanged
            return shot.duration
        elif silence_mode == "remove_silent":
            # Use pre-calculated effective duration from audio profile
            return shot.effective_duration
        else:
            # No silence processing
            return shot.duration
    
    def _apply_beat_snap(self, clips: List[ClipPlan], 
                         beat_profile: BeatProfile) -> List[ClipPlan]:
        """
        Snap clip boundaries to beat timestamps.
        
        Adjusts in_point and out_point to land on beats when
        within tolerance, creating rhythm-synchronized edits.
        """
        if not beat_profile or not beat_profile.beat_timestamps:
            return clips
        
        cumulative_time = 0.0
        
        for clip in clips:
            # Find nearest beat for the clip start in timeline
            target_start = beat_profile.snap_to_beat(
                cumulative_time, self.beat_snap_tolerance
            )
            
            # Adjust out_point to land on next beat if possible
            clip_end_time = cumulative_time + clip.output_duration
            target_end = beat_profile.snap_to_beat(
                clip_end_time, self.beat_snap_tolerance
            )
            
            # Calculate adjusted duration
            adjusted_duration = target_end - target_start
            
            # Only apply if adjustment is reasonable (±30%)
            if 0.7 * clip.output_duration <= adjusted_duration <= 1.3 * clip.output_duration:
                clip.output_duration = adjusted_duration
                clip.beat_snapped = True
                logger.debug(
                    f"Beat snapped: {clip.shot.filename} "
                    f"{clip.shot.duration:.2f}s -> {adjusted_duration:.2f}s"
                )
            
            cumulative_time = target_end if clip.beat_snapped else clip_end_time
        
        return clips
    
    def _trim_to_target(self, clips: List[ClipPlan], 
                        target_duration: float) -> List[ClipPlan]:
        """
        Adjust clip durations to fit target timeline length.
        
        PROTECTED: Hook and Intro clips are NOT trimmed.
        TRIMMED: Main and Benchmark/Hero clips share the reduction.
        """
        if not clips:
            return clips
        
        total = sum(c.output_duration for c in clips)
        if total <= target_duration:
            return clips
        
        # Identify protected content
        protected_duration = sum(c.output_duration for c in clips if c.is_hook or c.is_intro)
        trimmable_duration = total - protected_duration
        
        target_trimmable = target_duration - protected_duration
        
        if target_trimmable <= 0:
            # Emergency: Protected content exceeds target! 
            # Trim everything including protected? Or just clamp protected?
            # V2 Policy: "Protected: Hook/Intro (Fixed length)"
            # But if user asks for 5s video and Hook is 5s, we only show Hook.
            scale = target_duration / total
            # Fallback to global scaling
            for c in clips:
                 c.output_duration *= scale
                 c.out_point = c.in_point + c.output_duration
            return clips

        # Normal case: Trim only the trimmable parts
        scale = target_trimmable / trimmable_duration
        
        for clip in clips:
            if clip.is_hook or clip.is_intro:
                continue
            
            weight = clip.shot.stage_duration_weight
            # Apply weighted scaling
            adjusted_scale = scale + (1 - scale) * (weight - 0.8) * 0.5
            adjusted_scale = max(0.3, min(1.0, adjusted_scale))
            
            new_duration = clip.output_duration * adjusted_scale
            new_duration = max(0.5, new_duration)
            
            clip.out_point = clip.in_point + new_duration
            clip.output_duration = new_duration
        
        return clips
    
    def _set_transitions(self, clips: List[ClipPlan], 
                         toggles: Dict) -> List[ClipPlan]:
        """
        Set transition types based on content relationships.
        
        - Same cooking stage: quick cut (0.1s)
        - Stage change: fade (0.2s)
        - To HERO: slow fade (0.3s)
        """
        for i, clip in enumerate(clips):
            # Transition in
            if i == 0:
                # First clip - no transition in
                clip.transition_in = Transition(TransitionType.CUT, 0)
            else:
                prev_clip = clips[i - 1]
                prev_stage = prev_clip.shot.cooking_stage
                curr_stage = clip.shot.cooking_stage
                
                if prev_stage == curr_stage:
                    # Same stage - quick cut
                    clip.transition_in = Transition(TransitionType.FADE, 0.1)
                elif curr_stage.name == "HERO":
                    # Entering HERO - cinematic fade
                    clip.transition_in = Transition(TransitionType.FADE, 0.3)
                else:
                    # Stage change - standard fade
                    clip.transition_in = Transition(TransitionType.FADE, 0.2)
            
            # Transition out (mirror of next clip's transition in)
            if i == len(clips) - 1:
                clip.transition_out = Transition(TransitionType.FADE, 0.3)  # Fade out at end
            else:
                # Will be set when processing next clip
                clip.transition_out = Transition(TransitionType.FADE, 0.15)
        
        return clips
    
    def get_duration_summary(self, plan: TimelinePlan) -> Dict:
        """
        Get summary of duration calculations for UI display.
        
        Returns:
            Dict with target, actual, and breakdown info
        """
        return {
            "target_duration": plan.target_duration,
            "actual_duration": plan.total_duration,
            "silence_removed": plan.total_silence_removed,
            "clip_count": len(plan.clips),
            "beat_synced_clips": sum(1 for c in plan.clips if c.beat_snapped),
            "effective_rate": plan.total_duration / plan.target_duration if plan.target_duration > 0 else 1.0
        }


# Convenience function
def create_timeline_plan(
    shots: List[Shot],
    target_duration: float = 60.0,
    silence_mode: str = "off",
    audio_path: str = None,
    beat_sync_mode: str = "off",
    toggles: Dict = None
) -> TimelinePlan:
    """Create a timeline plan from shots."""
    planner = TimelinePlanner()
    return planner.generate_plan(
        shots, target_duration, silence_mode, 
        audio_path, beat_sync_mode, toggles
    )
