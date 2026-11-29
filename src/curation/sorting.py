"""
Sorting Algorithms for LIVC

Narrative and chronological sorting for video shots.
"""
import logging
import os
from typing import List, TYPE_CHECKING

if TYPE_CHECKING:
    from src.models.shot import Shot

from src.models.cooking_stage import CookingStage

logger = logging.getLogger("LIVC.Sorting")


class ChronologicalSorter:
    """Sorts shots by creation time (file timestamp)."""
    
    def __init__(self):
        self._creation_time_cache = {}
    
    def sort(self, shots: List['Shot']) -> List['Shot']:
        """
        Sort shots chronologically by creation time.
        
        Uses creation_time attribute if available, falls back to file stat.
        """
        def get_sort_key(s: 'Shot'):
            c_time = 0
            if hasattr(s, 'creation_time') and s.creation_time > 0:
                c_time = s.creation_time
            else:
                if s.video_path not in self._creation_time_cache:
                    try:
                        self._creation_time_cache[s.video_path] = os.stat(s.video_path).st_ctime
                    except (OSError, IOError):
                        self._creation_time_cache[s.video_path] = 0
                c_time = self._creation_time_cache[s.video_path]
            return (c_time, s.video_path, s.start)
        
        shots.sort(key=get_sort_key)
        return shots


