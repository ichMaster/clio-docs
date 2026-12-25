"""The FastAPI application: REST addresses, the interface's pages and `/health`."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from server.api.comments import comments_router, tokens_router
from server.api.events import events_router
from server.api.guard import Guard
from server.api.library import library_router
from server.api.session import session_router
from server.clock import Clock, utc_now
from server.config import HOME_PORT, Settings
from server.database import Database
from server.errors import add_error_handlers
from server.mcp_server import MCP_PATH, create_mcp_server, mcp_application
from server.services.agent_tokens import TIRO, AgentTokens, Caller
from server.services.comments import Comments
from server.services.export import Export
from server.services.library import Library
from server.services.maintenance import Maintenance
from server.services.proposals import Proposals
from server.services.runs import Runs, RunTokens
from server.services.sessions import Sessions
from server.services.sign_in import SignIn
from server.services.texts import Texts
from server.tiro.queue import LIMIT, Answer, Connection, Queue

WEB_DIR = Path(__file__).resolve().parent.parent / "web" / "dist"


@dataclass(frozen=True)
class Tiro:
    """The built-in agent, and the port of the MCP server that it connects to."""

    answer: Answer
    port: int
    limit: float = LIMIT


def create_app(
    settings: Settings,
    web_dir: Path = WEB_DIR,
    clock: Clock = utc_now,
    home_port: int = HOME_PORT,
    tiro: Tiro | None = None,
) -> FastAPI:
    """Without `tiro` the comments wait in the queue; some tests need nothing more."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    database = Database(settings.data_dir / "clio.db")
    database.migrate()
    sessions = Sessions(database, clock)
    library = Library(database, clock)
    texts = Texts(database, clock)
    maintenance = Maintenance(database, library, texts, settings.backup_dir, clock)

    tokens = AgentTokens(database, clock)
    comments = Comments(database, clock)
    proposals = Proposals(database, clock)
    run_tokens = RunTokens()

    def caller(token: str) -> Caller | None:
        run_id = run_tokens.run(token)
        if run_id is not None:
            return Caller(TIRO, run_id)
        name = tokens.agent(token)
        return None if name is None else Caller(name)

    mcp = create_mcp_server(settings.public_url, caller, library, texts, comments, proposals)
    mcp_app = mcp_application(mcp, settings.public_url)
    connection = Connection(database.events, settings.has_claude_token)
    queue = None
    if tiro is not None:
        queue = Queue(
            Runs(database, clock),
            run_tokens,
            database.events,
            connection,
            tiro.answer,
            f"http://127.0.0.1:{tiro.port}{MCP_PATH}",
            tiro.limit,
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as running:
            running.callback(database.close)
            await running.enter_async_context(maintenance.running())
            await running.enter_async_context(mcp.session_manager.run())
            if queue is not None:
                await running.enter_async_context(queue.running())
            yield

    def stopping() -> None:
        """The service stops taking requests, but still waits for those that are open."""
        if queue is not None:
            queue.stop()  # Tiro could not reach `/mcp` any more
        database.events.close()  # it would otherwise wait for the browsers to leave

    app = FastAPI(
        title="Clio Docs",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    app.add_middleware(Guard, settings=settings, sessions=sessions, home_port=home_port)
    add_error_handlers(app)
    sign_in = SignIn(settings.password_hash, clock)
    app.include_router(session_router(sign_in, sessions, connection))
    app.include_router(library_router(library, texts, Export(database), clock))
    app.include_router(comments_router(comments, proposals))
    app.include_router(tokens_router(tokens, f"{settings.public_url}{MCP_PATH}"))
    app.include_router(events_router(database.events, sessions))
    app.state.stopping = stopping
    # The MCP application checks the tokens itself. It gets only its own addresses: mounted at "/"
    # it would answer everything that is not found here.
    for path in (MCP_PATH, f"/.well-known/oauth-protected-resource{MCP_PATH}"):
        app.router.routes.append(Route(path, mcp_app))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/")
    @app.get("/f/{folder_id}")
    @app.get("/d/{document_id}")
    @app.get("/d/{document_id}/history")
    @app.get("/trash")
    @app.get("/proposals")
    @app.get("/proposals/{proposal_id}")
    @app.get("/settings")
    def page() -> FileResponse:
        # The names of the files under /assets change with their content; the page's does not.
        return FileResponse(web_dir / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/assets", StaticFiles(directory=web_dir / "assets", check_dir=False))
    return app
