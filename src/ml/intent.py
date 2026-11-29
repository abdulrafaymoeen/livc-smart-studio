"""
Intent Classifier for LIVC

Classifies video frames into narrative intents using CLIP-based similarity.
Prompts are now loaded from external YAML configuration for easy customization.
"""
import torch
import logging
from typing import List, Dict

from src.ml.vision_engine import VisionEngine
from src.prompts.loader import load_intent_prompts

logger = logging.getLogger("LIVC.Intent")

# Canonical intent labels emitted by this classifier. Curator uses these only.
# Narrative order: intro → establishing → cooking → plated → end (food);
# atmosphere/cooking map to PROCESS; establishing = empty dish / before state.
INTENT_LABELS = (
    "intro",
    "establishing",
    "cooking",
    "plated",
    "atmosphere",
    "end",
)


class IntentClassifier:
    """
    Classifies video frame embeddings into narrative intents.
    
    Uses CLIP-based text-image similarity with configurable prompts.
    Prompts are loaded from src/prompts/intent_prompts.yaml for easy customization.
    """
    
    def __init__(self, vision_engine: VisionEngine):
        """
        Initialize IntentClassifier.
        
        Args:
            vision_engine: VisionEngine for encoding text prompts
        """
        self.vision = vision_engine
        
        # Load prompts from external YAML config
        self.prompts = load_intent_prompts()
        
        # Pre-compute text embeddings
        self.text_features = self._precompute_prompts()

    def _precompute_prompts(self) -> Dict[str, torch.Tensor]:
        """
        Pre-compute and cache text embeddings for all intent prompts.
        
        Returns:
            Dict mapping intent label to averaged, normalized embedding
        """
        logger.info("Pre-computing intent prompt embeddings...")
        features = {}
        
        for category, texts in self.prompts.items():
            # Format texts for CLIP
            formatted_texts = [f"a photo of {t}" for t in texts]
            
            # Encode and average
            emb = self.vision.encode_text(formatted_texts)
            avg_emb = emb.mean(dim=0, keepdim=True)
            
            # Normalize
            avg_emb /= avg_emb.norm(dim=-1, keepdim=True)
            features[category] = avg_emb
            
        return features

    def classify(self, image_embeddings: torch.Tensor) -> List[Dict[str, float]]:
        """
        Classifies each image embedding into canonical intents.
        
        Args:
            image_embeddings: Tensor of image embeddings from VisionEngine
            
        Returns:
            List of dicts with scores for each intent label.
            Curator maps these to roles: INTRO, ESTABLISHING, PROCESS, HERO, END.
        """
        results = []
        
        for i in range(image_embeddings.shape[0]):
            img_emb = image_embeddings[i].unsqueeze(0)
            scores = {}
            
            for cat, cat_emb in self.text_features.items():
                sim = (img_emb @ cat_emb.T).item()
                scores[cat] = sim
            
            results.append(scores)
        
        return results
    
    def get_best_intent(self, scores: Dict[str, float]) -> str:
        """
        Get the highest-scoring intent from a scores dict.
        
        Args:
            scores: Dict of intent label -> score
            
        Returns:
            The intent label with highest score
        """
        if not scores:
            return "cooking"  # safe default
        return max(scores, key=scores.get)
    
    def reload_prompts(self):
        """
        Reload prompts from YAML and recompute embeddings.
        
        Call this after modifying intent_prompts.yaml to apply changes
        without restarting the application.
        """
        logger.info("Reloading intent prompts...")
        self.prompts = load_intent_prompts()
        self.text_features = self._precompute_prompts()
        logger.info("Prompts reloaded successfully.")
