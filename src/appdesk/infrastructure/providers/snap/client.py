"""Bounded, read-only snapd requests over the local Unix socket."""

from http.client import HTTPException, HTTPResponse
import json
from math import isfinite
import socket
from time import monotonic


class SnapdResponseError(Exception):
    """The daemon responded but did not supply a usable inventory."""


class _DeadlineSocket(socket.socket):
    """HTTPResponse reads through socket.makefile, which calls recv_into."""

    def __init__(self, timeout):
        super().__init__(socket.AF_UNIX, socket.SOCK_STREAM)
        self.deadline = monotonic() + timeout
        self.settimeout(timeout)

    def remaining(self):
        seconds = self.deadline - monotonic()
        if seconds <= 0:
            raise TimeoutError("snapd deadline exceeded")
        return seconds

    def recv_into(self, *args, **kwargs):
        self.settimeout(self.remaining())
        return super().recv_into(*args, **kwargs)


class SnapdClient:
    def __init__(self, path="/run/snapd.socket", *, timeout=3.0, max_bytes=8 * 1024 * 1024):
        if not isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a positive finite timeout")
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("Expected a positive byte limit")
        self.path = path
        self.timeout = timeout
        self.max_bytes = max_bytes

    def list_snaps(self) -> list[dict]:
        with _DeadlineSocket(self.timeout) as connection:
            connection.connect(str(self.path))
            connection.settimeout(connection.remaining())
            connection.sendall(b"GET /v2/snaps HTTP/1.1\r\nHost: localhost\r\n"
                               b"Accept: application/json\r\nConnection: close\r\n\r\n")
            try:
                with HTTPResponse(connection) as response:
                    response.begin()
                    if response.status in (401, 403):
                        raise PermissionError("snapd access denied")
                    if response.status != 200:
                        raise SnapdResponseError(f"snapd returned HTTP {response.status}")
                    size = response.length
                    if size is not None and size > self.max_bytes:
                        raise SnapdResponseError("snapd response exceeds the byte limit")
                    body = response.read(self.max_bytes + 1)
                    if len(body) > self.max_bytes:
                        raise SnapdResponseError("snapd response exceeds the byte limit")
                    if size is not None and len(body) != size:
                        raise SnapdResponseError("Truncated snapd response")
                data = json.loads(body.decode("utf-8"))
            except (HTTPException, ValueError, RecursionError) as exc:
                raise SnapdResponseError("Invalid snapd response") from exc
            connection.remaining()

        if (not isinstance(data, dict) or data.get("type") != "sync"
                or data.get("status-code") != 200 or not isinstance(data.get("result"), list)
                or not all(isinstance(row, dict) for row in data["result"])):
            raise SnapdResponseError("Expected a synchronous snapd inventory result")
        return data["result"]
