"""Document upload, listing, deletion and chunk endpoints."""

import os
import tempfile
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile

from ragcli.core.rag_engine import upload_document
from ragcli.database.documents import DocumentNotFound, DocumentRepository
from ragcli.utils.logger import get_logger
from ragcli.utils.validators import sanitize_filename

from .deps import get_config, get_db_client
from .models import (
    ChunkDetailResponse,
    ChunkListResponse,
    DocumentInfo,
    DocumentListResponse,
    DocumentUploadResponse,
)

router = APIRouter()
logger = get_logger(__name__)


@router.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_document_endpoint(file: UploadFile = File(...), cfg: dict = Depends(get_config)):
    """
    Upload and process a document.

    Supported formats: TXT, MD, PDF
    """
    try:
        # Sanitize the uploaded filename
        safe_filename = sanitize_filename(file.filename or "upload")

        # Read file in chunks to enforce size limit before consuming all memory
        max_size = cfg.get('documents', {}).get('max_file_size_mb', 100) * 1024 * 1024
        temp_dir = tempfile.TemporaryDirectory()
        tmp_path = os.path.join(temp_dir.name, safe_filename)
        try:
            with open(tmp_path, "wb") as tmp_file:
                bytes_written = 0
                while True:
                    chunk = await file.read(1024 * 1024)  # 1MB at a time
                    if not chunk:
                        break
                    bytes_written += len(chunk)
                    if bytes_written > max_size:
                        raise HTTPException(
                            status_code=413,
                            detail=f"File too large (max {cfg.get('documents', {}).get('max_file_size_mb', 100)}MB)"
                        )
                    tmp_file.write(chunk)

            result = upload_document(tmp_path, cfg)

            return DocumentUploadResponse(
                document_id=result['document_id'],
                filename=result['filename'],
                file_format=result['file_format'],
                file_size_bytes=result['file_size_bytes'],
                chunk_count=result['chunk_count'],
                total_tokens=result['total_tokens'],
                upload_time_ms=result['upload_time_ms']
            )
        finally:
            temp_dir.cleanup()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Upload failed. Check server logs for details.") from None


@router.get("/api/documents", response_model=DocumentListResponse)
async def list_documents(
    req: Request,
    limit: Optional[int] = Query(100, ge=1, le=1000),
    offset: Optional[int] = Query(0, ge=0)
):
    """List all documents with metadata."""
    try:
        page = DocumentRepository(get_db_client(req)).list_documents(
            limit=limit or 100,
            offset=offset or 0,
        )
        documents = [
            DocumentInfo(
                document_id=document.document_id,
                filename=document.filename,
                file_format=document.file_format,
                file_size_bytes=document.file_size_bytes,
                chunk_count=document.chunk_count,
                total_tokens=document.total_tokens,
                upload_timestamp=document.upload_timestamp,
                last_modified=document.last_modified,
            )
            for document in page.documents
        ]

        return DocumentListResponse(
            documents=documents,
            total_count=page.total_count,
        )

    except Exception as e:
        logger.error(f"Failed to list documents: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list documents. Check server logs for details.") from None


@router.delete("/api/documents/{doc_id}")
async def delete_document(doc_id: str, req: Request):
    """Delete a document and all its chunks."""
    try:
        deleted = DocumentRepository(get_db_client(req)).delete_document(doc_id)
        return {
            "message": f"Document '{deleted.filename}' deleted successfully",
            "document_id": deleted.document_id,
            "chunks_deleted": deleted.chunks_deleted,
        }

    except DocumentNotFound:
        raise HTTPException(status_code=404, detail="Document not found") from None
    except Exception as e:
        logger.error(f"Failed to delete document: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete document. Check server logs for details.") from None


@router.get("/api/documents/{doc_id}/chunks", response_model=ChunkListResponse)
async def get_document_chunks(
    doc_id: str,
    req: Request,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """List chunks for a document with pagination."""
    try:
        page = DocumentRepository(get_db_client(req)).list_chunks(
            doc_id=doc_id,
            limit=limit,
            offset=offset,
        )
        chunks = [
            ChunkDetailResponse(
                chunk_id=chunk.chunk_id,
                chunk_number=chunk.chunk_number,
                text=chunk.text,
                token_count=chunk.token_count,
                character_count=chunk.character_count,
            )
            for chunk in page.chunks
        ]
        return ChunkListResponse(chunks=chunks, total_count=page.total_count)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get document chunks: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get document chunks.") from None
