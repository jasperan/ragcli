"""Admin/status/health endpoints: root, health, models, status, stats, latency."""

import asyncio
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from ragcli import __version__
from ragcli.core.chat import (
    build_chat_options,
    check_muse_glimmer,
    get_chat_backend,
    get_chat_model,
    is_muse_glimmer,
)
from ragcli.core.ollama_manager import list_available_models
from ragcli.utils.logger import get_logger
from ragcli.utils.status import get_document_stats, get_overall_status

from .deps import get_config, get_db_client
from .models import (
    ChatOption,
    ComponentStatus,
    LatencyDataPoint,
    LatencyResponse,
    ModelsResponse,
    OllamaModel,
    SystemStats,
    SystemStatus,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "ragcli API",
        "version": __version__,
        "docs": "/docs",
        "status": "running"
    }


@router.get("/api/health")
async def health_check(req: Request, cfg: dict = Depends(get_config)):
    """Readiness probe: checks DB connectivity and Ollama availability with latency."""
    checks = {}

    # DB probe
    def _probe_db():
        t0 = time.perf_counter()
        try:
            client = get_db_client(req)
            conn = client.get_connection()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM DUAL")
                    cur.fetchone()
                return {"status": "ok", "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
            finally:
                conn.close()
        except Exception as e:  # noqa: BLE001 - probe reports failure instead of raising
            return {"status": "error", "error": str(type(e).__name__), "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}

    # Ollama probe
    def _probe_ollama():
        t0 = time.perf_counter()
        try:
            from ragcli.core.embedding import _get_http_session
            resp = _get_http_session().get(
                f"{cfg['ollama']['endpoint']}/api/tags",
                timeout=5,
            )
            resp.raise_for_status()
            model_count = len(resp.json().get("models", []))
            return {"status": "ok", "models": model_count, "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
        except Exception as e:  # noqa: BLE001 - probe reports failure instead of raising
            return {"status": "error", "error": str(type(e).__name__), "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}

    # Embedding cache stats
    from ragcli.core.embedding import get_embedding_cache
    cache_stats = get_embedding_cache().stats()

    # Chat backend probe (Ollama chat reuses the Ollama probe; Muse-Glimmer has its own server)
    def _probe_chat():
        if not is_muse_glimmer(cfg):
            return None
        t0 = time.perf_counter()
        result = check_muse_glimmer(cfg, timeout=5)
        return {
            "status": "ok" if result["status"] == "ok" else "error",
            "backend": get_chat_backend(cfg),
            "model": get_chat_model(cfg),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    db_result, ollama_result, chat_probe = await asyncio.gather(
        asyncio.to_thread(_probe_db),
        asyncio.to_thread(_probe_ollama),
        asyncio.to_thread(_probe_chat),
    )
    chat_result = chat_probe or {
        "status": ollama_result["status"],
        "backend": get_chat_backend(cfg),
        "model": get_chat_model(cfg),
    }
    checks["database"] = db_result
    checks["ollama"] = ollama_result
    checks["chat"] = chat_result
    checks["embedding_cache"] = cache_stats

    healthy = all(c.get("status") == "ok" for c in [db_result, ollama_result, chat_result])
    status_code = 200 if healthy else 503

    return JSONResponse(
        status_code=status_code,
        content={"healthy": healthy, "checks": checks},
    )


@router.get("/api/models", response_model=ModelsResponse)
async def list_models(cfg: dict = Depends(get_config)):
    """List available Ollama models (embedding and chat)."""
    try:
        models = list_available_models(cfg)
        ollama_names = [model['name'] for model in models.get('models', [])]

        embedding_models = []
        chat_models = []

        for model in models.get('models', []):
            model_obj = OllamaModel(
                name=model['name'],
                size=model.get('size', 0),
                modified_at=model.get('modified_at', ''),
                family=model.get('details', {}).get('family'),
                parameter_size=model.get('details', {}).get('parameter_size')
            )

            # Categorize models (simple heuristic)
            if 'embed' in model['name'].lower():
                embedding_models.append(model_obj)
            else:
                chat_models.append(model_obj)

        return ModelsResponse(
            embedding_models=embedding_models,
            chat_models=chat_models,
            current_embedding_model=cfg['ollama']['embedding_model'],
            current_chat_model=get_chat_model(cfg),
            current_chat_backend=get_chat_backend(cfg),
            chat_options=[ChatOption(**option) for option in build_chat_options(cfg, ollama_names)],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list models: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list models. Check server logs for details.") from None


@router.get("/api/status", response_model=SystemStatus)
async def get_status(cfg: dict = Depends(get_config)):
    """Get system health status."""
    try:
        status = get_overall_status(cfg)

        return SystemStatus(
            healthy=status['healthy'],
            database=ComponentStatus(
                status=status['database']['status'],
                message=status['database']['message']
            ),
            ollama=ComponentStatus(
                status=status['ollama']['status'],
                message=status['ollama']['message']
            ),
            chat=ComponentStatus(
                status=status['chat']['status'],
                message=status['chat']['message']
            ) if 'chat' in status else None,
            timestamp=datetime.now()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get status. Check server logs for details.") from None


@router.get("/api/stats", response_model=SystemStats)
async def get_stats(cfg: dict = Depends(get_config)):
    """Get system statistics."""
    try:
        doc_stats = get_document_stats(cfg)

        # Get vector dimension from config
        dimension = cfg.get('vector_index', {}).get('dimension', 768)
        index_type = cfg.get('vector_index', {}).get('index_type', 'HNSW')

        return SystemStats(
            total_documents=doc_stats['documents'],
            total_vectors=doc_stats['vectors'],
            total_tokens=doc_stats['total_tokens'],
            embedding_dimension=dimension,
            index_type=index_type
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get stats. Check server logs for details.") from None


@router.get("/api/stats/latency", response_model=LatencyResponse)
async def get_latency_stats(
    req: Request,
    limit: int = Query(50, ge=1, le=1000),
):
    """Get recent query latency data points."""
    conn = get_db_client(req).get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT query_id, total_time_ms, search_time_ms, generation_time_ms "
                "FROM QUERIES WHERE total_time_ms IS NOT NULL "
                "ORDER BY created_at DESC FETCH FIRST :1 ROWS ONLY", [limit])
            rows = cur.fetchall()
        points = [LatencyDataPoint(
            query_id=r[0], total_time_ms=r[1] or 0,
            search_time_ms=r[2] or 0, generation_time_ms=r[3] or 0
        ) for r in rows]
        return LatencyResponse(data_points=points)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get latency stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get latency stats.") from None
    finally:
        conn.close()
