"""The FastAPI application: the interface's pages and `/health`."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"


def create_app(web_dir: Path = WEB_DIR) -> FastAPI:
    app = FastAPI(title="Clio Docs", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    app.mount("/assets", StaticFiles(directory=web_dir / "assets", check_dir=False))
    return app
