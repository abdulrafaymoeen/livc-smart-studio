"""
Constants for LIVC project
Centralizes magic numbers and configuration values
"""

# Quality thresholds
MIN_AESTHETIC_SCORE = 4.0
MIN_DURATION = 1.0
MIN_FRAME_QUALITY = 3.0

# Video dimensions
DEFAULT_WIDTH_16_9 = 1920
DEFAULT_HEIGHT_16_9 = 1080
DEFAULT_WIDTH_9_16 = 1080
DEFAULT_HEIGHT_9_16 = 1920
DEFAULT_WIDTH_1_1 = 1080
DEFAULT_HEIGHT_1_1 = 1080
DEFAULT_WIDTH_4_5 = 1080
DEFAULT_HEIGHT_4_5 = 1350

# Scene detection
MIN_SCENE_DURATION = 3.0  # Minimum scene length in seconds (filter out 1-2s clips)
MIN_SCENE_LEN_FRAMES = 15  # Minimum frames between scenes (~0.5s at 30fps)
SCENE_DETECTION_THRESHOLD = 20.0  # ContentDetector threshold (lower = more sensitive)
# Note: AdaptiveDetector was broken (returned 0 scenes). ContentDetector works well.


# Beat sync and timing
MIN_SHOT_DURATION = 2.0
BEAT_SYNC_MIN_DURATION = 2.0
SOFT_CAP_SHORT = 4.0
SOFT_CAP_MEDIUM = 8.0
SOFT_CAP_LONG = 20.0

# Color correction
MAX_BRIGHTNESS_DELTA = 0.2
MIN_CONTRAST_RATIO = 0.8
MAX_CONTRAST_RATIO = 1.2
MIN_SATURATION_RATIO = 0.8
MAX_SATURATION_RATIO = 1.2
MIN_GAMMA_RATIO = 0.9
MAX_GAMMA_RATIO = 1.1

# YOLO confidence
DEFAULT_YOLO_CONFIDENCE = 0.3

# Audio processing
SILENCE_THRESHOLD = -20
SILENCE_DURATION = 0.5

# Frame analysis thresholds
BRIGHTNESS_MIN = 20
BRIGHTNESS_MAX = 240
BLUR_THRESHOLD = 50
CONTRAST_THRESHOLD = 30
BRIGHTNESS_CENTER = 128
BLUR_NORMALIZER = 200
CONTRAST_NORMALIZER = 100
CANNY_LOW = 50
CANNY_HIGH = 150
EDGE_DENSITY_MULTIPLIER = 10
COLORFULNESS_NORMALIZER = 100

# Cache and file sizes
THUMBNAIL_MAX_WIDTH = 320
AUDIO_CHUNK_SIZE = 1024 * 1024  # 1MB

# Aspect ratios
ASPECT_RATIOS = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "1:1": (1, 1),
    "4:5": (4, 5),
    "4:3": (4, 3),
}
