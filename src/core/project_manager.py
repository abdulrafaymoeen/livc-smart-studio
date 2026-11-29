import json
import shutil
import uuid
import logging
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
from pydantic import BaseModel, Field

logger = logging.getLogger("LIVC.ProjectManager")

# -------------------------------------------------------------------------
# Data Models (Schema)
# -------------------------------------------------------------------------

class FeatureToggles(BaseModel):
    stabilization: bool = True
    color_grade: bool = True
    audio_ducking: bool = True
    silence_removal: bool = False
    smart_crop: bool = False

class ProjectSettings(BaseModel):
    category: str = "General"  # Cooking, Vlog, Family, Nature
    quality_threshold: float = 0.6  # 0.0 to 1.0 (Strictness)
    sensitivity_threshold: float = 0.5  # 0.0 to 1.0 (Clip Detection)
    features: FeatureToggles = Field(default_factory=FeatureToggles)
    duration_target: int = 60

class TimelineGroup(BaseModel):
    id: str
    type: str  # hook, intro, main, highlight
    clips: List[Dict] = []  # List of Clip/Shot dictionaries

class ProjectConfig(BaseModel):
    """
    Persistence Schema for .livc_project.json
    """
    project_id: str
    name: str
    source_path: str
    created_at: str
    last_modified: str
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    timeline: List[TimelineGroup] = []  # The Canvas State

# -------------------------------------------------------------------------
# Project Manager Class
# -------------------------------------------------------------------------

class ProjectManager:
    """
    Manages the lifecycle of LIVC Projects.
    Enforces the "Self-Contained Rule": All state lives in the project folder.
    """
    
    PROJECT_FILE = ".livc_project.json"
    CACHE_DIR = ".livc_cache"

    def __init__(self):
        self.active_project: Optional[ProjectConfig] = None
        self.active_project_path: Optional[Path] = None

    def create_project(self, folder_path: str) -> ProjectConfig:
        """
        Initialize a new project in the given folder.
        If one exists, load it instead.
        """
        path = Path(folder_path).resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Source folder not found: {folder_path}")

        config_path = path / self.PROJECT_FILE
        cache_dir = path / self.CACHE_DIR
        if config_path.resolve() != config_path or cache_dir.resolve() != cache_dir:
            raise PermissionError("Project metadata must be stored in the selected folder.")
        
        if config_path.exists():
            logger.info(f"Loading existing project from {folder_path}")
            return self.load_project(folder_path)

        # Create New
        logger.info(f"Creating new project in {folder_path}")
        
        new_config = ProjectConfig(
            project_id=str(uuid.uuid4()),
            name=path.name,
            source_path=str(path.absolute()),
            created_at=datetime.now().isoformat(),
            last_modified=datetime.now().isoformat()
        )
        
        self.active_project = new_config
        self.active_project_path = path
        
        # Ensure Cache Dir
        cache_dir.mkdir(exist_ok=True)
        
        self.save_project()
        return new_config

    def load_project(self, folder_path: str) -> ProjectConfig:
        """
        Load project state from JSON.
        """
        path = Path(folder_path).resolve()
        config_path = path / self.PROJECT_FILE
        cache_dir = path / self.CACHE_DIR
        if config_path.resolve() != config_path or cache_dir.resolve() != cache_dir:
            raise PermissionError("Project metadata must be stored in the selected folder.")
        
        if not config_path.exists():
            raise FileNotFoundError(f"Not a valid LIVC project: {folder_path}")
            
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                
            self.active_project = ProjectConfig(**{**data, "source_path": str(path)})
            self.active_project_path = path
            return self.active_project
            
        except Exception as e:
            logger.error(f"Failed to parse project config: {e}")
            raise

    def save_project(self):
        """
        Write current state to .livc_project.json
        """
        if not self.active_project or not self.active_project_path:
            logger.warning("No active project to save.")
            return

        self.active_project.last_modified = datetime.now().isoformat()
        target = self.active_project_path / self.PROJECT_FILE
        if target.resolve() != target:
            raise PermissionError("Project metadata must be stored in the selected folder.")
        
        with open(target, "w", encoding="utf-8") as f:
            f.write(self.active_project.model_dump_json(indent=2))
        
        logger.debug(f"Project saved to {target}")

    def update_settings(self, settings_update: Dict):
        """
        Partial update of project settings.
        """
        if not self.active_project:
            return
        
        # Deep merge logic or simple replace? Pydantic makes this tricky.
        # Doing simple mapping for now.
        current = self.active_project.settings
        
        if "category" in settings_update:
            current.category = settings_update["category"]
        if "quality_threshold" in settings_update:
            current.quality_threshold = float(settings_update["quality_threshold"])
        if "sensitivity_threshold" in settings_update:
            current.sensitivity_threshold = float(settings_update["sensitivity_threshold"])
        if "duration_target" in settings_update:
            current.duration_target = int(settings_update["duration_target"])
            
        if "features" in settings_update:
            # Update toggles
            for k, v in settings_update["features"].items():
                if hasattr(current.features, k):
                    setattr(current.features, k, v)
        
        self.save_project()

    def update_timeline(self, timeline_groups: List[Dict]):
        """
        Update the Canvas state (list of groups).
        """
        if not self.active_project:
            return
        
        # Convert list of dicts to list of models
        groups = [TimelineGroup(**g) for g in timeline_groups]
        self.active_project.timeline = groups
        self.save_project()

    def delete_project(self, folder_path: str, confirm: bool = False):
        """
        SAFE DELETION: Removes LIVC metadata (.livc_cache, .livc_project.json).
        Does NOT delete source video files or the folder itself.
        """
        if not confirm:
            raise PermissionError("Deletion requires explicit confirmation.")
        
        path = Path(folder_path).resolve()
        config_file = path / self.PROJECT_FILE
        cache_dir = path / self.CACHE_DIR
        if config_file.resolve() != config_file or cache_dir.resolve() != cache_dir:
            raise PermissionError("Project metadata must be stored in the selected folder.")
        if not config_file.is_file():
            return
            
        logger.info(f"Removing LIVC Project metadata from: {path}")
        
        # If this was active, unload it
        if self.active_project_path == path:
            self.active_project = None
            self.active_project_path = None
            
        # 1. Remove Cache
        if cache_dir.exists():
            shutil.rmtree(cache_dir)
            
        # 2. Remove Project Config
        if config_file.exists():
            config_file.unlink()
            
        # 3. Remove Output (Optional - let's keep it safe per V2)
        # We leave source media and Output folder alone.
        
        logger.info(f"Project deleted (metadata removed): {path}")

# Singleton Instance
project_manager = ProjectManager()
