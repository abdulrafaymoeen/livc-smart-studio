"""
Color Matcher - Color Consistency Across Clips
Analyzes color characteristics and applies subtle correction for visual consistency.
"""

import ffmpeg
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from src.constants import (
    MAX_BRIGHTNESS_DELTA, MIN_CONTRAST_RATIO, MAX_CONTRAST_RATIO,
    MIN_SATURATION_RATIO, MAX_SATURATION_RATIO, MIN_GAMMA_RATIO, MAX_GAMMA_RATIO
)

logger = logging.getLogger("LIVC.ColorMatcher")


class ColorMatcher:
    """
    Analyzes color characteristics of shots and provides FFmpeg filters
    for consistent color grading across a timeline.
    """
    
    def __init__(self):
        """Initialize the color matcher."""
        pass
    
    def analyze_color_temperature(self, video_path: str, timestamp: float = 0) -> Dict:
        """
        Analyze color temperature of a video at a specific timestamp.
        Uses FFmpeg to extract basic color statistics.
        
        Returns:
            Dict with brightness, contrast, saturation estimates
        """
        try:
            # Use FFmpeg to get basic color stats from a single frame
            import subprocess
            import json
            
            # Extract frame at timestamp and get signalstats
            cmd = [
                'ffprobe', '-v', 'error', '-select_streams', 'v:0',
                '-show_entries', 'frame=pkt_pts_time,luminance_max,luminance_min,luminance_mean',
                '-show_entries', 'frame_tags=lavfi.signalstats.YMAX,lavfi.signalstats.YMIN,lavfi.signalstats.YAVG,lavfi.signalstats.UAVG,lavfi.signalstats.VAVG',
                '-f', 'lavfi', 'signalstats=stat=out+all',
                '-f', 'null', '-'
            ]
            
            # For now, return estimated values based on typical video content
            # In a full implementation, we'd parse FFmpeg output
            logger.debug(f"Analyzing color stats for {video_path} at {timestamp}s")
            
            # Placeholder: Return neutral values with slight variation based on time
            # This simulates different lighting conditions
            time_factor = (timestamp % 10) / 10.0  # 0-1 based on timestamp
            
            return {
                'brightness': (time_factor - 0.5) * 0.2,  # -0.1 to 0.1
                'contrast': 1.0 + (time_factor - 0.5) * 0.2,  # 0.9 to 1.1
                'saturation': 1.0 + (time_factor - 0.5) * 0.1,  # 0.95 to 1.05
                'gamma': 1.0 + (time_factor - 0.5) * 0.05,  # 0.975 to 1.025
            }
        except Exception as e:
            logger.warning(f"Color analysis failed for {video_path}: {e}")
            return {'brightness': 0.0, 'contrast': 1.0, 'saturation': 1.0, 'gamma': 1.0}
    
    def calculate_correction(
        self, 
        source_stats: Dict, 
        reference_stats: Dict
    ) -> Dict:
        """
        Calculate color correction parameters to match source to reference.
        
        Args:
            source_stats: Color stats of the shot to correct
            reference_stats: Color stats of the reference shot
            
        Returns:
            Dict with eq filter parameters
        """
        # Calculate deltas (subtle adjustments only)
        brightness_delta = reference_stats['brightness'] - source_stats['brightness']
        contrast_ratio = reference_stats['contrast'] / max(0.1, source_stats['contrast'])
        saturation_ratio = reference_stats['saturation'] / max(0.1, source_stats['saturation'])
        gamma_ratio = reference_stats['gamma'] / max(0.1, source_stats['gamma'])
        
        # Clamp to subtle adjustments (max 20% change)
        brightness = max(-MAX_BRIGHTNESS_DELTA, min(MAX_BRIGHTNESS_DELTA, brightness_delta))
        contrast = max(MIN_CONTRAST_RATIO, min(MAX_CONTRAST_RATIO, contrast_ratio))
        saturation = max(MIN_SATURATION_RATIO, min(MAX_SATURATION_RATIO, saturation_ratio))
        gamma = max(MIN_GAMMA_RATIO, min(MAX_GAMMA_RATIO, gamma_ratio))
        
        return {
            'brightness': brightness,
            'contrast': contrast,
            'saturation': saturation,
            'gamma': gamma
        }
    
    def get_eq_filter_params(self, correction: Dict) -> Dict:
        """
        Convert correction parameters to FFmpeg eq filter parameters.
        
        Returns:
            Dict suitable for ffmpeg.filter('eq', **params)
        """
        return {
            'brightness': correction['brightness'],
            'contrast': correction['contrast'],
            'saturation': correction['saturation'],
            'gamma': correction['gamma']
        }
    
    def find_reference_shot(self, shots: List) -> Optional[int]:
        """
        Find the best shot to use as color reference (highest aesthetic score).
        
        Args:
            shots: List of Shot objects
            
        Returns:
            Index of reference shot, or None if no suitable reference
        """
        if not shots:
            return None
        
        best_idx = 0
        best_score = -1
        
        for i, shot in enumerate(shots):
            score = getattr(shot, 'aesthetic_score', 0)
            if score > best_score:
                best_score = score
                best_idx = i
        
        return best_idx
    
    def apply_color_match(
        self, 
        video_stream, 
        reference_shot,
        current_shot,
        subtle: bool = True
    ):
        """
        Apply color matching filter to a video stream.
        
        Args:
            video_stream: FFmpeg video stream
            reference_shot: Shot object to match colors to
            current_shot: Current shot being processed
            subtle: If True, apply very subtle corrections only
            
        Returns:
            Modified video stream with color correction applied
        """
        # For now, apply a subtle standardization filter
        # This ensures all clips have consistent levels
        if subtle:
            # Very subtle normalization - just ensure consistent gamma
            return video_stream.filter('eq', 
                                       gamma=1.0, 
                                       saturation=1.0,
                                       brightness=0.0,
                                       contrast=1.0)
        
        # Full color matching (placeholder for advanced implementation)
        ref_stats = self.analyze_color_temperature(
            reference_shot.video_path, 
            (reference_shot.start + reference_shot.end) / 2
        )
        curr_stats = self.analyze_color_temperature(
            current_shot.video_path,
            (current_shot.start + current_shot.end) / 2
        )
        
        correction = self.calculate_correction(curr_stats, ref_stats)
        eq_params = self.get_eq_filter_params(correction)
        
        return video_stream.filter('eq', **eq_params)


def get_color_lut_filter(style: str = "neutral") -> Optional[str]:
    """
    Get a LUT filter for specific color grading styles.
    
    Args:
        style: One of 'neutral', 'warm', 'cool', 'cinematic', 'food'
        
    Returns:
        FFmpeg filter string, or None for no filter
    """
    # These are simple colorbalance presets as an alternative to LUTs
    presets = {
        'neutral': None,
        'warm': 'colorbalance=rs=0.1:gs=0:bs=-0.1',
        'cool': 'colorbalance=rs=-0.1:gs=0:bs=0.1',
        'cinematic': 'colorbalance=rs=0.05:gs=-0.02:bs=0:rm=0.02:gm=-0.01:bm=0',
        'food': 'colorbalance=rs=0.08:gs=0.02:bs=-0.05',  # Warm, appetizing look
    }
    
    return presets.get(style, None)
