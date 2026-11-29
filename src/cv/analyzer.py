import cv2
import numpy as np
import logging
from pathlib import Path
from typing import Tuple, Generator

logger = logging.getLogger("LIVC.Analyzer")

class VideoLoader:
    def __init__(self, file_path: Path):
        self.path = file_path
        self.cap = cv2.VideoCapture(str(file_path))
        if not self.cap.isOpened():
            raise FileNotFoundError(f"Could not open video: {file_path}")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        
    def get_metadata(self) -> dict:
        return {
            "fps": self.cap.get(cv2.CAP_PROP_FPS),
            "frame_count": int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            "width": int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        }

    def close(self):
        self.cap.release()

class TechnicalAnalyzer:
    @staticmethod
    def analyze_frame(frame: np.ndarray) -> dict:
        """
        Computes basic technical metrics:
        - Brightness: Mean luminance
        - Blur: Variance of Laplacian (high variance = sharp)
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Brightness (0-255)
        brightness = np.mean(gray)
        
        # Blur (Laplacian Variance)
        # Low values (<100) often indicate blur
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        return {
            "brightness": float(brightness),
            "blur_score": float(blur_score)
        }
