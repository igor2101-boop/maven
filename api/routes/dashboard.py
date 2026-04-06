"""Dashboard routes — serves the tech frontend."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

import config

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
async def dashboard_home(request: Request):
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "version": config.VERSION,
        "app_name": config.APP_NAME,
        "shadow_mode": config.SHADOW_MODE,
        "dry_run": config.DRY_RUN,
    })


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {
        "request": request,
        "version": config.VERSION,
    })
