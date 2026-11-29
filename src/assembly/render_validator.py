"""
Render Validator for LIVC Pipeline

Phase 3 of the 4-phase architecture:
- Validates all source files exist
- Calculates exact frame counts
- Determines crop windows per clip
- Builds FFmpeg filter graph
- Produces RenderManifest for deterministic encoding

Called just before render, after planning is complete.
"""
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
import subprocess
import json

from src.planning.timeline_planner import TimelinePlan, ClipPlan
from src.cv.smart_crop import SmartCropper, calculate_dynamic_resolution

logger = logging.getLogger("LIVC.RenderValidator")


@dataclass
class RenderClip:
    """
    Frame-accurate render specification for a single clip.
    """
    source_path: str
    start_frame: int
    end_frame: int
    start_time: float
    end_time: float
    
    # Crop/scale parameters
    crop_x: int = 0
    crop_y: int = 0
    crop_w: int = 0
    crop_h: int = 0
    scale_w: int = 0
    scale_h: int = 0
    
    # FFmpeg filter strings for this clip
    filters: List[str] = field(default_factory=list)
    
    # Audio handling
    mute_audio: bool = False
    silence_filter: Optional[str] = None  # silenceremove filter if needed
    
    # Transition frames
    fade_in_frames: int = 0
    fade_out_frames: int = 0


@dataclass
class AudioMix:
    """Audio mixing specification."""
    original_audio: bool = True  # Include video's audio
    background_music: Optional[str] = None  # Path to music file
    music_volume: float = 0.5
    fade_in_duration: float = 1.5
    fade_out_duration: float = 2.0


@dataclass
class RenderManifest:
    """
    Complete render specification, ready for FFmpeg execution.
    
    Contains all frame-accurate, deterministic information
    needed to produce the final video.
    """
    clips: List[RenderClip] = field(default_factory=list)
    audio: AudioMix = field(default_factory=AudioMix)
    
    # Output parameters
    output_width: int = 1920
    output_height: int = 1080
    output_fps: float = 30.0
    total_frames: int = 0
    total_duration: float = 0.0
    
    # Encoding settings
    codec: str = "libx264"
    preset: str = "medium"
    crf: int = 23
    
    # Beat sync effects
    apply_shake: bool = False
    shake_intensity: float = 2.0
    
    # Crop fit mode
    crop_fit: bool = True  # True = fill (crop), False = contain (letterbox)


