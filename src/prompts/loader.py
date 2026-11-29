"""
Prompt Loader for LIVC

Utilities for loading and validating prompt configurations from YAML files.
"""
import logging
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger("LIVC.Prompts")

# Default prompts directory
PROMPTS_DIR = Path(__file__).parent


def load_yaml_safe(file_path: Path) -> Dict:
    """
    Load YAML file with fallback to basic parsing if PyYAML not available.
    """
    try:
        import yaml
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except ImportError:
        # Fallback: basic YAML parsing for simple key-value structures
        logger.warning("PyYAML not installed, using basic parser")
        return _parse_simple_yaml(file_path)


def _parse_simple_yaml(file_path: Path) -> Dict:
    """
    Basic YAML parser for simple list structures.
    Only handles format like:
    key:
      - item1
      - item2
    """
    result = {}
    current_key = None
    
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            # Skip comments and empty lines
            stripped = line.strip()
            if not stripped or stripped.startswith('#'):
                continue
            
            # Check for key (ends with colon, no leading dash)
            if stripped.endswith(':') and not stripped.startswith('-'):
                current_key = stripped[:-1].strip()
                result[current_key] = []
            # Check for list item
            elif stripped.startswith('- ') and current_key:
                # Remove leading dash and quotes
                value = stripped[2:].strip().strip('"').strip("'")
                result[current_key].append(value)
    
    return result


def load_intent_prompts() -> Dict[str, List[str]]:
    """
    Load intent classification prompts from YAML config.
    
    Returns:
        Dict mapping intent labels to lists of descriptive prompts.
        Example: {"intro": ["restaurant exterior view", ...], ...}
    """
    prompts_file = PROMPTS_DIR / "intent_prompts.yaml"
    
    if not prompts_file.exists():
        logger.error(f"Intent prompts file not found: {prompts_file}")
        return _get_default_prompts()
    
    try:
        prompts = load_yaml_safe(prompts_file)
        logger.info(f"Loaded {len(prompts)} intent categories from {prompts_file.name}")
        return prompts
    except Exception as e:
        logger.error(f"Failed to load prompts from {prompts_file}: {e}")
        return _get_default_prompts()


def _get_default_prompts() -> Dict[str, List[str]]:
    """
    Fallback prompts if YAML file cannot be loaded.
    Minimal set to keep the system functional.
    """
    logger.warning("Using default fallback prompts")
    return {
        "intro": ["restaurant exterior", "building entrance"],
        "establishing": ["empty plate", "kitchen setup"],
        "cooking": ["cooking food", "preparing meal"],
        "plated": ["finished dish", "plated food"],
        "atmosphere": ["restaurant interior", "dining area"],
        "end": ["empty plate after meal", "end of meal"],
    }


def validate_prompts(prompts: Dict[str, List[str]]) -> bool:
    """
    Validate that prompts have the expected structure.
    
    Args:
        prompts: Dict of intent -> list of prompt strings
        
    Returns:
        True if valid, False otherwise
    """
    required_keys = {"intro", "establishing", "cooking", "plated", "atmosphere", "end"}
    
    if not isinstance(prompts, dict):
        logger.error("Prompts must be a dictionary")
        return False
    
    missing = required_keys - set(prompts.keys())
    if missing:
        logger.warning(f"Missing intent categories: {missing}")
    
    for key, values in prompts.items():
        if not isinstance(values, list):
            logger.error(f"Prompts for '{key}' must be a list")
            return False
        if len(values) == 0:
            logger.warning(f"Empty prompt list for '{key}'")
    
    return True
