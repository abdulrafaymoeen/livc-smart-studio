"""
Cooking Stage Enum for LIVC

Defines the stages in a cooking video narrative for FOOD theme ordering.
"""
from enum import Enum


class CookingStage(Enum):
    """Stages in a cooking video narrative. Order matters for sorting."""
    PREP = 1        # Empty dishes, cutting boards, workspace setup
    INGREDIENTS = 2  # Raw ingredients visible
    COOKING = 3     # Active cooking (heat, stirring, etc.)
    PLATING = 4     # Arranging food on plate
    HERO = 5        # Final dish showcase (money shot)
    UNKNOWN = 0     # Fallback


# Duration weight multipliers by cooking stage
# HERO shots get more time, PREP shots are quick establishing shots
STAGE_DURATION_WEIGHTS = {
    CookingStage.PREP: 0.6,
    CookingStage.INGREDIENTS: 0.8,
    CookingStage.COOKING: 1.0,
    CookingStage.PLATING: 0.9,
    CookingStage.HERO: 1.5,
    CookingStage.UNKNOWN: 0.8,
}
