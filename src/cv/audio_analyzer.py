"""
Audio Analyzer for LIVC Pipeline

Provides comprehensive audio analysis for video clips:
    - Silence detection and mapping
    - Voice activity detection (VAD)
    - Audio energy profiling
    - Beat detection for rhythm-based editing

All analysis is cached per-project for fast timeline regeneration.
"""
import logging
import subprocess
import json
import re
from pathlib import Path
from typing import List, Tuple, Optional, Dict
from dataclasses import dataclass, field, asdict

logger = logging.getLogger("LIVC.AudioAnalyzer")


@dataclass
class AudioProfile:
    """
    Complete audio analysis for a video clip.
    
    Stored in project cache and used by TimelinePlanner
    for accurate duration calculations.
    """
    # Silence regions: [(start, end), ...]
    silence_regions: List[Tuple[float, float]] = field(default_factory=list)
    
    # Voice activity regions: [(start, end), ...]
    voice_regions: List[Tuple[float, float]] = field(default_factory=list)
    
    # Audio energy per 0.1s window (normalized 0-1)
    energy_profile: List[float] = field(default_factory=list)
    
    # Summary stats
    total_silence_duration: float = 0.0
    total_voice_duration: float = 0.0
    has_speech: bool = False
    average_energy: float = 0.0
    peak_energy: float = 0.0
    
    # Duration after silence removal
    effective_duration: float = 0.0
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "AudioProfile":
        # Convert lists of lists back to tuples
        if "silence_regions" in data:
            data["silence_regions"] = [tuple(r) for r in data["silence_regions"]]
        if "voice_regions" in data:
            data["voice_regions"] = [tuple(r) for r in data["voice_regions"]]
        return cls(**data)


@dataclass
class BeatProfile:
    """
    Beat analysis for background music.
    
    Used to snap clip boundaries to beat timestamps
    for rhythm-synchronized editing.
    """
    bpm: float = 0.0
    beat_timestamps: List[float] = field(default_factory=list)
    downbeat_timestamps: List[float] = field(default_factory=list)  # Stronger beats (1 of 4)
    duration: float = 0.0
    
    def get_nearest_beat(self, time: float) -> float:
        """Find the nearest beat timestamp to a given time."""
        if not self.beat_timestamps:
            return time
        
        nearest = min(self.beat_timestamps, key=lambda t: abs(t - time))
        return nearest
    
    def snap_to_beat(self, time: float, tolerance: float = 0.2) -> float:
        """
        Snap time to nearest beat if within tolerance.
        
        Args:
            time: Time in seconds
            tolerance: Maximum snap distance in seconds
            
        Returns:
            Snapped time (or original if no beat nearby)
        """
        nearest = self.get_nearest_beat(time)
        if abs(nearest - time) <= tolerance:
            return nearest
        return time
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "BeatProfile":
        return cls(**data)


