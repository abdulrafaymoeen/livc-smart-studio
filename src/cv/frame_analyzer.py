import cv2
import numpy as np
import logging
from typing import List, Dict, Tuple
from src.constants import (
    BRIGHTNESS_MIN, BRIGHTNESS_MAX, BLUR_THRESHOLD, CONTRAST_THRESHOLD,
    BRIGHTNESS_CENTER, BLUR_NORMALIZER, CONTRAST_NORMALIZER,
    CANNY_LOW, CANNY_HIGH, EDGE_DENSITY_MULTIPLIER, COLORFULNESS_NORMALIZER
)

logger = logging.getLogger("LIVC.FrameAnalyzer")

class FrameAnalyzer:
    def __init__(self):
        self.brightness_threshold = (BRIGHTNESS_MIN, BRIGHTNESS_MAX)  # Avoid too dark/bright frames
        self.blur_threshold = BLUR_THRESHOLD  # Minimum sharpness
        self.contrast_threshold = CONTRAST_THRESHOLD  # Minimum contrast
        
    def analyze_frame_quality(self, frame: np.ndarray) -> Dict[str, float]:
        """
        Analyzes frame for technical quality metrics.
        Returns quality scores (0-1, higher is better).
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Brightness score (avoid too dark/bright)
        brightness = np.mean(gray)
        brightness_score = 1.0 - abs(brightness - BRIGHTNESS_CENTER) / BRIGHTNESS_CENTER
        brightness_score = max(0, min(1, brightness_score))
        
        # Blur score (Laplacian variance)
        blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
        blur_score = min(1.0, blur_score / BLUR_NORMALIZER)  # Normalize to 0-1
        
        # Contrast score (standard deviation)
        contrast_score = np.std(gray)
        contrast_score = min(1.0, contrast_score / CONTRAST_NORMALIZER)  # Normalize to 0-1
        
        # Motion blur detection (via edge detection)
        edges = cv2.Canny(gray, CANNY_LOW, CANNY_HIGH)
        edge_density = np.sum(edges > 0) / edges.size
        edge_score = min(1.0, edge_density * EDGE_DENSITY_MULTIPLIER)  # Normalize to 0-1
        
        # Colorfulness (for more engaging content)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        colorfulness = np.std(hsv[:,:,0]) + np.std(hsv[:,:,1])
        color_score = min(1.0, colorfulness / COLORFULNESS_NORMALIZER)
        
        return {
            'brightness': brightness_score,
            'blur': blur_score,
            'contrast': contrast_score,
            'edges': edge_score,
            'color': color_score
        }
    
    def get_best_frames_in_scene(self, video_path: str, start_time: float, end_time: float, 
                                num_samples: int = 5) -> Tuple[List[np.ndarray], List[float]]:
        """
        Samples multiple frames in a scene and returns the best ones.
        Returns: (best_frames, quality_scores)
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Could not open video: {video_path}")
            return [], []
        
        duration = end_time - start_time
        sample_interval = duration / (num_samples + 1)
        
        frames = []
        quality_scores = []
        
        for i in range(num_samples):
            sample_time = start_time + (i + 1) * sample_interval
            cap.set(cv2.CAP_PROP_POS_MSEC, sample_time * 1000)
            ret, frame = cap.read()
            
            if ret:
                quality = self.analyze_frame_quality(frame)
                overall_score = (
                    quality['brightness'] * 0.2 +
                    quality['blur'] * 0.3 +
                    quality['contrast'] * 0.2 +
                    quality['edges'] * 0.2 +
                    quality['color'] * 0.1
                )
                frames.append(frame)
                quality_scores.append(overall_score)
        
        cap.release()
        
        # Sort by quality (best first)
        if frames and quality_scores:
            sorted_indices = np.argsort(quality_scores)[::-1]
            frames = [frames[i] for i in sorted_indices]
            quality_scores = [quality_scores[i] for i in sorted_indices]
        
        return frames, quality_scores
    
    def should_skip_scene(self, video_path: str, start_time: float, end_time: float) -> bool:
        """
        Determines if a scene should be skipped based on poor quality.
        """
        frames, scores = self.get_best_frames_in_scene(video_path, start_time, end_time, 3)
        
        if not frames:
            return True
        
        # Check if even the best frame is poor quality
        best_score = max(scores) if scores else 0
        
        # Skip if best frame is below threshold
        if best_score < 0.3:
            logger.debug(f"Skipping scene {start_time}-{end_time}: quality too low ({best_score:.2f})")
            return True
        
        return False
