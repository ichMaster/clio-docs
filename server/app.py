"""The FastAPI application: REST addresses, the interface's pages and `/health`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server.api.cookie import SessionCookie
from server.api.guard import Guard
from server.api.session import session_router
from server.clock import Clock, utc_now
from server.config import Settings
from server.database import Database
from server.errors import add_error_handlers
from server.services.sessions import Sessions
from server.services.sign_in import SignIn

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"


def create_app(settings: Settings, web_dir: Path = WEB_DIR, clock: Clock = utc_now) -> FastAPI:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    database = Database(settings.data_dir / "clio.db")
    database.migrate()
    sessions = Sessions(database, clock)
    cookie = SessionCookie(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        database.close()

    app = FastAPI(
        title="Clio Docs",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    app.add_middleware(Guard, settings=settings, sessions=sessions, cookie=cookie)
    add_error_handlers(app)
    app.include_router(session_router(SignIn(settings.password_hash, clock), sessions, cookie))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/")
    @app.get("/settings")
    def page() -> FileResponse:
        # The names of the files under /assets change with their content; the page's does not.
        return FileResponse(web_dir / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/assets", StaticFiles(directory=web_dir / "assets", check_dir=False))
    return app
