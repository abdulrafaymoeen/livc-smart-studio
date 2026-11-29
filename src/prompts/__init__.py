"""
Prompts Package for LIVC

Externalized prompts and configuration loading utilities.
"""
from src.prompts.loader import load_intent_prompts, validate_prompts

__all__ = [
    "load_intent_prompts",
    "validate_prompts",
]
