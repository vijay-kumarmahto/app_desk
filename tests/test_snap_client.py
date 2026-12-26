from contextlib import closing
import socket
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch

from appdesk.infrastructure.providers.snap.client import SnapdClient
from appdesk.infrastructure.providers.snap.probe import SnapdStatus, probe_snapd


EMPTY = b'{"type":"sync","status-code":200,"result":[]}'


def response(body, *, length=None):
    size = len(body) if length is None else length
    return f"HTTP/1.1 200 OK\r\nContent-Length: {size}\r\n\r\n".encode() + body


class SnapClientTest(unittest.TestCase):
    def setUp(self):
        self.path = self.enterContext(TemporaryDirectory()) + "/snapd.socket"

    def request(self, payload, *, delay=0, **options):
        server = self.enterContext(closing(socket.socket(socket.AF_UNIX)))
        server.settimeout(2)
        server.bind(self.path)
        server.listen(1)
        stop = Event()
        requests = []

        def serve():
            with server.accept()[0] as peer:
                peer.settimeout(2)
                data = b""
                while not data.endswith(b"\r\n\r\n"):
                    chunk = peer.recv(4096)
                    if not chunk:
                        return
                    data += chunk
                requests.append(data)
                try:
                    if delay:
                        for byte in payload:
                            if stop.wait(delay):
                                break
                            peer.sendall(bytes([byte]))
                    else:
                        peer.sendall(payload)
                except BrokenPipeError:
                    pass

        worker = Thread(target=serve)
        worker.start()
        try:
            result = probe_snapd(SnapdClient(self.path, **options))
        finally:
            stop.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(requests[0].splitlines()[0], b"GET /v2/snaps HTTP/1.1")
        return result

    def test_empty_success(self):
        result = self.request(response(EMPTY))
        self.assertTrue(result.available)
        self.assertIsNone(result.reason)
        self.assertEqual(result.count, 0)

    def test_missing_socket(self):
        result = probe_snapd(SnapdClient(self.path))
        self.assertEqual(result.status, SnapdStatus.ABSENT)
        self.assertIsNone(result.count)

    def test_total_deadline_includes_slow_headers(self):
        result = self.request(response(EMPTY), delay=0.01, timeout=0.08)
        self.assertEqual(result.status, SnapdStatus.TIMEOUT)
        self.assertIsNone(result.count)

    def test_denied(self):
        result = self.request(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        self.assertEqual(result.status, SnapdStatus.DENIED)

    def test_chunked_response(self):
        body = EMPTY.replace(b"[]", b'[{"name":"example"}]')
        payload = (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                   + b"%x\r\n" % len(body) + body + b"\r\n0\r\n\r\n")
        self.assertEqual(self.request(payload).count, 1)

    def test_limit_without_content_length(self):
        result = self.request(b"HTTP/1.1 200 OK\r\n\r\n" + EMPTY, max_bytes=10)
        self.assertEqual(result.status, SnapdStatus.INVALID_RESPONSE)

    def test_valid_body_with_truncated_framing(self):
        result = self.request(response(EMPTY, length=len(EMPTY) + 1))
        self.assertEqual(result.status, SnapdStatus.INVALID_RESPONSE)

    def test_invalid_responses_are_never_empty_successes(self):
        for body in (b"", b"[]", b"invalid", EMPTY.replace(b"sync", b"error"),
                     EMPTY.replace(b"200", b"500"), EMPTY.replace(b"[]", b"null")):
            with self.subTest(body=body), TemporaryDirectory() as directory:
                self.path = directory + "/snapd.socket"
                result = self.request(response(body))
                self.assertEqual(result.status, SnapdStatus.INVALID_RESPONSE)
                self.assertIsNone(result.count)

    def test_transport_error_does_not_expose_raw_exception(self):
        with patch.object(SnapdClient, "list_snaps", side_effect=ConnectionResetError("private")):
            result = probe_snapd()
        self.assertEqual(result.status, SnapdStatus.TRANSPORT_ERROR)
        self.assertNotIn("private", result.reason)
