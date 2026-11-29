"""
Smart Cropper - Subject-aware cropping with CROP FIT toggle.
Uses YOLO dominant object data to intelligently position the crop window.

CROP FIT Strategy:
- CROP FIT = ON (Fill): Smaller side preserved, larger side cropped. Full frame coverage, no black bars.
- CROP FIT = OFF (Contain): Larger side preserved, smaller side gets letterbox/pillarbox. All content visible.
"""
import logging
from typing import Dict, Optional, Tuple
from src.constants import ASPECT_RATIOS

logger = logging.getLogger("LIVC.SmartCrop")


class SmartCropper:
    """
    Calculates intelligent crop parameters for aspect ratio conversion
    while keeping the main subject centered in frame.
    
    Supports two strategies:
    - Fill (crop_fit=True): Smaller side preserved, larger cropped. No black bars.
    - Contain (crop_fit=False): Larger side preserved, black bars if needed. All content visible.
    """
    
    def __init__(self, target_aspect: str = "9:16", crop_fit: bool = True):
        """
        Initialize cropper with target aspect ratio.
        
        Args:
            target_aspect: Target aspect ratio string (e.g., "9:16", "1:1", "16:9")
            crop_fit: If True, fill frame (crop). If False, contain (letterbox).
        """
        self.target_aspect = target_aspect
        self.aspect_tuple = ASPECT_RATIOS.get(target_aspect, (9, 16))
        self.crop_fit = crop_fit
    
    def calculate_output_resolution(self, source_width: int, source_height: int) -> Tuple[int, int]:
        """
        Calculate output resolution based on CROP FIT setting.
        
        CROP FIT ON (Fill): Smaller side determines, larger cropped
        CROP FIT OFF (Contain): Larger side determines, smaller gets bars
        
        Args:
            source_width: Original video width
            source_height: Original video height
            
        Returns:
            Tuple of (output_width, output_height)
        """
        target_w, target_h = self.aspect_tuple
        target_ratio = target_w / target_h
        source_ratio = source_width / source_height
        
        if self.crop_fit:
            # FILL MODE: Smaller dimension preserved, larger cropped
            # Calculate both options
            out_w_from_h = int(source_height * target_ratio)  # Width if height preserved
            out_h_from_w = int(source_width / target_ratio)   # Height if width preserved
            
            # Choose the option that FILLS the frame (requires cropping the larger)
            if out_w_from_h <= source_width:
                # Height-preserving option fits: use height, crop width
                output_width = out_w_from_h
                output_height = source_height
            else:
                # Width-preserving option: use width, crop height
                output_width = source_width
                output_height = out_h_from_w
        else:
            # CONTAIN MODE: Larger dimension preserved, smaller gets letterbox
            out_w_from_h = int(source_height * target_ratio)
            out_h_from_w = int(source_width / target_ratio)
            
            # Choose the option that CONTAINS all content (may need bars)
            if out_w_from_h >= source_width:
                # Height-preserving option exceeds width - use height
                output_width = out_w_from_h
                output_height = source_height
            else:
                # Width-preserving option
                output_width = source_width
                output_height = out_h_from_w
        
        # Ensure even dimensions (required by codecs)
        output_width = max(2, output_width - (output_width % 2))
        output_height = max(2, output_height - (output_height % 2))
        
        # Cap at 4K
        max_dim = 3840
        if output_width > max_dim or output_height > max_dim:
            scale = max_dim / max(output_width, output_height)
            output_width = int(output_width * scale)
            output_height = int(output_height * scale)
            output_width = max(2, output_width - (output_width % 2))
            output_height = max(2, output_height - (output_height % 2))
        
        logger.debug(
            f"Resolution: {source_width}x{source_height} -> {output_width}x{output_height} "
            f"({self.target_aspect}, crop_fit={self.crop_fit})"
        )
        return output_width, output_height
    
    def calculate_crop(self, 
                       source_width: int, 
                       source_height: int,
                       dominant_object: Optional[Dict] = None) -> Dict:
        """
        Calculate crop parameters for FFmpeg.
        
        CROP FIT ON: Returns crop filter (fills frame, may lose content)
        CROP FIT OFF: Returns scale+pad filters (letterbox, all content visible)
        
        Args:
            source_width: Original video width
            source_height: Original video height
            dominant_object: Optional dict with "center" key containing [x, y] coordinates
            
        Returns:
            Dict with crop/pad parameters
        """
        target_w, target_h = self.aspect_tuple
        target_ratio = target_w / target_h
        source_ratio = source_width / source_height
        
        out_width, out_height = self.calculate_output_resolution(source_width, source_height)
        
        if self.crop_fit:
            # CROP MODE: Calculate crop window to fill frame
            if target_ratio < source_ratio:
                # Target is narrower - crop width
                crop_height = source_height
                crop_width = int(source_height * target_ratio)
            else:
                # Target is wider or same - crop height
                crop_width = source_width
                crop_height = int(source_width / target_ratio)
            
            # Ensure even dimensions
            crop_width = max(2, crop_width - (crop_width % 2))
            crop_height = max(2, crop_height - (crop_height % 2))
            
            # Default centered offsets
            x_offset = (source_width - crop_width) // 2
            y_offset = (source_height - crop_height) // 2
            
            # Subject-aware offset adjustment
            if dominant_object and "center" in dominant_object:
                subject_x, subject_y = dominant_object["center"]
                ideal_x = int(subject_x - crop_width / 2)
                ideal_y = int(subject_y - crop_height / 2)
                x_offset = max(0, min(ideal_x, source_width - crop_width))
                y_offset = max(0, min(ideal_y, source_height - crop_height))
                logger.debug(f"Subject-aware crop: centering on ({subject_x}, {subject_y})")
            
            crop_filter = f"crop={crop_width}:{crop_height}:{x_offset}:{y_offset}"
            
            return {
                "x": x_offset,
                "y": y_offset,
                "width": crop_width,
                "height": crop_height,
                "filter": crop_filter,
                "mode": "crop"
            }
        else:
            # PAD MODE: Scale to fit, then pad to exact dimensions
            # No cropping, all content visible
            return {
                "x": 0,
                "y": 0,
                "width": source_width,
                "height": source_height,
                "out_width": out_width,
                "out_height": out_height,
                "filter": f"scale={out_width}:{out_height}:force_original_aspect_ratio=decrease,pad={out_width}:{out_height}:(ow-iw)/2:(oh-ih)/2:black",
                "mode": "pad"
            }
    
    def get_ffmpeg_filters(self, 
                          source_width: int, 
                          source_height: int,
                          output_width: int = None,
                          output_height: int = None,
                          dominant_object: Optional[Dict] = None) -> str:
        """
        Get complete FFmpeg filter chain.
        
        Args:
            source_width: Original video width
            source_height: Original video height  
            output_width: Target output width (auto-calculated if None)
            output_height: Target output height (auto-calculated if None)
            dominant_object: Optional subject position data
            
        Returns:
            FFmpeg filter string ready for -vf parameter
        """
        if output_width is None or output_height is None:
            output_width, output_height = self.calculate_output_resolution(source_width, source_height)
        
        params = self.calculate_crop(source_width, source_height, dominant_object)
        
        if params["mode"] == "crop":
            # Crop then scale
            return f"{params['filter']},scale={output_width}:{output_height}:flags=lanczos"
        else:
            # Already includes scale and pad
            return params["filter"]
    
    @staticmethod
    def needs_conversion(source_width: int, source_height: int, target_aspect: str) -> bool:
        """Check if aspect ratio conversion is needed."""
        target_tuple = ASPECT_RATIOS.get(target_aspect, (16, 9))
        target_ratio = target_tuple[0] / target_tuple[1]
        source_ratio = source_width / source_height
        return abs(source_ratio - target_ratio) > 0.1


