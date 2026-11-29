"""
Image Handler - Ken Burns Effect for Still Images
Converts static images to dynamic video clips with pan/zoom animations.
"""

import ffmpeg
import logging
from pathlib import Path
from typing import Tuple, Optional
import os
from src.constants import DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9

logger = logging.getLogger("LIVC.ImageHandler")


class ImageHandler:
    """Handles conversion of still images to animated video clips."""
    
    SUPPORTED_FORMATS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff'}
    
    def __init__(self, output_dir: Path, default_duration: float = 4.0):
        """
        Args:
            output_dir: Directory to save generated video clips
            default_duration: Default duration for image clips in seconds
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.default_duration = default_duration
        self.temp_dir = self.output_dir / ".image_clips"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def is_image(cls, file_path: Path) -> bool:
        """Check if file is a supported image format."""
        return file_path.suffix.lower() in cls.SUPPORTED_FORMATS
    
    def get_image_dimensions(self, image_path: Path) -> Tuple[int, int]:
        """Get image width and height using ffprobe."""
        try:
            probe = ffmpeg.probe(str(image_path))
            video_info = next(s for s in probe['streams'] if s['codec_type'] == 'video')
            return int(video_info['width']), int(video_info['height'])
        except Exception as e:
            logger.warning(f"Could not probe image {image_path}: {e}")
            return DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9  # Default fallback
    
    def detect_orientation(self, width: int, height: int) -> str:
        """Detect image orientation: portrait, landscape, or square."""
        ratio = width / height
        if ratio > 1.2:
            return "landscape"
        elif ratio < 0.8:
            return "portrait"
        else:
            return "square"
    
    def generate_ken_burns_clip(
        self, 
        image_path: Path, 
        duration: float = None,
        output_resolution: Tuple[int, int] = (DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9),
        fps: int = 30
    ) -> Optional[Path]:
        """
        Generate a video clip from an image with Ken Burns effect.
        
        Args:
            image_path: Path to source image
            duration: Duration of output clip in seconds
            output_resolution: Target video resolution (width, height)
            fps: Frames per second
            
        Returns:
            Path to generated video clip, or None on failure
        """
        if duration is None:
            duration = self.default_duration
            
        output_path = self.temp_dir / f"{image_path.stem}_kb.mp4"
        
        try:
            width, height = self.get_image_dimensions(image_path)
            orientation = self.detect_orientation(width, height)
            out_w, out_h = output_resolution
            
            # Ken Burns parameters based on orientation
            # Start with slight zoom out, end zoomed in (creates forward motion effect)
            if orientation == "landscape":
                # Pan from left to right while zooming in slightly
                zoom_start = 1.0
                zoom_end = 1.15
                # Pan expression: start at 10% from left, end at 10% from right
                pan_x = f"'if(gte(t,0), (iw-ow)/2 + ((iw-ow)*0.3)*(t/{duration}) - (iw-ow)*0.15, 0)'"
                pan_y = "'(ih-oh)/2'"
            elif orientation == "portrait":
                # Pan from top to bottom while zooming
                zoom_start = 1.0
                zoom_end = 1.2
                pan_x = "'(iw-ow)/2'"
                pan_y = f"'if(gte(t,0), (ih-oh)*0.1 + ((ih-oh)*0.5)*(t/{duration}), 0)'"
            else:
                # Square: zoom in from center
                zoom_start = 1.0
                zoom_end = 1.25
                pan_x = "'(iw-ow)/2'"
                pan_y = "'(ih-oh)/2'"
            
            # Calculate zoom expression (gradual zoom)
            zoom_expr = f"'if(lte(zoom,1.0),{zoom_start},(zoom+{(zoom_end-zoom_start)/(duration*fps)}))'"
            
            # Build the FFmpeg filter chain
            # 1. Scale image to be larger than output (for zooming headroom)
            scale_factor = 1.3
            scaled_w = int(out_w * scale_factor)
            scaled_h = int(out_h * scale_factor)
            
            # Use zoompan filter for Ken Burns effect
            zoompan_filter = (
                f"zoompan=z={zoom_expr}:x={pan_x}:y={pan_y}"
                f":d={int(duration * fps)}:s={out_w}x{out_h}:fps={fps}"
            )
            
            # Build and run FFmpeg command
            (
                ffmpeg
                .input(str(image_path), loop=1, framerate=fps)
                .filter('scale', f'{scaled_w}:{scaled_h}', flags='lanczos')
                .filter_('zoompan', 
                         z=zoom_expr,
                         x=pan_x,
                         y=pan_y,
                         d=int(duration * fps),
                         s=f'{out_w}x{out_h}',
                         fps=fps)
                .output(str(output_path), 
                        t=duration,
                        vcodec='libx264',
                        preset='medium',
                        crf=18,
                        pix_fmt='yuv420p',
                        **{'an': None})  # No audio
                .overwrite_output()
                .run(capture_stdout=True, capture_stderr=True)
            )
            
            logger.info(f"Generated Ken Burns clip: {output_path.name} ({duration}s)")
            return output_path
            
        except ffmpeg.Error as e:
            logger.error(f"FFmpeg error generating Ken Burns for {image_path.name}: {e.stderr.decode() if e.stderr else e}")
            return None
        except Exception as e:
            logger.error(f"Error generating Ken Burns clip for {image_path.name}: {e}")
            return None
    
    def process_images_in_folder(
        self, 
        folder: Path, 
        output_resolution: Tuple[int, int] = (DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9)
    ) -> list:
        """
        Process all images in a folder and generate Ken Burns clips.
        
        Args:
            folder: Folder to scan for images
            output_resolution: Target video resolution
            
        Returns:
            List of paths to generated video clips
        """
        folder = Path(folder)
        generated_clips = []
        
        image_files = [f for f in folder.iterdir() if self.is_image(f)]
        image_files.sort(key=lambda f: f.stat().st_mtime)  # Sort by modification time
        
        logger.info(f"Found {len(image_files)} images in {folder.name}")
        
        for img_path in image_files:
            clip_path = self.generate_ken_burns_clip(
                img_path, 
                output_resolution=output_resolution
            )
            if clip_path:
                generated_clips.append({
                    'source_image': img_path,
                    'video_clip': clip_path,
                    'creation_time': img_path.stat().st_mtime
                })
        
        return generated_clips
    
    def cleanup(self):
        """Remove temporary generated clips."""
        try:
            for f in self.temp_dir.iterdir():
                if f.suffix == '.mp4':
                    f.unlink()
            logger.debug("Cleaned up temporary image clips")
        except Exception as e:
            logger.warning(f"Cleanup failed: {e}")
