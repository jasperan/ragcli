"""Sync endpoints: manage watched sources and read recent sync events."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ragcli.sync.scheduler import SyncScheduler
from ragcli.utils.logger import get_logger

from .deps import get_config, get_db_client
from .models import (
    SyncEventListResponse,
    SyncEventResponse,
    SyncSourceListResponse,
    SyncSourceRequest,
    SyncSourceResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.post("/api/sync/sources", response_model=SyncSourceResponse)
async def add_sync_source(
    request: SyncSourceRequest,
    req: Request,
    cfg: dict = Depends(get_config),
):
    """Add a sync source."""
    conn = get_db_client(req).get_connection()
    try:
        scheduler = SyncScheduler(conn, cfg.get('sync', {}))
        source_id = scheduler.add_source(
            source_type=request.source_type,
            path=request.path,
            glob_pattern=request.glob_pattern,
            poll_interval=request.poll_interval
        )
        source = scheduler.get_source(source_id)
        return SyncSourceResponse(
            source_id=source['source_id'],
            source_type=source['source_type'],
            source_path=source['source_path'],
            glob_pattern=source.get('glob_pattern'),
            poll_interval=source.get('poll_interval', 300),
            enabled=bool(source.get('enabled', 1)),
        )
    except Exception as e:
        logger.error(f"Failed to add sync source: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to add sync source.") from None
    finally:
        conn.close()


@router.get("/api/sync/sources", response_model=SyncSourceListResponse)
async def list_sync_sources(
    req: Request,
    cfg: dict = Depends(get_config),
):
    """List sync sources."""
    conn = get_db_client(req).get_connection()
    try:
        scheduler = SyncScheduler(conn, cfg.get('sync', {}))
        sources = scheduler.list_sources()
        return SyncSourceListResponse(
            sources=[SyncSourceResponse(
                source_id=s['source_id'],
                source_type=s['source_type'],
                source_path=s['source_path'],
                glob_pattern=s.get('glob_pattern'),
                poll_interval=s.get('poll_interval', 300),
                enabled=bool(s.get('enabled', 1)),
                last_sync=s.get('last_sync'),
            ) for s in sources]
        )
    except Exception as e:
        logger.error(f"Failed to list sync sources: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list sync sources.") from None
    finally:
        conn.close()


@router.delete("/api/sync/sources/{source_id}")
async def remove_sync_source(
    source_id: str,
    req: Request,
    cfg: dict = Depends(get_config),
):
    """Remove a sync source."""
    conn = get_db_client(req).get_connection()
    try:
        scheduler = SyncScheduler(conn, cfg.get('sync', {}))
        scheduler.remove_source(source_id)
        return {"message": "Sync source removed", "source_id": source_id}
    except Exception as e:
        logger.error(f"Failed to remove sync source: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to remove sync source.") from None
    finally:
        conn.close()


@router.get("/api/sync/events", response_model=SyncEventListResponse)
async def list_sync_events(
    req: Request,
    limit: int = Query(50, ge=1, le=500),
    cfg: dict = Depends(get_config),
):
    """List recent sync events."""
    conn = get_db_client(req).get_connection()
    try:
        scheduler = SyncScheduler(conn, cfg.get('sync', {}))
        events = scheduler.get_recent_events(limit=limit)
        return SyncEventListResponse(
            events=[SyncEventResponse(
                event_id=e['event_id'],
                source_id=e['source_id'],
                file_path=e['file_path'],
                event_type=e['event_type'],
                document_id=e.get('document_id'),
                chunks_added=e.get('chunks_added', 0),
                chunks_removed=e.get('chunks_removed', 0),
                chunks_unchanged=e.get('chunks_unchanged', 0),
                processed_at=e.get('processed_at'),
            ) for e in events]
        )
    except Exception as e:
        logger.error(f"Failed to list sync events: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list sync events.") from None
    finally:
        conn.close()
