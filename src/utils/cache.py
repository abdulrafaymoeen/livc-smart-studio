"""
Project-Local Cache Manager for LIVC

Stores all analysis data in the project folder:
    input_videos/<project>/.livc/
        - analysis.json      (shots, audio profiles)
        - thumbnails/        (scene thumbnails)
        - config.json        (user preferences for this project)

When a project folder is deleted, all caches are cleaned automatically.
"""
import json
import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

logger = logging.getLogger("LIVC.Cache")

# Hidden folder name for project cache
LIVC_CACHE_DIR = ".livc"


class ProjectCache:
    """
    Manages cache for a single project folder.
    
    All data is stored in <project_folder>/.livc/
    """
    
    def __init__(self, project_folder: Path):
        """
        Initialize cache for a project folder.
        
        Args:
            project_folder: Path to the project folder (e.g., input_videos/CookingVideo1)
        """
        self.project_folder = Path(project_folder).resolve()
        self.cache_dir = self.project_folder / LIVC_CACHE_DIR
        
        # Subdirectories
        self.thumbnails_dir = self.cache_dir / "thumbnails"
        
        # Main analysis file
        self.analysis_file = self.cache_dir / "analysis.json"
        self.config_file = self.cache_dir / "config.json"
        for path in (self.cache_dir, self.thumbnails_dir, self.analysis_file, self.config_file):
            if path.resolve() != path:
                raise PermissionError("Cache paths must stay in the project folder.")
        self.thumbnails_dir.mkdir(parents=True, exist_ok=True)
        
        # In-memory cache
        self._analysis_data: Optional[Dict] = None
        self._config_data: Optional[Dict] = None
    
    def _get_file_key(self, file_path: Path) -> str:
        """Generate unique key for a file based on name, size, and mtime."""
        try:
            stat = file_path.stat()
            identifier = f"{file_path.name}_{stat.st_mtime}_{stat.st_size}"
            return hashlib.md5(identifier.encode()).hexdigest()[:12]
        except (FileNotFoundError, OSError):
            return hashlib.md5(str(file_path).encode()).hexdigest()[:12]
    
    def _load_analysis(self) -> Dict:
        """Load analysis data from disk."""
        if self._analysis_data is not None:
            return self._analysis_data
        
        if self.analysis_file.exists():
            try:
                with open(self.analysis_file, "r", encoding="utf-8") as f:
                    self._analysis_data = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Failed to load analysis cache: {e}")
                self._analysis_data = {"files": {}, "meta": {}}
        else:
            self._analysis_data = {"files": {}, "meta": {}}
        
        return self._analysis_data
    
    def _save_analysis(self):
        """Save analysis data to disk."""
        if self._analysis_data is None:
            return
        
        try:
            self._analysis_data["meta"]["last_updated"] = datetime.now().isoformat()
            with open(self.analysis_file, "w", encoding="utf-8") as f:
                json.dump(self._analysis_data, f, indent=2)
            logger.debug(f"Saved analysis cache for {self.project_folder.name}")
        except Exception as e:
            logger.error(f"Failed to save analysis cache: {e}")
    
    def get_shots(self, video_file: Path) -> Optional[List[Dict]]:
        """
        Get cached shots for a video file.
        
        Args:
            video_file: Path to the video file
            
        Returns:
            List of shot dictionaries, or None if not cached
        """
        data = self._load_analysis()
        file_key = self._get_file_key(video_file)
        
        file_data = data.get("files", {}).get(file_key)
        if file_data and file_data.get("source") == video_file.name:
            return file_data.get("shots")
        return None
    
    def set_shots(self, video_file: Path, shots: List[Dict]):
        """
        Cache shots for a video file.
        
        Args:
            video_file: Path to the video file
            shots: List of shot dictionaries
        """
        data = self._load_analysis()
        file_key = self._get_file_key(video_file)
        
        if "files" not in data:
            data["files"] = {}
        
        data["files"][file_key] = {
            "source": video_file.name,
            "analyzed_at": datetime.now().isoformat(),
            "shots": shots
        }
        
        self._save_analysis()
        logger.info(f"Cached {len(shots)} shots for {video_file.name}")
    
    def get_audio_profile(self, video_file: Path) -> Optional[Dict]:
        """Get cached audio analysis for a video file."""
        data = self._load_analysis()
        file_key = self._get_file_key(video_file)
        
        file_data = data.get("files", {}).get(file_key)
        if file_data:
            return file_data.get("audio_profile")
        return None
    
    def set_audio_profile(self, video_file: Path, audio_profile: Dict):
        """Cache audio analysis for a video file."""
        data = self._load_analysis()
        file_key = self._get_file_key(video_file)
        
        if "files" not in data:
            data["files"] = {}
        if file_key not in data["files"]:
            data["files"][file_key] = {"source": video_file.name}
        
        data["files"][file_key]["audio_profile"] = audio_profile
        self._save_analysis()
    
    def get_thumbnail_path(self, video_file: Path, time_offset: float = 0) -> Path:
        """
        Get path for a thumbnail image.
        
        Args:
            video_file: Source video file
            time_offset: Time offset in seconds for scene-specific thumbnails
            
        Returns:
            Path where thumbnail should be stored
        """
        file_key = self._get_file_key(video_file)
        time_key = f"{time_offset:.2f}".replace(".", "_")
        return self.thumbnails_dir / f"{file_key}_{time_key}.jpg"
    
    def get_config(self, key: str) -> Optional[Any]:
        """Get project configuration value."""
        if self._config_data is None:
            if self.config_file.exists():
                try:
                    with open(self.config_file, "r") as f:
                        self._config_data = json.load(f)
                except:
                    self._config_data = {}
            else:
                self._config_data = {}
        return self._config_data.get(key)
    
    def set_config(self, key: str, value: Any):
        """Set project configuration value."""
        if self._config_data is None:
            self._config_data = {}
        self._config_data[key] = value
        try:
            with open(self.config_file, "w") as f:
                json.dump(self._config_data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
    
    def clear(self):
        """Clear all cached data for this project."""
        import shutil
        if self.cache_dir.exists():
            shutil.rmtree(self.cache_dir)
            logger.info(f"Cleared cache for {self.project_folder.name}")
        self._analysis_data = None
        self._config_data = None


class CacheManager:
    """
    Global cache manager that delegates to per-project caches.
    
    Maintains backward compatibility with old API while using
    the new per-project storage structure.
    """
    
    def __init__(self, input_dir: str = "input_videos"):
        """
        Initialize cache manager.
        
        Args:
            input_dir: Root input directory (default: input_videos)
        """
        self.input_dir = Path(input_dir)
        self._project_caches: Dict[str, ProjectCache] = {}
    
    def _get_project_cache(self, file_path: Path) -> ProjectCache:
        """Get or create ProjectCache for the file's project folder."""
        # Determine project folder (parent of video file, or input_dir if at root)
        try:
            rel_path = file_path.relative_to(self.input_dir)
            if len(rel_path.parts) > 1:
                project_folder = self.input_dir / rel_path.parts[0]
            else:
                project_folder = self.input_dir
        except ValueError:
            # File is not under input_dir, use its parent
            project_folder = file_path.parent
        
        project_key = str(project_folder)
        if project_key not in self._project_caches:
            self._project_caches[project_key] = ProjectCache(project_folder)
        
        return self._project_caches[project_key]
    
    def get(self, file_path: Path, key: str) -> Optional[Any]:
        """
        Get cached data for a file.
        
        Backward compatible API.
        
        Args:
            file_path: Path to source file
            key: Data key (e.g., "shots", "audio_profile")
        """
        cache = self._get_project_cache(file_path)
        
        if key == "shots":
            return cache.get_shots(file_path)
        elif key == "audio_profile":
            return cache.get_audio_profile(file_path)
        else:
            # Generic config access
            return cache.get_config(f"{file_path.name}_{key}")
    
    def set(self, file_path: Path, key: str, value: Any):
        """
        Set cached data for a file.
        
        Backward compatible API.
        """
        cache = self._get_project_cache(file_path)
        
        if key == "shots":
            cache.set_shots(file_path, value)
        elif key == "audio_profile":
            cache.set_audio_profile(file_path, value)
        else:
            cache.set_config(f"{file_path.name}_{key}", value)
    
    def get_thumbnail_path(self, file_path: Path, time_offset: float = 0) -> Path:
        """Get path for a thumbnail."""
        cache = self._get_project_cache(file_path)
        return cache.get_thumbnail_path(file_path, time_offset)
    
    def clear(self):
        """Clear all caches."""
        for cache in self._project_caches.values():
            cache.clear()
        self._project_caches.clear()
    
    def clear_project(self, project_folder: Path):
        """Clear cache for a specific project."""
        project_key = str(project_folder)
        if project_key in self._project_caches:
            self._project_caches[project_key].clear()
            del self._project_caches[project_key]
        else:
            # Create temporary cache object to clear
            ProjectCache(project_folder).clear()
