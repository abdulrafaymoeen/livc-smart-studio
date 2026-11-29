import ffmpeg
import logging
from pathlib import Path
from typing import List, Optional, Dict
from src.planning.curator import Shot
from src.cv.smart_crop import SmartCropper, get_smart_crop_filter, calculate_dynamic_resolution
from src.assembly.export_profiles import get_ffmpeg_args, get_profile_for_aspect
from src.constants import (
    DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9,
    DEFAULT_WIDTH_9_16, DEFAULT_HEIGHT_9_16,
    DEFAULT_WIDTH_1_1, DEFAULT_HEIGHT_1_1,
    DEFAULT_WIDTH_4_5, DEFAULT_HEIGHT_4_5,
    SILENCE_THRESHOLD, SILENCE_DURATION
)

logger = logging.getLogger("LIVC.Composer")

class Composer:
    def __init__(self, output_dir: Path, aspect_ratio: str = "16:9"):
        """
        Initialize Composer with output directory and target aspect ratio.
        
        Args:
            output_dir: Directory to save rendered videos
            aspect_ratio: Target aspect ratio ("16:9", "9:16", "1:1")
        """
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True)
        self.aspect_ratio = aspect_ratio
        self.smart_cropper = SmartCropper(aspect_ratio) if aspect_ratio != "16:9" else None
        self._resolution_cache = {}  # Cache video resolutions to avoid repeated probing

    def render(self, timeline: List[Shot], output_filename: str = "curated_video.mp4", 
               audio_path: str = None, silence_mode: str = "off",
               add_transitions: bool = True, aspect_ratio: str = None,
               export_profile: str = None, beat_sync_mode: str = "off",
               crop_fit: bool = True, toggles:  Dict[str, bool] = None) -> Path:
        """
        Renders the timeline into a single MP4 file.
        
        Args:
            timeline: List of Shot objects to render
            output_filename: Output file name
            audio_path: Optional background music file (replaces original audio, with fades)
            silence_mode: "off" = keep audio, "mute_all" = no audio, "remove_silent" = cut silent parts
            add_transitions: Whether to add fade transitions
            aspect_ratio: Override aspect ratio (or use instance default)
            export_profile: Export profile name (e.g., 'youtube_1080p', 'instagram_reels')
            beat_sync_mode: "off" = disabled, "shake" = screen shake on beats, "scene_cut" = cut on beat
            crop_fit: If True, fill frame (crop). If False, contain (letterbox).
            toggles: Feature toggles (stabilization, color_grade, etc.)
        """
        output_path = self.output_dir / output_filename
        logger.info(f"Rendering {len(timeline)} shots to {output_path}...")
        
        # Use provided aspect ratio or fall back to instance default
        target_aspect = aspect_ratio or self.aspect_ratio
        needs_crop = target_aspect in ("9:16", "1:1", "4:5", "16:9")
        
        if needs_crop:
            logger.info(f"Smart Crop enabled for {target_aspect} (crop_fit={crop_fit})")
            cropper = SmartCropper(target_aspect, crop_fit=crop_fit)
        
        # Log audio mode
        logger.info(f"Audio mode: silence_mode={silence_mode}, music={'yes' if audio_path else 'no'}")
        if beat_sync_mode != "off":
            logger.info(f"Beat sync mode: {beat_sync_mode}")

        # Calculate Total Duration for Audio Trimming
        total_duration = sum(s.end - s.start for s in timeline)

        # Determine output dimensions based on aspect ratio
        if target_aspect == "9:16":
            out_width, out_height = DEFAULT_WIDTH_9_16, DEFAULT_HEIGHT_9_16
        elif target_aspect == "1:1":
            out_width, out_height = DEFAULT_WIDTH_1_1, DEFAULT_HEIGHT_1_1
        elif target_aspect == "4:5":
            out_width, out_height = DEFAULT_WIDTH_4_5, DEFAULT_HEIGHT_4_5
        else:
            out_width, out_height = DEFAULT_WIDTH_16_9, DEFAULT_HEIGHT_16_9  # Default 16:9

        # Create input streams
        video_streams = []
        audio_streams = []
        
        for i, shot in enumerate(timeline):
            try:
                # Input file
                inp = ffmpeg.input(shot.video_path)
                
                # Video: trim -> setpts
                v = inp.video.filter('trim', start=shot.start, end=shot.end).filter('setpts', 'PTS-STARTPTS')
                
                # Apply aspect ratio conversion if needed
                if needs_crop:
                    # Get input resolution for smart calculation
                    src_w, src_h = self._get_video_resolution(shot.video_path)
                    
                    if crop_fit:
                        # SMART CROP (Fill)
                        # Calculate optimal crop window (centering on subject if known)
                        cropper = SmartCropper(target_aspect, crop_fit=True)
                        crop_params = cropper.calculate_crop(src_w, src_h, shot.dominant_object)
                        
                        if crop_params['mode'] == 'crop':
                            # 1. Crop to aspect ratio (preserving subject)
                            v = v.filter('crop', 
                                       crop_params['width'], 
                                       crop_params['height'], 
                                       crop_params['x'], 
                                       crop_params['y'])
                            # 2. Scale to final output size
                            v = v.filter('scale', out_width, out_height)
                            
                        logger.debug(f"Shot {i}: Smart Crop applied ({crop_params['width']}x{crop_params['height']} -> {out_width}x{out_height})")
                        
                    else:
                        # CONTAIN MODE (Letterbox)
                        # Scale to fit, then pad center
                        v = v.filter('scale', f"min({out_width},iw*{out_height}/ih)", f"min({out_height},ih*{out_width}/iw)")
                        v = v.filter('pad', out_width, out_height, '(ow-iw)/2', '(oh-ih)/2', 'black')
                        
                        logger.debug(f"Shot {i}: Letterbox applied")
                
                # Feature Toggles
                if toggles:
                    if toggles.get('stabilization'):
                        # Basic Deshake (Single Pass)
                        # Detects jitters and smooths window
                        v = v.filter('deshake')
                        
                    if toggles.get('color_grade'):
                        # Basic Color Grading (Saturation + Contrast Boost)
                        # Saturation: 1.2, Contrast: 1.1, Brightness: 0
                        v = v.filter('eq', saturation=1.2, contrast=1.1)

                # Beat Sync: Screen shake effect
                if beat_sync_mode == "shake":
                    # Add subtle shake effect (random displacement)
                    # Parameters: amplitude and frequency based on shot position
                    shake_amp = 3  # pixels
                    shake_freq = 10  # Hz
                    v = v.filter('crop', f'iw-{shake_amp*2}', f'ih-{shake_amp*2}', 
                                f'{shake_amp}+{shake_amp}*sin(t*{shake_freq}*PI)',
                                f'{shake_amp}+{shake_amp}*sin(t*{shake_freq}*PI*1.3)')
                    v = v.filter('scale', out_width, out_height)
                
                # Intelligent transitions based on content relationship
                if add_transitions and len(timeline) > 1:
                    duration = shot.end - shot.start
                    
                    # Determine transition duration based on shot relationship
                    if i > 0:
                        prev_shot = timeline[i - 1]
                        # Get cooking stages for comparison (if available)
                        curr_stage = getattr(shot, 'cooking_stage', None)
                        prev_stage = getattr(prev_shot, 'cooking_stage', None)
                        
                        if curr_stage and prev_stage:
                            # Same cooking stage: quick cut
                            if curr_stage == prev_stage:
                                fade_in_dur = 0.1
                            # Stage progression: gentle cross-fade
                            elif curr_stage.value > prev_stage.value:
                                fade_in_dur = 0.3
                            # Going to HERO: slow cinematic fade
                            elif hasattr(curr_stage, 'name') and curr_stage.name == 'HERO':
                                fade_in_dur = 0.5
                            else:
                                fade_in_dur = 0.2
                        else:
                            fade_in_dur = 0.2
                        
                        v = v.filter('fade', t='in', st=0, d=fade_in_dur)
                    
                    # Fade out (match with next shot's fade in)
                    if i < len(timeline) - 1:
                        next_shot = timeline[i + 1]
                        curr_stage = getattr(shot, 'cooking_stage', None)
                        next_stage = getattr(next_shot, 'cooking_stage', None)
                        
                        if curr_stage and next_stage:
                            if curr_stage == next_stage:
                                fade_out_dur = 0.1
                            elif next_stage.value > curr_stage.value:
                                fade_out_dur = 0.3
                            elif hasattr(next_stage, 'name') and next_stage.name == 'HERO':
                                fade_out_dur = 0.5
                            else:
                                fade_out_dur = 0.2
                        else:
                            fade_out_dur = 0.2
                        
                        v = v.filter('fade', t='out', st=max(0, duration - fade_out_dur), d=fade_out_dur)
                
                video_streams.append(v)
                
                # Audio handling based on silence_mode
                logger.debug(f"Shot {i} audio processing: silence_mode={silence_mode}")
                if silence_mode == "mute_all":
                    # MUTE ALL: Generate silent audio for this clip
                    clip_duration = shot.end - shot.start
                    a = ffmpeg.input(f'anullsrc=r=48000:cl=stereo', f='lavfi', t=clip_duration)
                    audio_streams.append(a)
                    
                else:
                    # KEEP ORIGINAL or REMOVE SILENT PARTS
                    # Even if using external music, we might want to MIX it (unless mute_all)
                    a = inp.audio.filter('atrim', start=shot.start, end=shot.end).filter('asetpts', 'PTS-STARTPTS')
                    
                    if silence_mode == "remove_silent":
                        # Remove silent portions from audio
                        a = a.filter('silenceremove', 
                                    stop_periods=-1, 
                                    stop_threshold=f'{SILENCE_THRESHOLD}dB', 
                                    stop_duration=SILENCE_DURATION)
                    
                    # Audio transitions matching video
                    if add_transitions and len(timeline) > 1:
                        duration = shot.end - shot.start
                        if i > 0:
                            a = a.filter('afade', t='in', st=0, d=0.15)
                        if i < len(timeline) - 1:
                            a = a.filter('afade', t='out', st=max(0, duration - 0.15), d=0.15)
                    
                    audio_streams.append(a)
                
            except Exception as e:
                logger.error(f"Error preparing shot {i} from {shot.video_path}: {e}")
                continue
        
        if not video_streams:
            logger.error("No valid video streams to render.")
            raise ValueError("Empty timeline")

        # Get FFmpeg encoding settings from export profile
        target_aspect = aspect_ratio or self.aspect_ratio
        profile_name = export_profile or get_profile_for_aspect(target_aspect)
        ffmpeg_args = get_ffmpeg_args(profile_name)
        logger.info(f"Using export profile: {profile_name}")

        # Validate audio path if provided
        if audio_path:
            audio_file = Path(audio_path)
            if not audio_file.exists():
                logger.warning(f"Audio file not found: {audio_path}, proceeding without music")
                audio_path = None

        # Concatenation and output
        # Ensure audio streams match video streams
        if len(video_streams) != len(audio_streams):
            logger.warning(f"Stream count mismatch: {len(video_streams)} video, {len(audio_streams)} audio - Padding with silence")
            while len(audio_streams) < len(video_streams):
                audio_streams.append(ffmpeg.input('anullsrc=r=48000:cl=stereo', f='lavfi', t=1.0))
        
        # Interleave video and audio streams as pairs
        interleaved = []
        for v, a in zip(video_streams, audio_streams):
            interleaved.append(v)
            interleaved.append(a)
        

        # Concat Main Track (Video + Original Audio)
        # Note: Even if 'mute_all', we generated silent audio streams, so a=1 is safe
        joined = ffmpeg.concat(*interleaved, v=1, a=1).node
        main_v = joined[0]
        main_a = joined[1]

        # Final Output Composition
        if audio_path:
            # Background music setup
            bg_music = (ffmpeg.input(audio_path)
                       .audio
                       .filter('aloop', loop=-1, size=2e+09)
                       .filter('atrim', duration=total_duration)
                       .filter('afade', t='in', st=0, d=1.5)
                       .filter('afade', t='out', st=max(0, total_duration - 2.0), d=2.0))
            
            if silence_mode == "mute_all":
                # Video + Music (Only) - Replace silent original track
                output_node = ffmpeg.output(main_v, bg_music, str(output_path), **ffmpeg_args)
            else:
                # Video + Mixed Audio (Original + Music)
                
                # Check for Audio Ducking Toggle
                use_ducking = toggles.get('audio_ducking', False) if toggles else False
                
                if use_ducking:
                    logger.info("Applying Sidechain Audio Ducking...")
                    # Split main audio (voice) into two streams: one for output, one for control
                    split = main_a.filter('asplit', 2)
                    voice_out = split[0]
                    voice_control = split[1]
                    
                    # Apply sidechain compression to background music
                    # When voice_control is loud, bg_music gets quieter
                    ducked_music = ffmpeg.filter(
                        [bg_music, voice_control], 
                        'sidechaincompress', 
                        threshold=0.015,  # Trigger level
                        ratio=10,         # Compression ratio
                        attack=50,        # Attack time ms
                        release=300       # Release time ms
                    )
                    
                    # Mix voice + ducked music
                    mixed_audio = ffmpeg.filter([voice_out, ducked_music], 'amix', inputs=2, duration='first')
                else:
                    # Static Ducking (Simple volume drop)
                    logger.info("Applying Static Audio Mixing (Volume 0.6)...")
                    bg_music_low = bg_music.filter('volume', 0.6)
                    mixed_audio = ffmpeg.filter([main_a, bg_music_low], 'amix', inputs=2, duration='first')

                output_node = ffmpeg.output(main_v, mixed_audio, str(output_path), **ffmpeg_args)
            
        else:
            # Standard Output (Original Audio Only)
            output_node = ffmpeg.output(main_v, main_a, str(output_path), **ffmpeg_args)
        
        try:
            output_node.overwrite_output().run(capture_stdout=True, capture_stderr=True)
            logger.info("Render complete.")
            return output_path
            
        except ffmpeg.Error as e:
            err_msg = e.stderr.decode('utf8') if e.stderr else str(e)
            # Extract just the error line(s) from verbose FFmpeg output
            error_lines = [l for l in err_msg.split('\n') if l.strip() and 
                          ('Error' in l or 'error' in l or 'No such file' in l or 'Invalid' in l)]
            clean_error = '\n'.join(error_lines[-3:]) if error_lines else err_msg[-500:]
            logger.error(f"FFmpeg failed: {clean_error}")
            raise RuntimeError(f"Render failed: {clean_error}")

    def _get_video_resolution(self, video_path: str) -> tuple:
        """Get video resolution (width, height), using cache."""
        if video_path in self._resolution_cache:
            return self._resolution_cache[video_path]
        
        try:
            probe = ffmpeg.probe(video_path)
            video_stream = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)
            if video_stream:
                w = int(video_stream['width'])
                h = int(video_stream['height'])
                # Handle rotation tag (if video is 90deg, swap w/h)
                tags = video_stream.get('tags', {})
                rotate = tags.get('rotate', '0')
                if rotate in ['90', '270', '-90']:
                    w, h = h, w
                    
                self._resolution_cache[video_path] = (w, h)
                return w, h
        except Exception as e:
            logger.warning(f"Failed to probe {video_path}: {e}")
            
        # Fallback (assume 1080p if probe fails to prevent crash)
        return 1920, 1080
