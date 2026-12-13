"""Suite-wide guard: tests are hermetic, so nothing may dial Oracle, Ollama or any other IP endpoint.

Without a config.yaml, ``load_config()`` falls back to ``config.yaml.example`` (DSN ``localhost:1521``),
so an unmocked code path would otherwise reach whatever happens to listen on this machine.
"""

import errno
import socket

import pytest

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
