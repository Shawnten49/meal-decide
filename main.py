from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from database import init_db, is_cloudflare_runtime
from routers import admin, cooking, takeout


BASE_DIR = Path(__file__).resolve().parent
CLOUDFLARE_RUNTIME = is_cloudflare_runtime()
if CLOUDFLARE_RUNTIME:
    templates = None
else:
    from fastapi.templating import Jinja2Templates

    templates = Jinja2Templates(directory=BASE_DIR / "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not is_cloudflare_runtime():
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
if not CLOUDFLARE_RUNTIME:
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index(request: Request):
    if templates is None:
        return HTMLResponse(
            "前端静态资源需要通过 Cloudflare Workers Static Assets 配置提供。",
            status_code=503,
        )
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
    if templates is None:
        return HTMLResponse(
            "前端静态资源需要通过 Cloudflare Workers Static Assets 配置提供。",
            status_code=503,
        )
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
    if CLOUDFLARE_RUNTIME:
        return HTMLResponse(status_code=404)
    return FileResponse(
        BASE_DIR / "static" / "favicon.svg",
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


try:
    import asgi
except ImportError:
    try:
        from workers import asgi
    except ImportError:
        asgi = None


async def on_fetch(request, env):
    if asgi is None:
        raise RuntimeError(
            "Cloudflare Python Workers runtime is not available in this environment"
        )

    cloudflare_fetch = getattr(asgi, "fetch", None)
    if callable(cloudflare_fetch):
        return await cloudflare_fetch(app, request, env)

    entrypoint_factory = getattr(asgi, "entrypoint", None)
    if callable(entrypoint_factory):
        worker = entrypoint_factory(app)
        worker_fetch = getattr(worker, "fetch", None)
        if callable(worker_fetch):
            return await worker_fetch(request, env)

    raise RuntimeError("The installed Cloudflare ASGI runtime has no fetch entrypoint")


if asgi is not None:
    entrypoint_factory = getattr(asgi, "entrypoint", None)
    if callable(entrypoint_factory):
        Default = entrypoint_factory(app)