class RenderValidator:
    """
    Validates timeline plan and produces RenderManifest.
    
    Ensures all sources exist, calculates exact frames,
    and prepares deterministic render specification.
    """
    
    def __init__(self):
        self.cropper = SmartCropper()
    
    def validate(
        self,
        plan: TimelinePlan,
        aspect_ratio: str = "16:9",
        crop_fit: bool = True,
        beat_sync_mode: str = "off"
    ) -> RenderManifest:
        """
        Validate timeline plan and create render manifest.
        
        Args:
            plan: TimelinePlan from TimelinePlanner
            aspect_ratio: Target aspect ratio ("16:9", "9:16", "1:1")
            crop_fit: True = fill/crop, False = contain/letterbox
            beat_sync_mode: "off", "shake", or "scene_cut"
            
        Returns:
            RenderManifest ready for FFmpeg
        """
        # Validate source files
        missing = self._validate_sources(plan)
        if missing:
            logger.error(f"Missing source files: {missing}")
            raise FileNotFoundError(f"Missing: {', '.join(missing)}")
        
        # Determine output resolution
        source_dims = self._get_source_dimensions(plan.clips[0].shot.video_path)
        out_w, out_h = calculate_dynamic_resolution(
            source_dims[0], source_dims[1], aspect_ratio, crop_fit
        )
        
        # Get FPS from first clip
        fps = self._get_fps(plan.clips[0].shot.video_path)
        
        # Build render clips
        render_clips = []
        for clip_plan in plan.clips:
            render_clip = self._build_render_clip(
                clip_plan, out_w, out_h, fps, 
                aspect_ratio, crop_fit, plan.silence_mode
            )
            render_clips.append(render_clip)
        
        # Calculate totals
        total_frames = sum(rc.end_frame - rc.start_frame for rc in render_clips)
        total_duration = total_frames / fps
        
        # Build audio mix
        audio = AudioMix(
            original_audio=plan.silence_mode != "mute_all",
            background_music=plan.audio_path
        )
        
        manifest = RenderManifest(
            clips=render_clips,
            audio=audio,
            output_width=out_w,
            output_height=out_h,
            output_fps=fps,
            total_frames=total_frames,
            total_duration=total_duration,
            apply_shake=beat_sync_mode == "shake",
            crop_fit=crop_fit
        )
        
        logger.info(
            f"Render manifest: {len(render_clips)} clips, "
            f"{out_w}x{out_h}@{fps}fps, {total_duration:.1f}s"
        )
        
        return manifest
    
    def _validate_sources(self, plan: TimelinePlan) -> List[str]:
        """Check all source files exist."""
        missing = []
        for clip in plan.clips:
            if not Path(clip.shot.video_path).exists():
                missing.append(clip.shot.video_path)
        return missing
    
    def _get_source_dimensions(self, video_path: str) -> Tuple[int, int]:
        """Get video dimensions using FFprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "json",
                str(video_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(result.stdout)
            stream = data["streams"][0]
            return stream["width"], stream["height"]
        except Exception as e:
            logger.warning(f"Failed to get dimensions: {e}")
            return 1920, 1080
    
    def _get_fps(self, video_path: str) -> float:
        """Get video FPS using FFprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-select_streams", "v:0",
                "-show_entries", "stream=r_frame_rate",
                "-of", "json",
                str(video_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(result.stdout)
            fps_str = data["streams"][0]["r_frame_rate"]
            if "/" in fps_str:
                num, den = map(int, fps_str.split("/"))
                return num / den
            return float(fps_str)
        except Exception as e:
            logger.warning(f"Failed to get FPS: {e}")
            return 30.0
    
    def _build_render_clip(
        self,
        clip_plan: ClipPlan,
        out_w: int, out_h: int,
        fps: float,
        aspect_ratio: str,
        crop_fit: bool,
        silence_mode: str
    ) -> RenderClip:
        """Build frame-accurate render clip specification."""
        shot = clip_plan.shot
        
        # Calculate frame numbers
        start_frame = int(clip_plan.in_point * fps)
        end_frame = int(clip_plan.out_point * fps)
        
        # Get source dimensions for crop calculation
        src_w, src_h = self._get_source_dimensions(shot.video_path)
        
        # Calculate crop window (centered or subject-aware)
        crop_x, crop_y, crop_w, crop_h = self._calculate_crop(
            src_w, src_h, out_w, out_h, crop_fit,
            shot.dominant_object
        )
        
        # Build filters
        filters = self._build_clip_filters(
            crop_x, crop_y, crop_w, crop_h,
            out_w, out_h, aspect_ratio, crop_fit
        )
        
        # Calculate transition frames
        fade_in_frames = int(clip_plan.transition_in.duration * fps)
        fade_out_frames = int(clip_plan.transition_out.duration * fps)
        
        # Silence handling
        silence_filter = None
        if silence_mode == "remove_silent":
            silence_filter = "silenceremove=start_periods=1:start_silence=0.3:start_threshold=-35dB"
        
        return RenderClip(
            source_path=shot.video_path,
            start_frame=start_frame,
            end_frame=end_frame,
            start_time=clip_plan.in_point,
            end_time=clip_plan.out_point,
            crop_x=crop_x,
            crop_y=crop_y,
            crop_w=crop_w,
            crop_h=crop_h,
            scale_w=out_w,
            scale_h=out_h,
            filters=filters,
            mute_audio=silence_mode == "mute_all",
            silence_filter=silence_filter,
            fade_in_frames=fade_in_frames,
            fade_out_frames=fade_out_frames
        )
    
    def _calculate_crop(
        self,
        src_w: int, src_h: int,
        out_w: int, out_h: int,
        crop_fit: bool,
        dominant_object: Optional[Dict]
    ) -> Tuple[int, int, int, int]:
        """
        Calculate crop window for aspect ratio conversion.
        
        If dominant_object is provided, centers crop around it.
        Otherwise, uses center crop.
        """
        src_ratio = src_w / src_h
        out_ratio = out_w / out_h
        
        if crop_fit:
            # Fill mode: preserve smaller dimension, crop larger
            if src_ratio > out_ratio:
                # Source is wider - crop width
                crop_h = src_h
                crop_w = int(src_h * out_ratio)
            else:
                # Source is taller - crop height
                crop_w = src_w
                crop_h = int(src_w / out_ratio)
        else:
            # Contain mode: no cropping, will add letterbox/pillarbox
            return 0, 0, src_w, src_h
        
        # Center crop by default
        crop_x = (src_w - crop_w) // 2
        crop_y = (src_h - crop_h) // 2
        
        # Adjust for subject if available
        if dominant_object and "center" in dominant_object:
            cx, cy = dominant_object["center"]
            # Offset crop to center on subject
            crop_x = max(0, min(src_w - crop_w, int(cx * src_w) - crop_w // 2))
            crop_y = max(0, min(src_h - crop_h, int(cy * src_h) - crop_h // 2))
        
        return crop_x, crop_y, crop_w, crop_h
    
    def _build_clip_filters(
        self,
        crop_x: int, crop_y: int,
        crop_w: int, crop_h: int,
        out_w: int, out_h: int,
        aspect_ratio: str,
        crop_fit: bool
    ) -> List[str]:
        """Build FFmpeg filter strings for the clip."""
        filters = []
        
        if crop_fit and crop_w > 0 and crop_h > 0:
            # Crop then scale
            filters.append(f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}")
            filters.append(f"scale={out_w}:{out_h}")
        else:
            # Scale to fit, then pad (letterbox/pillarbox)
            filters.append(f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease")
            filters.append(f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black")
        
        return filters


def create_render_manifest(
    plan: TimelinePlan,
    aspect_ratio: str = "16:9",
    crop_fit: bool = True,
    beat_sync_mode: str = "off"
) -> RenderManifest:
    """Create render manifest from timeline plan."""
    validator = RenderValidator()
    return validator.validate(plan, aspect_ratio, crop_fit, beat_sync_mode)
