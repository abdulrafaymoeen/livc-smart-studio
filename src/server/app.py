"""
LIVC API Server

Main application entrypoint with modular route registration.
All endpoint logic has been refactored into:
    - src.server.routes.videos (listing, streaming, thumbnails)
    - src.server.routes.analysis (AI video analysis)
    - src.server.routes.curation (AI curation + rendering)
    - src.server.routes.timeline (timeline operations)
    - src.server.routes.audio (audio uploads)
"""
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.server.config import logger, manager
from src.ml.yolo_detector import cleanup_yolo_detector

from src.server.routes import router as api_router

# Create FastAPI app
app = FastAPI(
    title="Console LIVC Smart Studio API",
    version="2.0.0",
    description="Local Intelligent Video Curator - AI-powered video editing"
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


def is_local_request(headers):
    host = headers.get("host", "")
    origin = headers.get("origin")
    return (
        (origin is None or origin == f"http://{host}")
        and headers.get("sec-fetch-site") not in {"cross-site", "same-site"}
    )


@app.middleware("http")
async def protect_local_requests(request: Request, call_next):
    if not is_local_request(request.headers):
        return JSONResponse({"detail": "Open the local editor to use this API."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

# Register All Routes (Videos, Timeline, Projects, System, etc.)
app.include_router(api_router, prefix="/api")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup resources on server shutdown."""
    logger.info("Server shutting down...")
    try:
        cleanup_yolo_detector()
        logger.info("YOLO detector cleaned up")
    except Exception as e:
        logger.warning(f"YOLO cleanup failed: {e}")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time progress updates."""
    if not is_local_request(websocket.headers):
        await websocket.close(code=1008)
        return
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Handle client messages if needed
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.get("/")
async def root():
    """API root endpoint."""
    return {
        "name": "Console LIVC Smart Studio API",
        "version": "2.0.0",
        "status": "running",
        "docs": "/docs"
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}
