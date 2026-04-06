"""MAVEN — Managed Automated Virtual Engineering Network.

Main FastAPI application entry point.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import config
from database import init_db
from api.routes.health import router as health_router
from api.routes.tickets import router as tickets_router
from api.routes.auth import router as auth_router
from api.routes.dashboard import router as dashboard_router
from api.routes.approvals import router as approvals_router
from api.routes.kb import router as kb_router
from api.routes.execute import router as execute_router
from api.middleware.pii_scrubber import PiiScrubberMiddleware
from services.email_intake import email_intake_loop

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%m/%d/%Y %I:%M:%S %p",
)
log = logging.getLogger("maven")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown."""
    await init_db()
    log.info(f"MAVEN v{config.VERSION} started — DRY_RUN={config.DRY_RUN}, SHADOW={config.SHADOW_MODE}")

    # Start email intake background task
    intake_task = asyncio.create_task(email_intake_loop())

    yield

    # Shutdown — gracefully cancel background task
    intake_task.cancel()
    try:
        await intake_task
    except asyncio.CancelledError:
        pass
    log.info("MAVEN shutting down")


app = FastAPI(
    title=config.APP_NAME,
    version=config.VERSION,
    description=config.APP_FULL_NAME,
    lifespan=lifespan,
)

# Middleware
if config.PII_SCRUB_ENABLED:
    app.add_middleware(PiiScrubberMiddleware)

# Static files + templates
app.mount("/static", StaticFiles(directory="templates/static"), name="static")
templates = Jinja2Templates(directory="templates")

# API routes
app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api/auth")
app.include_router(tickets_router, prefix="/api/tickets")
app.include_router(approvals_router, prefix="/api/approvals")
app.include_router(kb_router, prefix="/api/kb")
app.include_router(execute_router, prefix="/api/execute")
app.include_router(dashboard_router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=config.DEBUG)
