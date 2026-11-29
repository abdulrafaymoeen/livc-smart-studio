"""
Export Profiles - Pre-configured encoding settings for various platforms.
Simplifies FFmpeg output configuration for common use cases.
"""
from typing import Dict, Any, Optional


# Export profile definitions
EXPORT_PROFILES = {
    # YouTube optimized
    "youtube_1080p": {
        "name": "YouTube 1080p",
        "description": "H.264, high quality for YouTube",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 18,
        "preset": "slow",
        "audio_bitrate": "192k",
        "resolution": (1920, 1080),
        "profile": "high",
        "level": "4.2",
        "pix_fmt": "yuv420p",
    },
    "youtube_4k": {
        "name": "YouTube 4K",
        "description": "H.264, 4K resolution",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 16,
        "preset": "slow",
        "audio_bitrate": "320k",
        "resolution": (3840, 2160),
        "profile": "high",
        "level": "5.1",
        "pix_fmt": "yuv420p",
    },
    
    # Instagram/TikTok optimized (vertical)
    "instagram_reels": {
        "name": "Instagram Reels",
        "description": "9:16 vertical, H.264 optimized for Instagram",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 20,
        "preset": "fast",
        "audio_bitrate": "128k",
        "resolution": (1080, 1920),
        "profile": "main",
        "pix_fmt": "yuv420p",
    },
    "tiktok": {
        "name": "TikTok",
        "description": "9:16 vertical, optimized for TikTok",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 20,
        "preset": "fast",
        "audio_bitrate": "128k",
        "resolution": (1080, 1920),
        "profile": "main",
        "pix_fmt": "yuv420p",
    },
    "instagram_feed": {
        "name": "Instagram Feed",
        "description": "1:1 square format",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 20,
        "preset": "fast",
        "audio_bitrate": "128k",
        "resolution": (1080, 1080),
        "profile": "main",
        "pix_fmt": "yuv420p",
    },
    
    # Professional / Archive
    "prores_422": {
        "name": "ProRes 422",
        "description": "Apple ProRes 422 - Professional editing quality",
        "codec": "prores_ks",
        "audio_codec": "pcm_s24le",
        "profile": "2",  # ProRes 422
        "resolution": (1920, 1080),
        "pix_fmt": "yuv422p10le",
    },
    "prores_4444": {
        "name": "ProRes 4444",
        "description": "Apple ProRes 4444 - Highest quality with alpha",
        "codec": "prores_ks",
        "audio_codec": "pcm_s24le",
        "profile": "4",  # ProRes 4444
        "resolution": (1920, 1080),
        "pix_fmt": "yuva444p10le",
    },
    
    # Fast / Draft
    "draft": {
        "name": "Draft",
        "description": "Fast encode for preview",
        "codec": "libx264",
        "audio_codec": "aac",
        "crf": 28,
        "preset": "ultrafast",
        "audio_bitrate": "96k",
        "resolution": (1280, 720),
        "pix_fmt": "yuv420p",
    },
}


def get_profile(profile_name: str) -> Dict[str, Any]:
    """
    Get export profile configuration.
    
    Args:
        profile_name: Name of the profile (e.g., 'youtube_1080p')
        
    Returns:
        Profile configuration dict
    """
    return EXPORT_PROFILES.get(profile_name, EXPORT_PROFILES["youtube_1080p"])


def list_profiles() -> Dict[str, str]:
    """
    Get list of available profiles with their descriptions.
    
    Returns:
        Dict mapping profile name to description
    """
    return {
        name: f"{profile['name']} - {profile['description']}"
        for name, profile in EXPORT_PROFILES.items()
    }


def get_ffmpeg_args(profile_name: str, output_path: str = None) -> Dict[str, Any]:
    """
    Convert export profile to FFmpeg output arguments.
    
    Args:
        profile_name: Name of the profile
        output_path: Optional output file path for extension-based adjustments
        
    Returns:
        Dict of FFmpeg output arguments
    """
    profile = get_profile(profile_name)
    
    args = {
        "vcodec": profile["codec"],
        "acodec": profile["audio_codec"],
    }
    
    # H.264/5 specific options
    if profile["codec"] in ("libx264", "libx265"):
        if "crf" in profile:
            args["crf"] = profile["crf"]
        if "preset" in profile:
            args["preset"] = profile["preset"]
        if "profile" in profile:
            args["profile:v"] = profile["profile"]
        if "level" in profile:
            args["level"] = profile["level"]
    
    # ProRes specific options
    elif profile["codec"] == "prores_ks":
        if "profile" in profile:
            args["profile:v"] = profile["profile"]
    
    # Audio options
    if "audio_bitrate" in profile:
        args["b:a"] = profile["audio_bitrate"]
    
    # Pixel format
    if "pix_fmt" in profile:
        args["pix_fmt"] = profile["pix_fmt"]
    
    return args


def get_profile_resolution(profile_name: str) -> tuple:
    """
    Get the target resolution for a profile.
    
    Args:
        profile_name: Name of the profile
        
    Returns:
        Tuple of (width, height)
    """
    profile = get_profile(profile_name)
    return profile.get("resolution", (1920, 1080))


def get_profile_for_aspect(aspect_ratio: str) -> str:
    """
    Get a recommended profile based on aspect ratio.
    
    Args:
        aspect_ratio: '16:9', '9:16', or '1:1'
        
    Returns:
        Recommended profile name
    """
    aspect_map = {
        "16:9": "youtube_1080p",
        "9:16": "instagram_reels",
        "1:1": "instagram_feed",
    }
    return aspect_map.get(aspect_ratio, "youtube_1080p")