class AudioAnalyzer:
    """
    Analyzes audio characteristics of video files.
    
    Uses FFmpeg for robust audio extraction and analysis.
    Results are cached in project .livc/ folder.
    """
    
    # Silence detection thresholds
    SILENCE_THRESHOLD_DB = -35  # dB threshold for silence
    SILENCE_MIN_DURATION = 0.3  # Minimum silence duration in seconds
    
    # Voice activity detection
    VOICE_LOW_FREQ = 85  # Hz - lower bound of human voice
    VOICE_HIGH_FREQ = 3000  # Hz - upper bound for speech clarity
    
    def __init__(self):
        self._ffmpeg_available = self._check_ffmpeg()
    
    def _check_ffmpeg(self) -> bool:
        """Check if FFmpeg is available."""
        try:
            subprocess.run(
                ["ffprobe", "-version"],
                capture_output=True,
                check=True
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning("FFmpeg/FFprobe not found. Audio analysis disabled.")
            return False
    
    def analyze_video_audio(self, video_path: Path, clip_start: float = 0, 
                            clip_end: float = None) -> AudioProfile:
        """
        Perform comprehensive audio analysis on a video clip.
        
        Args:
            video_path: Path to video file
            clip_start: Start time of clip in seconds
            clip_end: End time of clip (None = full duration)
            
        Returns:
            AudioProfile with all analysis results
        """
        if not self._ffmpeg_available:
            return AudioProfile()
        
        video_path = Path(video_path)
        if not video_path.exists():
            logger.error(f"Video file not found: {video_path}")
            return AudioProfile()
        
        # Get video duration if clip_end not specified
        if clip_end is None:
            clip_end = self._get_duration(video_path)
        
        clip_duration = clip_end - clip_start
        
        # Detect silence regions
        silence_regions = self._detect_silence(video_path, clip_start, clip_end)
        total_silence = sum(end - start for start, end in silence_regions)
        
        # Calculate voice activity (inverse of silence for now)
        voice_regions = self._invert_regions(silence_regions, clip_start, clip_end)
        total_voice = sum(end - start for start, end in voice_regions)
        
        # Get energy profile
        energy_profile = self._get_energy_profile(video_path, clip_start, clip_end)
        avg_energy = sum(energy_profile) / len(energy_profile) if energy_profile else 0
        peak_energy = max(energy_profile) if energy_profile else 0
        
        # Effective duration after silence removal
        effective_duration = clip_duration - total_silence
        
        profile = AudioProfile(
            silence_regions=silence_regions,
            voice_regions=voice_regions,
            energy_profile=energy_profile,
            total_silence_duration=total_silence,
            total_voice_duration=total_voice,
            has_speech=total_voice > 0.5,  # At least 0.5s of non-silence
            average_energy=avg_energy,
            peak_energy=peak_energy,
            effective_duration=max(0.5, effective_duration)  # Minimum 0.5s
        )
        
        logger.debug(
            f"Audio analysis for {video_path.name}[{clip_start:.1f}-{clip_end:.1f}]: "
            f"silence={total_silence:.1f}s, effective={effective_duration:.1f}s"
        )
        
        return profile
    
    def _detect_silence(self, video_path: Path, start: float, end: float) -> List[Tuple[float, float]]:
        """
        Detect silent regions using FFmpeg silencedetect filter.
        
        Returns list of (start, end) tuples for silent regions.
        """
        try:
            cmd = [
                "ffmpeg", "-hide_banner",
                "-ss", str(start),
                "-t", str(end - start),
                "-i", str(video_path),
                "-af", f"silencedetect=noise={self.SILENCE_THRESHOLD_DB}dB:d={self.SILENCE_MIN_DURATION}",
                "-f", "null", "-"
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse silence detection output
            stderr = result.stderr
            regions = []
            
            # Find all silence_start and silence_end pairs
            starts = re.findall(r"silence_start: ([\d.]+)", stderr)
            ends = re.findall(r"silence_end: ([\d.]+)", stderr)
            
            for s, e in zip(starts, ends):
                region_start = float(s) + start  # Offset by clip start
                region_end = float(e) + start
                regions.append((region_start, region_end))
            
            # Handle case where silence extends to end of clip
            if len(starts) > len(ends):
                regions.append((float(starts[-1]) + start, end))
            
            return regions
            
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
            logger.warning(f"Silence detection failed: {e}")
            return []
    
    def _invert_regions(self, regions: List[Tuple[float, float]], 
                        start: float, end: float) -> List[Tuple[float, float]]:
        """Invert regions to get non-silent (voice) regions."""
        if not regions:
            return [(start, end)]
        
        inverted = []
        current = start
        
        for region_start, region_end in sorted(regions):
            if region_start > current:
                inverted.append((current, region_start))
            current = max(current, region_end)
        
        if current < end:
            inverted.append((current, end))
        
        return inverted
    
    def _get_energy_profile(self, video_path: Path, start: float, end: float, 
                            window: float = 0.1) -> List[float]:
        """
        Get audio energy profile in fixed-size windows.
        
        Returns list of normalized energy values (0-1) per window.
        """
        try:
            duration = end - start
            num_windows = max(1, int(duration / window))
            
            cmd = [
                "ffmpeg", "-hide_banner",
                "-ss", str(start),
                "-t", str(duration),
                "-i", str(video_path),
                "-af", f"astats=metadata=1:reset={int(window * 100)}",
                "-f", "null", "-"
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse RMS levels from output
            rms_values = re.findall(r"RMS level dB: (-?[\d.]+)", result.stderr)
            
            if not rms_values:
                # Fallback: return uniform energy
                return [0.5] * num_windows
            
            # Convert dB to normalized 0-1 range
            # -60dB = 0, 0dB = 1
            normalized = []
            for rms in rms_values[:num_windows]:
                db = float(rms)
                # Clamp and normalize
                normalized_val = max(0, min(1, (db + 60) / 60))
                normalized.append(normalized_val)
            
            # Pad if needed
            while len(normalized) < num_windows:
                normalized.append(normalized[-1] if normalized else 0.5)
            
            return normalized[:num_windows]
            
        except Exception as e:
            logger.warning(f"Energy profiling failed: {e}")
            duration = end - start
            return [0.5] * max(1, int(duration / window))
    
    def _get_duration(self, video_path: Path) -> float:
        """Get video duration using FFprobe."""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_entries", "format=duration",
                "-of", "json",
                str(video_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
            
        except Exception as e:
            logger.warning(f"Failed to get duration: {e}")
            return 60.0  # Default fallback
    
    def detect_beats(self, audio_path: Path) -> BeatProfile:
        """
        Detect beats in an audio file (music).
        
        Uses FFmpeg's onset detection for beat tracking.
        
        Args:
            audio_path: Path to audio file (mp3, wav, etc.)
            
        Returns:
            BeatProfile with BPM and beat timestamps
        """
        if not self._ffmpeg_available:
            return BeatProfile()
        
        audio_path = Path(audio_path)
        if not audio_path.exists():
            logger.error(f"Audio file not found: {audio_path}")
            return BeatProfile()
        
        try:
            # Use librosa for real beat detection
            import librosa
            import numpy as np

            logger.info(f"Analyzing beats for {audio_path.name}...")
            
            # Load audio (downsample to 22k for speed)
            y, sr = librosa.load(str(audio_path), sr=22050)
            duration = librosa.get_duration(y=y, sr=sr)
            
            # Detect tempo and beats
            tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
            beat_times = librosa.frames_to_time(beat_frames, sr=sr)
            
            # Convert to list
            beats = list(beat_times)
            
            # Identify downbeats (simplified: every 4th beat)
            # A more advanced approach would use librosa.beat.plp or spectral flux
            downbeats = beats[::4]
            
            estimated_bpm = float(tempo)
            logger.info(f"Beat detection complete: {estimated_bpm:.1f} BPM, {len(beats)} beats")

            return BeatProfile(
                bpm=estimated_bpm,
                beat_timestamps=beats,
                downbeat_timestamps=downbeats,
                duration=duration
            )
            
        except Exception as e:
            logger.warning(f"Librosa beat detection failed ({e}), falling back to estimate")
            # Fallback: Generate estimated beats based on typical BPM
            duration = 60.0 # Default if failed
            try:
                # Try to get duration at least
                import librosa
                duration = librosa.get_duration(path=str(audio_path))
            except:
                pass

            estimated_bpm = 120  # Common tempo
            beat_interval = 60 / estimated_bpm
            
            beats = []
            downbeats = []
            t = 0
            beat_count = 0
            
            while t < duration:
                beats.append(t)
                if beat_count % 4 == 0:
                    downbeats.append(t)
                t += beat_interval
                beat_count += 1
            
            return BeatProfile(
                bpm=estimated_bpm,
                beat_timestamps=beats,
                downbeat_timestamps=downbeats,
                duration=duration
            )


# Convenience functions
def analyze_clip_audio(video_path: Path, start: float, end: float) -> AudioProfile:
    """Analyze audio for a specific clip range."""
    analyzer = AudioAnalyzer()
    return analyzer.analyze_video_audio(video_path, start, end)


def detect_music_beats(audio_path: Path) -> BeatProfile:
    """Detect beats in a music file."""
    analyzer = AudioAnalyzer()
    return analyzer.detect_beats(audio_path)
