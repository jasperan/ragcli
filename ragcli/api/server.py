"""FastAPI server for ragcli.

Routes live in the sibling router modules (``documents``, ``query``, ``feedback``,
``eval``, ``sync``, ``sessions``, ``knowledge``, ``system``); shared dependencies
and middleware live in ``deps``. ``create_app`` loads the config (default
``load_config()``), stores it on ``app.state`` and wires up the middleware.

The module-level ``app = create_app()`` keeps ``uvicorn ragcli.api.server:app``
and :func:`start_server` working. Tests build their own apps via
``create_app(test_config)``.
"""

import uvicorn
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ragcli import __version__
from ragcli.config.config_manager import load_config
from ragcli.config.defaults import DEFAULT_CONFIG
from ragcli.utils.logger import get_logger

from . import documents, eval, feedback, knowledge, query, sessions, sync, system
from .deps import OriginCheckMiddleware, RateLimitMiddleware

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app):
    """Startup/shutdown lifecycle for the FastAPI app."""
    yield
    # Shutdown: clean up connection pool
    client = app.state.db_client
    if client is not None:
        client.close()
        app.state.db_client = None


def create_app(config: dict | None = None) -> FastAPI:
    """Build the FastAPI app.

    ``config`` defaults to ``load_config()``; it is stored on ``app.state.config``
    so handlers and dependencies read it through ``request.app.state`` instead of
    module globals. The shared database client is created lazily on first use and
    stored on ``app.state.db_client`` (see ``deps.get_db_client``).
    """
    if config is None:
        config = load_config()

    app = FastAPI(
        title="ragcli API",
        description="REST API for RAG operations with Oracle 26ai and Ollama",
        version=__version__,
        docs_url="/docs" if config.get('api', {}).get('enable_swagger', True) else None,
        lifespan=lifespan,
    )
    app.state.config = config
    app.state.db_client = None

    # Rate limiting + body size enforcement
    # Max request body: 110MB default (slightly above max_file_size_mb to allow multipart overhead)
    max_body_bytes = (config.get('documents', {}).get('max_file_size_mb', 100) + 10) * 1024 * 1024
    app.add_middleware(RateLimitMiddleware, max_body_bytes=max_body_bytes)

    # CORS middleware — only enable credentials when origins are explicitly specified
    cors_origins = config.get('api', {}).get('cors_origins')
    if cors_origins is None:
        cors_origins = DEFAULT_CONFIG['api']['cors_origins']
    allow_credentials = "*" not in cors_origins
    app.add_middleware(OriginCheckMiddleware, allowed_origins=cors_origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(system.router)
    app.include_router(documents.router)
    app.include_router(query.router)
    app.include_router(feedback.router)
    app.include_router(eval.router)
    app.include_router(sync.router)
    app.include_router(sessions.router)
    app.include_router(knowledge.router)

    return app


# Module-level app: required by `uvicorn ragcli.api.server:app` and start_server().
app = create_app()


def start_server(host: str = "127.0.0.1", port: int = 8000, reload: bool = False):
    """Start the FastAPI server."""
    uvicorn.run(
        "ragcli.api.server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )


if __name__ == "__main__":
    start_server()
