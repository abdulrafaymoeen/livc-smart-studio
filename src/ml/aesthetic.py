import torch
import torch.nn as nn
import logging
from pathlib import Path
import urllib.request
import os

logger = logging.getLogger("LIVC.Aesthetic")

WEIGHTS_URL = "https://github.com/christophschuhmann/improved-aesthetic-predictor/blob/main/sac+logos+ava1-l14-linearMSE.pth?raw=true"
WEIGHTS_FILENAME = "sac_logos_ava1-l14-linearMSE.pth"

class AestheticScorer:
    def __init__(self, models_dir: Path):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.models_dir = models_dir
        self.weights_path = models_dir / WEIGHTS_FILENAME
        self.model = self._load_model()

    def _load_model(self) -> nn.Module:
        if not self.weights_path.exists():
            logger.info(f"Downloading aesthetic weights to {self.weights_path}...")
            try:
                urllib.request.urlretrieve(WEIGHTS_URL, self.weights_path)
                logger.info("Download complete.")
            except Exception as e:
                logger.error(f"Failed to download weights: {e}")
                raise

        # Define MLP Architecture matching the LAION state_dict
        # layers.0, layers.2, layers.4, layers.6, layers.7
        model = nn.Sequential(
            nn.Linear(768, 1024),
            nn.ReLU(True),
            nn.Linear(1024, 128),
            nn.ReLU(True),
            nn.Linear(128, 64),
            nn.ReLU(True),
            nn.Linear(64, 16),
            nn.Linear(16, 1)
        )
        model.to(self.device)
        model.eval()
        
        try:
            state_dict = torch.load(self.weights_path, map_location=self.device, weights_only=True)
            # Fix key names: 'layers.0.weight' -> '0.weight'
            new_state_dict = {}
            for k, v in state_dict.items():
                new_key = k.replace("layers.", "")
                new_state_dict[new_key] = v
                
            model.load_state_dict(new_state_dict)
            logger.info("Aesthetic model weights loaded.")
        except Exception as e:
            logger.error(f"Error loading weights: {e}")
            raise
            
        return model

    def score(self, embeddings: torch.Tensor) -> torch.Tensor:
        """
        Scores a batch of embeddings (N, 768).
        Returns scores (N, 1).
        """
        # Ensure embeddings are float32
        embeddings = embeddings.float().to(self.device)
        
        with torch.no_grad():
            scores = self.model(embeddings)
            
        return scores