def get_smart_crop_filter(source_width: int, source_height: int,
                          target_aspect: str = "9:16",
                          dominant_object: Optional[Dict] = None,
                          output_width: int = None,
                          output_height: int = None,
                          crop_fit: bool = True) -> str:
    """
    Convenience function to get FFmpeg filter string.
    
    Args:
        source_width: Original video width
        source_height: Original video height
        target_aspect: Target aspect ratio
        dominant_object: Optional subject position from YOLO
        output_width: Target output width (auto-calculated if None)
        output_height: Target output height (auto-calculated if None)
        crop_fit: If True, fill (crop). If False, contain (letterbox).
        
    Returns:
        FFmpeg filter string
    """
    cropper = SmartCropper(target_aspect, crop_fit=crop_fit)
    return cropper.get_ffmpeg_filters(
        source_width, source_height,
        output_width, output_height,
        dominant_object
    )


def calculate_dynamic_resolution(source_width: int, source_height: int, 
                                  target_aspect: str = "9:16",
                                  crop_fit: bool = True) -> Tuple[int, int]:
    """
    Calculate output resolution based on CROP FIT setting.
    
    Args:
        source_width: Original video width
        source_height: Original video height
        target_aspect: Target aspect ratio
        crop_fit: If True, fill (crop). If False, contain (letterbox).
        
    Returns:
        Tuple of (output_width, output_height)
    """
    cropper = SmartCropper(target_aspect, crop_fit=crop_fit)
    return cropper.calculate_output_resolution(source_width, source_height)
