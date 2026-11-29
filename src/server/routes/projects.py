from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Optional
import logging

from src.core.project_manager import project_manager, ProjectConfig
from src.server.config import logger

router = APIRouter()

# -------------------------------------------------------------------------
# Request Models
# -------------------------------------------------------------------------

class ProjectPathRequest(BaseModel):
    path: str

class DeleteProjectRequest(BaseModel):
    path: str
    confirm: bool

class UpdateSettingsRequest(BaseModel):
    settings: Dict

class UpdateTimelineRequest(BaseModel):
    timeline: List[Dict]

# -------------------------------------------------------------------------
# Routes
# -------------------------------------------------------------------------

@router.post("/create", response_model=ProjectConfig)
async def create_project(req: ProjectPathRequest):
    """
    Create a new project or load existing one if config exists.
    """
    try:
        project = project_manager.create_project(req.path)
        logger.info(f"Project initialized: {project.name}")
        return project
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating project: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/load", response_model=ProjectConfig)
async def load_project(req: ProjectPathRequest):
    """
    Load an existing project.
    """
    try:
        project = project_manager.load_project(req.path)
        logger.info(f"Project loaded: {project.name}")
        return project
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error loading project: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/delete")
async def delete_project(req: DeleteProjectRequest):
    """
    Remove the project's saved settings and analysis cache.
    """
    if not req.confirm:
        raise HTTPException(status_code=400, detail="Confirmation required to remove project metadata.")
        
    try:
        project_manager.delete_project(req.path, confirm=True)
        return {"status": "deleted", "path": req.path}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/active", response_model=Optional[ProjectConfig])
async def get_active_project():
    """
    Get the currently active project state.
    """
    return project_manager.active_project

@router.patch("/settings", response_model=ProjectConfig)
async def update_settings(req: UpdateSettingsRequest):
    """
    Update project settings (sliders, toggles, category).
    """
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project.")
    
    project_manager.update_settings(req.settings)
    return project_manager.active_project

@router.post("/timeline", response_model=ProjectConfig)
async def update_timeline(req: UpdateTimelineRequest):
    """
    Update the Canvas timeline state.
    """
    if not project_manager.active_project:
        raise HTTPException(status_code=400, detail="No active project.")
        
    project_manager.update_timeline(req.timeline)
    return project_manager.active_project
