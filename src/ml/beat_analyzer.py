import librosa
import numpy as np
import logging
from pathlib import Path
from typing import List, Tuple

logger = logging.getLogger("LIVC.BeatAnalyzer")

class BeatAnalyzer:
    def __init__(self):
        self.beat_times = []
        self.tempo = 0
        
    def analyze_audio(self, audio_path: str) -> Tuple[List[float], float]:
        """
        Analyzes audio file to extract beat times and tempo.
        Returns: (beat_times, tempo)
        """
        try:
            # Load audio file
            y, sr = librosa.load(audio_path)
            
            # Extract tempo and beat frames
            tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
            
            # Convert beat frames to time stamps
            beat_times = librosa.frames_to_time(beat_frames, sr=sr)
            
            self.beat_times = beat_times.tolist()
            self.tempo = tempo
            
            logger.info(f"Detected tempo: {tempo:.1f} BPM, {len(self.beat_times)} beats")
            return self.beat_times, tempo
            
        except Exception as e:
            logger.error(f"Failed to analyze audio beats: {e}")
            return [], 0
    
    def get_beat_sync_duration(self, start_time: float, min_duration: float = 2.0) -> float:
        """
        Calculates duration that syncs with nearest beat.
        Ensures minimum duration and beat alignment.
        """
        if not self.beat_times:
            return min_duration
            
        # Find the next beat after start_time
        future_beats = [b for b in self.beat_times if b > start_time]
        if not future_beats:
            return min_duration
            
        next_beat = future_beats[0]
        
        # Calculate duration to next beat (or multiple beats for longer clips)
        duration = next_beat - start_time
        
        # Ensure minimum duration
        if duration < min_duration:
            # Look ahead for a beat that gives us minimum duration
            for beat in future_beats[1:]:
                test_duration = beat - start_time
                if test_duration >= min_duration:
                    duration = test_duration
                    break
            else:
                duration = min_duration
        
        # Round to nearest 0.5 second for cleaner timing
        duration = round(duration * 2) / 2
        
        return max(duration, min_duration)
    
    def get_beat_positions_in_range(self, start: float, end: float) -> List[float]:
        """
        Returns all beat times within a given range.
        Useful for transition timing.
        """
        return [beat for beat in self.beat_times if start <= beat <= end]
