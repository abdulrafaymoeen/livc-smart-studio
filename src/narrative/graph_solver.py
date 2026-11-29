import logging
import networkx as nx
from typing import List, Dict
from src.models.shot import Shot
from src.models.cooking_stage import CookingStage

logger = logging.getLogger("LIVC.GraphSolver")

class NarrativeGraphSolver:
    """
    solves the optimal narrative order for a set of shots using a directed graph.
    Enforces narrative constraints: Ingredients -> Prep -> Cooking -> Plating -> Hero.
    Uses NetworkX for topological sorting and cycle detection.
    """
    
    def __init__(self):
        # Define the ideal narrative flow ranking
        self.stage_priorities = {
            CookingStage.INGREDIENTS: 1,
            CookingStage.PREP: 2,
            CookingStage.COOKING: 3,
            CookingStage.PLATING: 4,
            CookingStage.HERO: 5,
            CookingStage.UNKNOWN: 6
        }

    def sort(self, shots: List[Shot]) -> List[Shot]:
        """
        Sorts the provided shots into a coherent narrative sequence.
        """
        if not shots or len(shots) < 2:
            return shots

        G = nx.DiGraph()
        G.add_nodes_from(shots)
        
        # Build Constraints (Edges)
        # We iterate to build a dependency graph based on narrative rules
        # N^2 complexity is acceptable for typical timeline shot counts (<100)
        
        for a in shots:
            rank_a = self._get_stage_rank(a)
            for b in shots:
                if a == b: continue
                
                rank_b = self._get_stage_rank(b)
                
                # Rule 1: Strict Narrative Precedence
                # Lower rank MUST come before higher rank (e.g. Ingredients before Cooking)
                if rank_a < rank_b:
                    G.add_edge(a, b, weight=1.0, type='narrative')
                
                # Rule 2: Intra-Stage Ordering
                elif rank_a == rank_b:
                    # Priority: Visual Progress (fixes faulty timestamps)
                    prog_a = getattr(a, 'visual_progress', None)
                    prog_b = getattr(b, 'visual_progress', None)
                    
                    if prog_a is not None and prog_b is not None:
                        # Significant difference check to avoid noise
                        diff = prog_b - prog_a
                        if diff > 0.05: # B is more progressed than A
                            G.add_edge(a, b, weight=0.8, type='visual_progress')
                        elif diff < -0.05:
                            G.add_edge(b, a, weight=0.8, type='visual_progress')
                        # If diff is small, maybe rely on time?
                        elif a.creation_time < b.creation_time:
                             G.add_edge(a, b, weight=0.4, type='chrono_tiebreak')
                    
                    # Fallback: Chronological Precedence
                    elif a.creation_time < b.creation_time:
                         G.add_edge(a, b, weight=0.5, type='chrono')

        try:
            # Use aesthetic score as tie-breaker for deterministic ordering
            # lexicographical_topological_sort uses a key function for stable ordering
            def sort_key(shot):
                # Lower rank = earlier in timeline, Higher aesthetic = preferred
                return (self._get_stage_rank(shot), -getattr(shot, 'aesthetic_score', 0))
            
            sorted_shots = list(nx.lexicographical_topological_sort(G, key=sort_key))
            
            logger.info(f"GraphSolver: Sorted {len(shots)} shots via NetworkX.")
            return sorted_shots
            
        except nx.NetworkXUnfeasible:
            logger.error("Cycle detected in narrative graph! Constraints are conflicting.")
            # Fallback: Simple sort based on rank and time
            return sorted(shots, key=lambda s: (self._get_stage_rank(s), s.creation_time))
            
    def _get_stage_rank(self, shot: Shot) -> int:
        stage = getattr(shot, 'cooking_stage', CookingStage.UNKNOWN)
        return self.stage_priorities.get(stage, 6)
