"""RAG query (JSON and SSE streaming) and embedding-graph endpoints."""

import asyncio
import json as _json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from ragcli.core.chat import config_with_chat_backend, get_chat_model
from ragcli.core.embedding import generate_embedding
from ragcli.core.rag_engine import ask_query
from ragcli.database.vector_ops import get_embedding_graph, get_query_graph
from ragcli.utils.logger import get_logger

from .deps import get_config, get_db_client
from .models import (
    ChunkResult,
    EmbeddingGraphResponse,
    GraphEdge,
    GraphMetadata,
    GraphNode,
    GraphQueryRequest,
    QueryRequest,
    QueryResponse,
)

router = APIRouter()
logger = get_logger(__name__)


async def _stream_query(request: QueryRequest, req: Request, cfg: dict):
    """SSE generator for streaming query responses."""
    from ragcli.core.rag_engine import search_chunks as _sc, build_prompt as _bp
    from ragcli.core.embedding import generate_response as _gr

    cfg = config_with_chat_backend(cfg, request.chat_backend)

    # Run the synchronous DB search in a thread so the event loop isn't blocked.
    # The connection is acquired and released entirely within the thread.
    def _do_search():
        client = get_db_client(req)
        conn = client.get_connection()
        try:
            return _sc(
                request.query,
                request.document_ids,
                request.top_k or 5,
                request.min_similarity or 0.5,
                cfg,
                conn,
                include_embeddings=request.include_embeddings,
            )
        finally:
            conn.close()  # Release immediately after search — no connection held during streaming

    try:
        chunks, _query_embedding = await asyncio.to_thread(_do_search)

        chunk_data = [
            {
                "chunk_id": c.get("chunk_id", ""),
                "document_id": c.get("document_id", ""),
                "text": c.get("text", "")[:200],
                "similarity_score": c.get("similarity_score", 0),
                "chunk_number": c.get("chunk_number", 0),
            }
            for c in chunks
        ]
        yield f"event: chunks\ndata: {_json.dumps(chunk_data)}\n\n"

        model = get_chat_model(cfg)
        messages = _bp(request.query, chunks, cfg)
        for token in _gr(messages, model, cfg, stream=True):
            yield f"event: token\ndata: {_json.dumps({'token': token})}\n\n"

        yield f"event: done\ndata: {_json.dumps({'status': 'complete'})}\n\n"
    except Exception as e:  # noqa: BLE001 - SSE boundary: signal failure as an error event
        logger.error(f"SSE stream error: {e}", exc_info=True)
        yield f"event: error\ndata: {_json.dumps({'error': 'Query processing failed. Check server logs.'})}\n\n"


@router.post("/api/query", response_model=QueryResponse)
async def query_endpoint(request: QueryRequest, req: Request, cfg: dict = Depends(get_config)):
    """
    Perform RAG query.

    Retrieves relevant document chunks and generates response using LLM.
    If request.stream is True, returns a Server-Sent Events stream instead of JSON.
    """
    if request.stream:
        return StreamingResponse(
            _stream_query(request, req, cfg),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        result = ask_query(
            query=request.query,
            document_ids=request.document_ids,
            top_k=request.top_k,
            min_similarity=request.min_similarity,
            config=cfg,
            stream=False,
            include_embeddings=request.include_embeddings,
            session_id=request.session_id,
            chat_backend=request.chat_backend,
        )

        chunks = [
            ChunkResult(
                chunk_id=chunk['chunk_id'],
                document_id=chunk['document_id'],
                text=chunk['text'],
                similarity_score=chunk['similarity_score'],
                chunk_number=chunk['chunk_number'],
                embedding=chunk.get('embedding') if request.include_embeddings else None
            )
            for chunk in result['results']
        ]

        return QueryResponse(
            response=result['response'],
            chunks=chunks,
            query_embedding=result.get('query_embedding'),
            metrics=result['metrics'],
            session_id=result.get('session_id'),
            trace_id=result.get('trace_id'),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Query failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Query failed. Check server logs for details.") from None


@router.get("/api/embeddings/graph", response_model=EmbeddingGraphResponse)
async def get_graph(
    req: Request,
    min_similarity: float = Query(0.5, ge=0.0, le=1.0),
    top_k: int = Query(10, ge=1, le=50),
    document_ids: Optional[str] = Query(None, description="Comma-separated document IDs"),
    limit: int = Query(500, ge=1, le=5000),
    cfg: dict = Depends(get_config),
):
    """Get embedding similarity graph for visualization."""
    conn = get_db_client(req).get_connection()
    try:
        doc_id_list = document_ids.split(",") if document_ids else None

        result = get_embedding_graph(
            conn=conn,
            min_similarity=min_similarity,
            top_k=top_k,
            document_ids=doc_id_list,
            limit=limit
        )

        nodes = [GraphNode(**n) for n in result["nodes"]]
        edges = [GraphEdge(**e) for e in result["edges"]]

        return EmbeddingGraphResponse(
            nodes=nodes,
            edges=edges,
            metadata=GraphMetadata(
                total_chunks=result["total_chunks"],
                returned_chunks=len(nodes),
                embedding_model=cfg['ollama']['embedding_model'],
                dimension=cfg.get('vector_index', {}).get('dimension', 768),
                min_similarity=min_similarity,
                top_k=top_k
            )
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to build graph: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to build graph. Check server logs for details.") from None
    finally:
        conn.close()


@router.post("/api/embeddings/graph/query", response_model=EmbeddingGraphResponse)
async def get_query_graph_endpoint(
    request: GraphQueryRequest,
    req: Request,
    cfg: dict = Depends(get_config),
):
    """Get embedding graph with a query node included."""
    embedding_model = cfg['ollama']['embedding_model']
    query_embedding = generate_embedding(request.query, embedding_model, cfg)

    conn = get_db_client(req).get_connection()
    try:
        result = get_query_graph(
            conn=conn,
            query_embedding=query_embedding,
            query_text=request.query,
            min_similarity=request.min_similarity,
            top_k=request.top_k,
            document_ids=request.document_ids,
            limit=request.limit
        )

        nodes = [GraphNode(**n) for n in result["nodes"]]
        edges = [GraphEdge(**e) for e in result["edges"]]

        return EmbeddingGraphResponse(
            nodes=nodes,
            edges=edges,
            metadata=GraphMetadata(
                total_chunks=result["total_chunks"],
                returned_chunks=len(nodes),
                embedding_model=embedding_model,
                dimension=cfg.get('vector_index', {}).get('dimension', 768),
                min_similarity=request.min_similarity,
                top_k=request.top_k
            )
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to build query graph: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to build query graph. Check server logs for details.") from None
    finally:
        conn.close()
