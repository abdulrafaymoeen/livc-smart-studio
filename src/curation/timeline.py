"""
Timeline Generator for LIVC

Orchestrates the curation pipeline to generate a complete video timeline.
"""
import logging
from typing import List, Dict, Optional, TYPE_CHECKING

from src.constants import MIN_SHOT_DURATION
from src.curation.filtering import CandidateFilter
from src.curation.sorting import NarrativeSorter, ChronologicalSorter
from src.narrative.graph_solver import NarrativeGraphSolver
from src.cv.classifier import SceneClassifier
import cv2
import numpy as np
from PIL import Image
from src.curation.theme_detection import ThemeDetector
from src.algorithms.duration_allocation import DurationAllocator
from src.algorithms.narrative_arc import NarrativeArcBuilder
from src.models.cooking_stage import CookingStage

if TYPE_CHECKING:
    from src.models.shot import Shot

logger = logging.getLogger("LIVC.Timeline")


class TimelineGenerator:
    """
    Generates video timelines using the LIVC Curation Constitution.
    
    Pipeline:
    1. Filter candidates
    2. Detect theme
    3. Extract hook/intro (optional)
    4. Sort by narrative or chronological order
    5. Allocate durations with quality weighting
    6. Assemble final timeline
    """
    
    def __init__(
        self,
        candidate_filter: CandidateFilter = None,
        theme_detector: ThemeDetector = None,
        narrative_sorter: NarrativeSorter = None,
        chronological_sorter: ChronologicalSorter = None,
        duration_allocator: DurationAllocator = None,
        arc_builder: NarrativeArcBuilder = None
    ):
        self.filter = candidate_filter or CandidateFilter()
        self.theme_detector = theme_detector or ThemeDetector()
        self.narrative_sorter = narrative_sorter or NarrativeSorter()
        self.chronological_sorter = chronological_sorter or ChronologicalSorter()
        self.duration_allocator = duration_allocator or DurationAllocator()
        self.arc_builder = arc_builder or NarrativeArcBuilder()
        self.graph_solver = NarrativeGraphSolver()
        
        self._beat_analyzer = None
    
    def generate(
        self,
        shots: List['Shot'],
        target_duration: float = 60.0,
        style: str = "auto",
        toggles: Optional[Dict] = None,
        audio_path: str = None
    ) -> List['Shot']:
        """
        Generates a timeline using the LIVC Curation Constitution.
        
        Args:
            shots: List of all available shots
            target_duration: Target video duration in seconds
            style: Curation style (auto, narrative, chronological)
            toggles: Feature toggles (story_mode, time_mode, hook_mode, etc.)
            audio_path: Optional audio file for beat sync
            
        Returns:
            List of shots forming the final timeline
        """
        if toggles is None:
            toggles = {}
        
        logger.info(
            f"Generating Timeline: Target {target_duration}s, "
            f"Style {style}, Toggles {toggles}"
        )
        
        # 1. Filter candidates
        candidates = self.filter.filter(shots)
        if not candidates:
            return []
        
        # 2. Detect theme
        theme = self.theme_detector.detect(candidates)
        logger.info(f"Theme detected: {theme}")
        
        # 3. Smart Filter Grouping (Refactored for V2 "Story Mode")
        final_timeline = []
        remaining_duration = target_duration
        
        # Deep copy to allow destructive consumption (pop)
        import copy
        pool = copy.deepcopy(candidates)
        
        # Determine active filters
        is_story = toggles.get('story_mode', False)
        # Story Mode activates all standard filters if not explicitly disabled
        
        is_hook = toggles.get('hook_mode', False) or is_story
        is_intro = toggles.get('intro_mode', False) or is_story
        is_main = toggles.get('main_mode', False) or is_story
        is_hero = toggles.get('highlight_mode', False) or is_story
        
        # --- Group 1: HOOK (Fixed 2-5s) ---
        if is_hook:
            # Find best hook candidates (High Score)
            hooks = [s for s in pool if s.aesthetic_score > 7.0]
            if not hooks: hooks = sorted(pool, key=lambda s: s.aesthetic_score, reverse=True)[:1]
            else: hooks.sort(key=lambda s: s.aesthetic_score, reverse=True)
            
            if hooks:
                best_hook = hooks[0]
                if best_hook in pool:
                    pool.remove(best_hook)
                
                # Slicing
                # Hook Duration: 10% of total, clamped 2s-5s
                hook_dur = min(best_hook.duration, max(2.0, min(5.0, target_duration * 0.1)))
                sliced_hook = self.arc_builder._slice_shot(best_hook, hook_dur)
                sliced_hook.source = 'hook_mode'
                sliced_hook.is_hook = True 
                
                final_timeline.append(sliced_hook)
                remaining_duration -= hook_dur

        # --- Group 2: INTRO (Fixed 3-8s) ---
        if is_intro:
            intros = [s for s in pool if s.cooking_stage in (CookingStage.PREP, CookingStage.INGREDIENTS)]
            if not intros:
                # Fallback: Early shots
                min_time = min(s.creation_time for s in pool) if pool else 0
                intros = [s for s in pool if s.creation_time < min_time + 60]
            
            if intros:
                # Sort by aesthetic to pick best intro
                intros.sort(key=lambda s: s.aesthetic_score, reverse=True)
                best_intro = intros[0]
                
                if best_intro in pool:
                    pool.remove(best_intro)
                
                # Intro Duration: 15% of total, clamped 3s-8s
                intro_dur = min(best_intro.duration, max(3.0, min(8.0, target_duration * 0.15)))
                sliced_intro = self.arc_builder._slice_shot(best_intro, intro_dur)
                sliced_intro.source = 'intro_mode'
                sliced_intro.is_intro = True
                
                final_timeline.append(sliced_intro)
                remaining_duration -= intro_dur

        # --- Group 3: HERO / HIGHLIGHTS (End of video, High Priority) ---
        hero_group = []
        if is_hero:
            # Definition: Hero/Plated stage, or just high aesthetic
            heros = [s for s in pool if s.cooking_stage in (CookingStage.PLATING, CookingStage.HERO)]
            if not heros:
                heros = [s for s in pool if s.aesthetic_score > 6.5]
            
            # Sort by quality
            heros.sort(key=lambda s: s.aesthetic_score, reverse=True)
            
            # Allocate ~25% of remaining time to Hero section if in Story Mode
            # If explicit Highlight filter only, maybe more?
            hero_target_dur = remaining_duration * 0.25 if is_story else remaining_duration
            if not is_main and is_hero: hero_target_dur = remaining_duration # Only Hero? Take all.

            accumulated = 0
            for h in heros:
                if accumulated >= hero_target_dur: break
                if h in pool: pool.remove(h)
                
                h.source = 'highlight_mode'
                hero_group.append(h)
                accumulated += 3.0 # Assume approx 3s per clip
            
        
        # --- Group 4: MAIN / PROCESS (The Bulk) ---
        main_group = []
        if is_main:
            # Everything left in the pool is "Main"
            main_group = list(pool) # Copy remainder
            for m in main_group: m.source = 'main_mode'
            
        
        # --- SOLVING & ASSEMBLING ---
        
        # Solve Hero Group
        if hero_group:
            hero_dur = remaining_duration if not is_main else (remaining_duration * 0.3) 
            if not is_main and is_hero: hero_dur = remaining_duration # Only Hero?

            hero_solved = self._solve_durations(
                hero_group, hero_dur, theme, toggles, audio_path
            )
            remaining_duration -= sum(s.duration for s in hero_solved)
        else:
            hero_solved = []

        # Solve Main Group
        if main_group:
            # Main gets whatever is left
            main_solved = self._solve_durations(
                main_group, remaining_duration, theme, toggles, audio_path
            )
        else:
            main_solved = []

        # Final Concatenation: Hook -> Intro -> Main -> Hero
        
        # If NO filters selected at all? (Raw mode)
        if not (is_hook or is_intro or is_hero or is_main):
             logger.info("Raw View: Using full shot pool.")
             # Raw fallback
             return self._solve_durations(candidates, target_duration, theme, toggles, audio_path)

        final_timeline.extend(main_solved)
        final_timeline.extend(hero_solved)
        
        return final_timeline
    
    def _sort_pool(
        self,
        shots: List['Shot'],
        theme: str,
        toggles: Dict
    ) -> List['Shot']:
        """Sort the story pool based on toggles."""
        # Sorting Strategy: Time Mode (Chronological) vs Story Mode (Narrative)
        # Default to Story Mode if neither or Story is selected.
        
        if toggles.get("time_mode"):
            sorted_shots = self.chronological_sorter.sort(shots)
            logger.info("Chronological Sort (Time Mode).")
        else:
            # Default / Story Mode
            sorted_shots = self.graph_solver.sort(shots)
            logger.info(f"Story Mode: Applied NetworkX Narrative Graph Sort.")

        return sorted_shots
    
    def _solve_durations(
        self,
        story_pool: List['Shot'],
        remaining_target: float,
        theme: str,
        toggles: Dict,
        audio_path: str
    ) -> List['Shot']:
        """Iterative solver for duration allocation."""
        from src.models.shot import Shot
        
        if not story_pool:
            return []
        
        # Initialize beat analyzer if needed
        if toggles.get('beat_sync') and audio_path and self._beat_analyzer is None:
            self._init_beat_analyzer(audio_path)
        
        self.duration_allocator.set_beat_analyzer(self._beat_analyzer)
        
        story_selection = []
        pool = list(story_pool)
        iteration = 0
        MAX_ITERATIONS = len(pool) + 5
        
        use_narrative = toggles.get("story_mode", True)
        highlight_mode = toggles.get("highlight_mode", False)
        beat_sync = toggles.get("beat_sync", False)
        time_mode = toggles.get("time_mode", False) # Capture time mode
        
        while iteration < MAX_ITERATIONS:
            iteration += 1
            if not pool:
                break
            
            # Calculate weights
            weights = self.duration_allocator.calculate_weights(
                pool, use_narrative, highlight_mode, theme
            )
            
            # Allocate durations
            allocs, violation, worst_idx = self.duration_allocator.allocate(
                pool, remaining_target, weights, beat_sync, audio_path
            )
            
            if not violation:
                # Success - create sliced shots
                for s in pool:
                    shot_key = (s.video_path, s.start)
                    sliced = self.arc_builder._slice_shot(s, allocs[shot_key])
                    
                    # Tag metadata for UI visualization
                    # 1. Respect pre-tagged source (from strict filtering or extraction)
                    if getattr(s, 'source', None):
                        sliced.source = s.source
                    else:
                        # 2. Default dynamic tagging
                        if time_mode:
                            sliced.source = 'time_mode'
                        else:
                            sliced.source = 'story_mode'
                        
                        # 3. Highlight override
                        if highlight_mode and s.cooking_stage == CookingStage.HERO:
                            sliced.source = 'highlight_mode'

                    story_selection.append(sliced)
                break
            else:
                # Handle violation
                if len(pool) <= 1:
                    # Can't drop any more, use what we have
                    for s in pool:
                        sliced = self.arc_builder._slice_shot(s, remaining_target)
                        story_selection.append(sliced)
                    break
                
                # Drop lowest-weight shot
                dropped = pool.pop(worst_idx)
                logger.info(
                    f"Solver: Dropping {dropped.filename} to maintain {MIN_SHOT_DURATION}s min."
                )
        
        return story_selection
    
    def _init_beat_analyzer(self, audio_path: str):
        """Initialize beat analyzer for beat sync."""
        try:
            from src.cv.audio_analyzer import detect_music_beats
            # detect_music_beats returns a BeatProfile object
            profile = detect_music_beats(audio_path)
            self._beat_analyzer = profile
            logger.info(
                f"Beat Sync: Loaded {len(profile.beat_timestamps)} beats from audio ({profile.bpm:.1f} BPM)"
            )
        except Exception as e:
            logger.warning(f"Beat Sync failed to initialize: {e}")
            self._beat_analyzer = None

    def _compute_visual_progress(self, shots: List['Shot']):
        """
        Computes a normalized 'visual progress' score (0.0 to 1.0) for each shot based on:
        1. Cooking Stage (primary)
        2. Time offset (secondary)
        Assigns shot.visual_progress attribute in-place.
        """
        from src.models.cooking_stage import CookingStage
        
        stage_scores = {
            CookingStage.INGREDIENTS: 0.1,
            CookingStage.PREP: 0.25,
            CookingStage.COOKING: 0.5,
            CookingStage.PLATING: 0.8,
            CookingStage.HERO: 0.95,
            CookingStage.UNKNOWN: 0.5 
        }
        
        if not shots: return

        min_time = min((s.creation_time or 0) for s in shots)
        max_time = max((s.creation_time or 0) for s in shots)
        time_range = max(1.0, max_time - min_time)
        
        for s in shots:
            base_score = stage_scores.get(s.cooking_stage, 0.5)
            # Add small time bias (±0.05) to respect chronology within stage
            time_offset = ((s.creation_time or 0) - min_time) / time_range
            time_bias = (time_offset - 0.5) * 0.1 
            
            s.visual_progress = max(0.0, min(1.0, base_score + time_bias))
