from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from database import init_db
from routers import admin, cooking, takeout


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="今天吃啥",
    description="降低今天吃什么决策成本的轻量 Web 应用",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(cooking.router)
app.include_router(takeout.router)
app.include_router(admin.router)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index(request: Request):
    today = date.today()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "current_month": today.month,
            "current_year": today.year,
        },
    )


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin_page(request: Request):
    today = date.today()
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "current_month": today.month,
            "current_year": today.year,
        },
    )


@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "ok"}


@app.get("/api/ping", tags=["system"])
async def ping(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(
        BASE_DIR / "static" / "favicon.svg",
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )
