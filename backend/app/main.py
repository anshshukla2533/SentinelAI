import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .access_routes import router as access_router
from .auth import get_current_user, serialize_user
from .core import config
from .core.config import ALLOWED_ORIGINS, CLEANUP_ON_STARTUP, LOG_LEVEL, validate_config
from .database import Base, engine
from .incident_routes import router as incident_router
from .ingest_routes import router as ingest_router
from .limits import add_security_headers, guard_requests
from .machine_routes import router as machine_router
from .migrations import upgrade_database
from .models import User
from .offline import run_background_checks
from .schemas import UserRead
from .service_routes import router as service_router
from .team_routes import router as team_router
from .telemetry_routes import router as telemetry_router
from .uptime import run_uptime_checks
from .view_routes import router as view_router
from .workflow_routes import router as workflow_router

validate_config()

if config.MIGRATE_ON_STARTUP:
    try:
        upgrade_database()
    except ModuleNotFoundError:
        Base.metadata.create_all(bind=engine)

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sentinel")
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
logger.disabled = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    if CLEANUP_ON_STARTUP:
        from .maintenance import run_cleanup

        try:
            run_cleanup()
        except Exception:
            logger.exception("Startup cleanup failed")

    stop = threading.Event()
    workers = []
    if config.BACKGROUND_CHECKS:
        # Slow addresses must not delay offline detection and notifications, so they get their own thread.
        workers = [
            threading.Thread(target=run_background_checks, args=(stop, *tasks), name=name, daemon=True)
            for name, tasks in (("sentinel-checks", ()), ("sentinel-uptime", (run_uptime_checks,)))
        ]
    for worker in workers:
        worker.start()
    yield
    stop.set()
    for worker in workers:
        worker.join(timeout=5)


app = FastAPI(title="SentinelAI", lifespan=lifespan, root_path=config.ROOT_PATH)
for router in (
    workflow_router,
    team_router,
    machine_router,
    ingest_router,
    incident_router,
    telemetry_router,
    service_router,
    view_router,
    access_router,
):
    app.include_router(router)
# Registered before CORS so that rejected requests still carry CORS headers.
app.middleware("http")(guard_requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    add_security_headers(response)
    logger.info(
        "request id=%s method=%s path=%s status=%s duration_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error method=%s path=%s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/")
def root():
    return {"message": "SentinelAI Backend Running"}


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "sentinel-ai-backend",
        "timestamp": datetime.now(timezone.utc),
    }


@app.get("/ready")
def readiness_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        raise HTTPException(status_code=503, detail="Database unavailable")

    return {"status": "ready", "service": "sentinel-ai-backend"}


@app.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)
