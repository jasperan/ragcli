"""Suite-wide guard: tests are hermetic, so nothing may dial Oracle, Ollama or any other IP endpoint.

Without a config.yaml, ``load_config()`` falls back to ``config.yaml.example`` (DSN ``localhost:1521``),
so an unmocked code path would otherwise reach whatever happens to listen on this machine.
"""

import errno
import socket

import pytest
from fastapi.testclient import TestClient

_IP_FAMILIES = (socket.AF_INET, socket.AF_INET6)
_REAL_CONNECT = socket.socket.connect
_REAL_CONNECT_EX = socket.socket.connect_ex


@pytest.fixture(autouse=True, scope="session")
def _refuse_ip_connections():
    def connect(self, address):
        if self.family in _IP_FAMILIES:
            raise ConnectionRefusedError(
                f"live network access is blocked in tests (tried {address!r}); mock oracledb/requests instead"
            )
        return _REAL_CONNECT(self, address)

    def connect_ex(self, address):
        if self.family in _IP_FAMILIES:
            return errno.ECONNREFUSED
        return _REAL_CONNECT_EX(self, address)

    patch = pytest.MonkeyPatch()
    patch.setattr(socket.socket, "connect", connect)
    patch.setattr(socket.socket, "connect_ex", connect_ex)
    yield
    patch.undo()


# Config for API test apps. Deliberately lacks `oracle`/`database` keys, so any
# unmocked database access fails fast (KeyError) instead of dialing the network.
API_TEST_CONFIG = {
    'documents': {
        'chunk_size': 1000, 'chunk_overlap_percentage': 10,
        'supported_formats': ['txt', 'md', 'pdf'], 'max_file_size_mb': 1,
    },
    'ollama': {
        'embedding_model': 'nomic-embed-text', 'chat_model': 'gemma3',
        'endpoint': 'http://localhost:11434', 'timeout': 30,
    },
    'rag': {'top_k': 5, 'min_similarity_score': 0.5},
    'vector_index': {'dimension': 768},
    'api': {
        'host': '0.0.0.0', 'port': 8000,
        'cors_origins': ['http://localhost:5173'],
        'enable_swagger': True,
    },
}


@pytest.fixture
def client():
    """Test client for a fresh app built by ``create_app(API_TEST_CONFIG)``.

    Tests that need specific database behavior set ``client.app.state.db_client``
    (the single location handlers read the database client from) to a mock.
    """
    from ragcli.api.server import create_app
    yield TestClient(create_app(API_TEST_CONFIG))
