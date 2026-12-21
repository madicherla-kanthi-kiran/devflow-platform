from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import init_db
from app.flow_router import router as flow_router
from app.routers import auth, orgs, tasks, workspace_meta, ws
from app.security import client_identifier, get_current_user, rate_limiter


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Real-Time Engineering Kanban, Analytics & WebSocket Collaboration API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        if request.url.path != "/api/health" and not request.url.path.startswith("/ws/"):
            allowed, retry_after = rate_limiter.check(client_identifier(request))
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"},
                    headers={"Retry-After": str(retry_after)},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws: wss:; "
            "object-src 'none'; frame-ancestors 'none'"
        )
        return response

    @app.exception_handler(Exception)
    async def sanitized_exception_handler(_request: Request, _exc: Exception):
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/api/health", tags=["system"])
    def health() -> dict:
        return {"status": "ok", "service": settings.app_name, "version": "1.0.0"}

    app.include_router(auth.router)
    app.include_router(orgs.router)
    app.include_router(tasks.router)
    app.include_router(workspace_meta.router)
    # Stateless scheduling/forecast endpoints; authenticated like the
    # rest of the board API so the compute surface is not public.
    app.include_router(flow_router, dependencies=[Depends(get_current_user)])
    app.include_router(ws.router)
    return app


app = create_app()
