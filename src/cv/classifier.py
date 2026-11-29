import logging
import torch
from typing import List, Dict, Union
from PIL import Image
from transformers import AutoProcessor, AutoModel
import io

logger = logging.getLogger("LIVC.Classifier")

class SceneClassifier:
    """
    Zero-shot image classifier using SigLIP (Signal-LIP).
    Used for detecting cooking stages and filtering high-quality heroes.
    """
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(SceneClassifier, cls).__new__(cls)
            cls._instance.initialized = False
        return cls._instance

    def __init__(self):
        if self.initialized:
            return
            
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model_name = "google/siglip-base-patch16-224"
        
        logger.info(f"Loading SceneClassifier ({self.model_name}) on {self.device}...")
        try:
            self.processor = AutoProcessor.from_pretrained(self.model_name)
            self.model = AutoModel.from_pretrained(self.model_name).to(self.device)
            self.initialized = True
            logger.info("SigLIP Model Loaded Successfully.")
        except Exception as e:
            logger.error(f"Failed to load SigLIP model: {e}")
            self.initialized = False

    def classify(self, image: Union[Image.Image, str], candidate_labels: List[str]) -> Dict[str, float]:
        """
        Classifies an image against a list of text labels.
        Returns a dictionary of label -> probability (0-1).
        """
        if not self.initialized:
            return {l: 0.0 for l in candidate_labels}
        
        # Load image if path provided
        if isinstance(image, str):
            try:
                image = Image.open(image).convert("RGB")
            except Exception as e:
                logger.error(f"Failed to load image {image}: {e}")
                return {l: 0.0 for l in candidate_labels}
        elif isinstance(image, Image.Image):
             if image.mode != "RGB":
                 image = image.convert("RGB")
        
        try:
            inputs = self.processor(text=candidate_labels, images=image, padding="max_length", return_tensors="pt").to(self.device)
            
            with torch.no_grad():
                outputs = self.model(**inputs)
                
            logits_per_image = outputs.logits_per_image
            probs = torch.sigmoid(logits_per_image) # SigLIP uses sigmoid
            
            # Format result
            result = {}
            for i, label in enumerate(candidate_labels):
                result[label] = float(probs[0][i])
                
            return result
        except Exception as e:
            logger.error(f"Classification failed: {e}")
            return {l: 0.0 for l in candidate_labels}

    def predict_narrative_progress(self, image: Union[Image.Image, str]) -> float:
        """
        Calculates a visual progress score (0.0 to 1.0) representing the cooking lifecycle.
        0.0 = Raw Ingredients
        0.5 = Active Cooking
        1.0 = Finished Dish
        """
        labels = [
            "raw ingredients on table",
            "chopping vegetables preparation",
            "food cooking in pan",
            "plating food on dish",
            "eating finished meal"
        ]
        # Weights correspond to timeline position (0 to 1)
        weights = [0.0, 0.25, 0.5, 0.8, 1.0]
        
        results = self.classify(image, labels)
        
        # Calculate weighted average based on probabilities
        total_prob = sum(results.values())
        if total_prob < 0.01: return 0.5
        
        score = sum(results[l] * w for l, w in zip(labels, weights)) / total_prob
        return float(score)

    def predict_cooking_stage(self, image_path: str) -> str:
        """
        Predicts the cooking stage from: Ingredients, Prep, Cooking, Plating, Finished Dish.
        """
        labels = [
            "raw ingredients, vegetables, meat",
            "kitchen preparation, cutting board, knife, chopping",
            "active cooking in pan or pot, fire, steam, oven",
            "chef plating food, arranging dish",
            "finished gourmet dish, high quality food photography"
        ]
        
        stage_map = {
            labels[0]: "INGREDIENTS",
            labels[1]: "PREP",
            labels[2]: "COOKING",
            labels[3]: "PLATING",
            labels[4]: "HERO"
        }
        
        results = self.classify(image_path, labels)
        best_label = max(results, key=results.get)
        
        # Threshold check? SigLIP is usually calibrated.
        # But if all are low?
        if results[best_label] < 0.1:
            return "UNKNOWN"
            
        return stage_map[best_label]
