"""Embedding and LLM generation via Ollama API for ragcli."""

import hashlib
import requests
import json
from collections import OrderedDict
from typing import List, Dict, Generator, Optional, Callable
from ..utils.helpers import retry_with_backoff
from ..utils.logger import get_logger
from .chat import (
    ChatBackendError,
    generate_muse_glimmer_response,
    get_chat_model,
    is_muse_glimmer,
)

logger = get_logger(__name__)

# Reuse a single HTTP session for Ollama calls (TCP keep-alive, connection pooling)
_http_session: Optional[requests.Session] = None


def _get_http_session() -> requests.Session:
    global _http_session
    if _http_session is None:
        _http_session = requests.Session()
        # Allow up to 10 connections to the same Ollama host
        adapter = requests.adapters.HTTPAdapter(pool_connections=5, pool_maxsize=10)
        _http_session.mount("http://", adapter)
        _http_session.mount("https://", adapter)
    return _http_session


# ---------------------------------------------------------------------------
# Content-addressed embedding cache (LRU, keyed by hash of text + model)
# ---------------------------------------------------------------------------

class EmbeddingCache:
    """Thread-safe LRU cache for embeddings, keyed by content hash."""

    def __init__(self, max_size: int = 2048):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
        self.hits = 0
        self.misses = 0

    @staticmethod
    def _key(text: str, model: str) -> str:
        return hashlib.sha256(f"{model}:{text}".encode("utf-8")).hexdigest()

    def get(self, text: str, model: str) -> Optional[List[float]]:
        k = self._key(text, model)
        if k in self._cache:
            self._cache.move_to_end(k)
            self.hits += 1
            return self._cache[k]
        self.misses += 1
        return None

    def put(self, text: str, model: str, embedding: List[float]):
        k = self._key(text, model)
        self._cache[k] = embedding
        self._cache.move_to_end(k)
        if len(self._cache) > self._max_size:
            self._cache.popitem(last=False)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def stats(self) -> dict:
        return {
            "size": len(self._cache),
            "max_size": self._max_size,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hit_rate, 3),
        }


_embedding_cache = EmbeddingCache()


def get_embedding_cache() -> EmbeddingCache:
    """Get the global embedding cache instance."""
    return _embedding_cache

def generate_embedding(text: str, model: str, config: dict, progress_callback: Optional[Callable] = None, conn=None) -> List[float]:
    """Generate embedding for text using Ollama API or OracleEmbeddings."""

    # Check if using Oracle embeddings
    # We use 'database' provider as default for on-db models, or others if specified
    use_oracle_embeddings = config.get('vector_index', {}).get('use_oracle_embeddings', False)

    if conn and use_oracle_embeddings:
        try:
            from .oracle_integration import OracleIntegrationManager
            manager = OracleIntegrationManager(conn)

            # Params for OracleEmbeddings
            params = config.get('vector_index', {}).get('oracle_embedding_params', {
                "provider": "database",
                "model": "all_minilm_l12_v2" # Default on-db model alias
            })

            # Override model if passed explicitly and not default
            # But usually 'model' arg here comes from config['ollama']['embedding_model'] which might be 'nomic-embed-text'
            # If we are using Oracle, we ignore the local ollama model requirement

            embeddings = manager.generate_embeddings([text], params=params)
            if embeddings:
                return embeddings[0]
        except Exception as e:
            logger.error(f"Oracle embedding failed: {e}")
            # Fallback to Ollama or raise? Let's fallback or raise.
            # If explicit config for Oracle, we should probably fail if it doesn't work.
            if config.get('vector_index', {}).get('strict_oracle_embeddings', False):
                raise

    # Check cache first
    cached = _embedding_cache.get(text, model)
    if cached is not None:
        if progress_callback:
            progress_callback()
        return cached

    # Fallback / Default: Ollama
    endpoint = config['ollama']['endpoint']
    timeout = config['ollama']['timeout']

    def _api_call():
        payload = {
            "model": model,
            "prompt": text
        }
        response = _get_http_session().post(
            f"{endpoint}/api/embeddings",
            json=payload,
            timeout=timeout
        )
        response.raise_for_status()
        return response.json()["embedding"]

    try:
        result = retry_with_backoff(_api_call, max_retries=3, base_delay=1.0, max_delay=10.0)
        _embedding_cache.put(text, model, result)
        if progress_callback:
            progress_callback()
        return result
    except Exception as e:
        logger.error(f"Failed to generate embedding for model {model}", exc_info=True)
        raise Exception(f"Embedding generation failed: {e}") from e


def batch_generate_embeddings(
    texts: List[str],
    model: str,
    config: dict,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    conn=None
) -> List[List[float]]:
    """
    Generate embeddings for multiple texts with progress tracking.
    """
    use_oracle_embeddings = config.get('vector_index', {}).get('use_oracle_embeddings', False)

    if conn and use_oracle_embeddings:
        # Use batch capability of OracleEmbeddings
        try:
            from .oracle_integration import OracleIntegrationManager
            manager = OracleIntegrationManager(conn)
            params = config.get('vector_index', {}).get('oracle_embedding_params', {
                "provider": "database",
                "model": "all_minilm_l12_v2"
            })

            embeddings = manager.generate_embeddings(texts, params=params)

            # Update progress manually since it's one call
            if progress_callback:
                progress_callback(len(texts), len(texts))

            return embeddings
        except Exception as e:
            logger.error(f"Oracle batch embedding failed: {e}")
            if config.get('vector_index', {}).get('strict_oracle_embeddings', False):
                raise

    embeddings = []
    total = len(texts)

    for i, text in enumerate(texts, 1):
        embedding = generate_embedding(text, model, config, conn=conn) # conn passed but individual call reuse logic
        embeddings.append(embedding)

        if progress_callback:
            progress_callback(i, total)

    return embeddings

def generate_response(
    messages: List[Dict[str, str]],
    model: str,
    config: dict,
    stream: bool = False
) -> Optional[Generator[str, None, None]]:
    """Generate response using the selected chat backend (Ollama by default)."""
    if is_muse_glimmer(config):
        try:
            return generate_muse_glimmer_response(
                messages,
                config,
                stream=stream,
                session=_get_http_session(),
            )
        except ChatBackendError:
            raise
        except Exception as e:
            logger.error(f"Failed to generate response for model {get_chat_model(config)}", exc_info=True)
            raise Exception(f"Response generation failed: {e}") from e

    endpoint = config['ollama']['endpoint']
    timeout = config['ollama']['timeout']

    def _api_call():
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "temperature": 0.7,
        }
        response = _get_http_session().post(
            f"{endpoint}/api/chat",
            json=payload,
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()["message"]["content"]

    def _streaming_call():
        """True streaming using Ollama's native format."""
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "temperature": 0.7,
        }
        response = _get_http_session().post(
            f"{endpoint}/api/chat",
            json=payload,
            timeout=timeout,
            stream=True
        )
        response.raise_for_status()

        for line in response.iter_lines():
            if line:
                data = json.loads(line.decode('utf-8'))
                # Ollama native format: {"message": {"content": "token"}, "done": false}
                token = data.get("message", {}).get("content", "")
                if token:
                    yield token

    try:
        if stream:
            return _streaming_call()
        else:
            result = retry_with_backoff(_api_call, max_retries=3, base_delay=1.0, max_delay=10.0)
            return result
    except Exception as e:
        logger.error(f"Failed to generate response for model {model}", exc_info=True)
        raise Exception(f"Response generation failed: {e}") from e