class NarrativeSorter:
    """
    Sorts shots into narrative order based on theme.
    
    Theme-specific arcs:
        FOOD: intro → establishing (empty dish) → process (cooking) → hero (plated) → end
        ACTION: intro → setup → action-reaction loop → celebration/end
        PET: prioritize face/eye contact shots, more hero moments
        VLOG: intro → chronological flow → conclusion
        GENERAL: intro → process → hero → end
    """
    
    def sort(self, shots: List['Shot'], theme: str = "GENERAL") -> List['Shot']:
        """
        Sort shots into narrative order based on detected theme.
        
        Uses both intent classification and YOLO tags for smarter bucketing.
        
        Args:
            shots: List of shots to sort
            theme: Detected content theme
            
        Returns:
            Shots sorted in narrative order
        """
        intro = []
        core = []
        outro = []
        hero_boost = []  # Special bucket for high-impact hero shots
        
        for shot in shots:
            intent = shot.get_best_intent()
            yolo_tags = getattr(shot, 'yolo_tags', []) or []
            
            if theme == "FOOD":
                self._bucket_food(shot, intro, core, hero_boost)
            elif theme == "ACTION":
                self._bucket_action(shot, intent, yolo_tags, intro, core, outro)
            elif theme == "PET":
                self._bucket_pet(shot, intent, yolo_tags, intro, core, outro, hero_boost)
            elif theme == "VLOG":
                self._bucket_vlog(shot, intent, intro, core, outro)
            else:  # GENERAL
                self._bucket_general(shot, intent, intro, core, outro)
        
        # Sort within buckets
        return self._merge_buckets(intro, core, outro, hero_boost, theme)
    
    def _bucket_food(self, shot, intro, core, hero_boost):
        """Bucket shots for FOOD theme using CookingStage and intent."""
        stage = shot.cooking_stage
        intent = shot.get_best_intent()
        role = shot.get_role()
        
        # Priority 1: Check intent-based hero detection (most reliable for plated shots)
        if intent == 'plated' or role == 'HERO':
            hero_boost.append(shot)
            logger.debug(f"FOOD sort: {shot.filename} -> hero (intent={intent})")
            return
        
        # Priority 2: Check intent for intro/establishing
        if intent in ('intro', 'establishing') or role in ('INTRO', 'ESTABLISHING'):
            intro.append(shot)
            logger.debug(f"FOOD sort: {shot.filename} -> intro (intent={intent})")
            return
        
        # Priority 3: Use CookingStage for remaining shots
        if stage == CookingStage.PREP:
            intro.append(shot)
        elif stage == CookingStage.INGREDIENTS:
            intro.append(shot)  # Ingredients still early, after prep
        elif stage == CookingStage.HERO:
            hero_boost.append(shot)  # Hero shots go to special bucket
        elif stage in (CookingStage.COOKING, CookingStage.PLATING, CookingStage.UNKNOWN):
            core.append(shot)
        else:
            core.append(shot)
        
        logger.debug(
            f"FOOD sort: {shot.filename} -> stage={stage.name}, "
            f"bucket={'intro' if shot in intro else 'hero' if shot in hero_boost else 'core'}"
        )
    
    def _bucket_action(self, shot, intent, yolo_tags, intro, core, outro):
        """Bucket shots for ACTION theme."""
        has_action_object = any(
            t in yolo_tags 
            for t in ["skateboard", "bicycle", "sports ball", "surfboard"]
        )
        
        if intent in ("intro", "establishing"):
            intro.append(shot)
        elif intent == "end" or (shot.aesthetic_score > 7.0 and not has_action_object):
            outro.append(shot)  # Celebration/end shots
        elif has_action_object or intent in ("cooking", "atmosphere"):
            core.append(shot)
        else:
            core.append(shot)
    
    def _bucket_pet(self, shot, intent, yolo_tags, intro, core, outro, hero_boost):
        """Bucket shots for PET theme."""
        has_pet = any(t in yolo_tags for t in ["dog", "cat", "bird", "horse"])
        dominant = getattr(shot, 'dominant_object', None)
        pet_is_dominant = dominant and dominant.get("class") in ["dog", "cat", "bird"]
        
        if intent in ("intro", "establishing"):
            intro.append(shot)
        elif intent == "end":
            outro.append(shot)
        elif pet_is_dominant and shot.aesthetic_score > 5.5:
            # High quality pet-focused shots go to hero boost
            hero_boost.append(shot)
        elif has_pet:
            core.append(shot)
        else:
            core.append(shot)
    
    def _bucket_vlog(self, shot, intent, intro, core, outro):
        """Bucket shots for VLOG theme."""
        if intent in ("intro", "establishing"):
            intro.append(shot)
        elif intent in ("plated", "end"):
            outro.append(shot)
        else:
            core.append(shot)
    
    def _bucket_general(self, shot, intent, intro, core, outro):
        """Bucket shots for GENERAL theme."""
        if intent in ("intro", "establishing"):
            intro.append(shot)
        elif intent in ("plated", "end"):
            outro.append(shot)
        else:
            core.append(shot)
    
    def _merge_buckets(self, intro, core, outro, hero_boost, theme):
        """Sort within buckets and merge into final order."""
        def bucket_key(s):
            return (-s.aesthetic_score, getattr(s, "creation_time", 0) or 0, s.start)
        
        # Special handling for hero_boost by theme
        if theme == "FOOD" and hero_boost:
            # FOOD: Hero shots go at the END (the money shot)
            hero_boost.sort(key=bucket_key)
            core.sort(key=bucket_key)
            # Hero shots become outro for FOOD
            outro = hero_boost
            
        elif theme == "PET" and hero_boost:
            hero_boost.sort(key=bucket_key)
            core.sort(key=bucket_key)
            # Interleave: hero, core, hero, core pattern
            merged_core = []
            hero_idx = 0
            for i, shot in enumerate(core):
                if i % 2 == 1 and hero_idx < len(hero_boost):
                    merged_core.append(hero_boost[hero_idx])
                    hero_idx += 1
                merged_core.append(shot)
            # Append remaining hero shots
            merged_core.extend(hero_boost[hero_idx:])
            core = merged_core
            
        else:
            core.sort(key=bucket_key)
            if hero_boost:
                hero_boost.sort(key=bucket_key)
                outro = hero_boost + outro  # Hero goes before other outro
        
        intro.sort(key=bucket_key)
        outro.sort(key=bucket_key)
        
        return intro + core + outro
