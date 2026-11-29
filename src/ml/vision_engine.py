import contextlib
import torch
import open_clip
from PIL import Image
import numpy as np
import cv2
import logging
from typing import List, Union

logger = logging.getLogger("LIVC.VisionEngine")

class VisionEngine:
    def __init__(self, model_name: str = "ViT-L-14", pretrained: str = "laion2b_s32b_b82k"):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        logger.info(f"Initializing VisionEngine on {self.device}...")
        
        try:
            self.model, _, self.preprocess = open_clip.create_model_and_transforms(
                model_name, 
                pretrained=pretrained, 
                device=self.device
            )
            self.model.eval()
            logger.info(f"Loaded {model_name} successfully.")
        except Exception as e:
            logger.critical(f"Failed to load OpenCLIP model: {e}")
            raise

    def encode_frames(self, frames: List[np.ndarray]) -> torch.Tensor:
        """
        Encodes a list of numpy images (BGR from OpenCV) into CLIP embeddings.
        Returns a normalized tensor of shape (N, D).
        """
        # Convert BGR (OpenCV) to RGB (PIL)
        pil_images = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)) for f in frames]
        
        # Preprocess and stack
        images = torch.stack([self.preprocess(img) for img in pil_images]).to(self.device)
        with torch.no_grad(), (torch.amp.autocast("cuda") if self.device.type == "cuda" else contextlib.nullcontext()):
            features = self.model.encode_image(images)
            features /= features.norm(dim=-1, keepdim=True)
        return features

    def encode_text(self, text_prompts: List[str]) -> torch.Tensor:
        """
        Encodes a list of text prompts into CLIP embeddings.
        """
        tokenizer = open_clip.get_tokenizer("ViT-L-14")
        text = tokenizer(text_prompts).to(self.device)
        
        with torch.no_grad(), (torch.amp.autocast("cuda") if self.device.type == "cuda" else contextlib.nullcontext()):
            text_features = self.model.encode_text(text)
            text_features /= text_features.norm(dim=-1, keepdim=True)
        return text_features

    def compute_similarity(self, image_features: torch.Tensor, text_features: torch.Tensor) -> torch.Tensor:
        """
        Computes cosine similarity between image and text features.
        Returns tensor of shape (N_images, N_texts).
        """
        return (100.0 * image_features @ text_features.T).softmax(dim=-1)
