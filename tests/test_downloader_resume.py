"""Tests for the resumable downloads added to core/downloader.py, against a
real local HTTP server (Range requests, cut connections), and for the
"drive too full" suggestions of core/iso_manager.py."""

import hashlib
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import downloader as dl  # noqa: E402
from core.iso_manager import IsoUsage, suggest_space_to_free  # noqa: E402

DATA = os.urandom(600_000)


class Server:
    """Serves DATA; options: honour Range or not, cut after N bytes, status."""

    def __init__(self):
        self.ranges = True
        self.cut_after = None      # bytes sent before dropping the connection (once)
        self.status = 200
        self.requests = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def do_GET(self):
                rng = self.headers.get("Range")
                server.requests.append(rng)
                if server.status != 200:
                    self.send_response(server.status)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                start = 0
                if rng and server.ranges:
                    start = int(rng.split("=")[1].split("-")[0])
                    if start >= len(DATA):
                        self.send_response(416)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(DATA) - 1}/{len(DATA)}")
                else:
                    self.send_response(200)
                body = DATA[start:]
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if server.cut_after is not None:
                    n, server.cut_after = server.cut_after, None
                    self.wfile.write(body[:n])
                    self.wfile.flush()
                    self.connection.shutdown(2)
                    return
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/file.iso"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    s = Server()
    yield s
    s.close()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TestDownloadResumable:
    def test_full_download_with_checksum(self, server, tmp_path):
        dest = str(tmp_path / "a.iso")
        seen = []
        out = dl.download_resumable(server.url, dest, on_progress=lambda d, t: seen.append((d, t)),
                                    checksum=sha(DATA))
        assert out == dest and open(dest, "rb").read() == DATA
        assert seen[-1] == (len(DATA), len(DATA))
        assert not os.path.exists(dl.partial_path(dest))

    def test_resumes_part_file_with_range(self, server, tmp_path):
        dest = str(tmp_path / "a.iso")
        with open(dl.partial_path(dest), "wb") as f:
            f.write(DATA[:250_000])
        dl.download_resumable(server.url, dest, checksum=sha(DATA))
        assert server.requests == ["bytes=250000-"]
        assert open(dest, "rb").read() == DATA

    def test_server_without_range_restarts(self, server, tmp_path):
        server.ranges = False
        dest = str(tmp_path / "a.iso")
        with open(dl.partial_path(dest), "wb") as f:
            f.write(b"garbage" * 1000)
        dl.download_resumable(server.url, dest, checksum=sha(DATA))
        assert open(dest, "rb").read() == DATA

    def test_cut_connection_keeps_part_then_resumes(self, server, tmp_path):
        server.cut_after = 200_000
        dest = str(tmp_path / "a.iso")
        with pytest.raises(dl.DownloadInterrupted):
            dl.download_resumable(server.url, dest, chunk_size=8192)
        kept = os.path.getsize(dl.partial_path(dest))
        assert 0 < kept <= 200_000
        dl.download_resumable(server.url, dest, checksum=sha(DATA))
        assert server.requests[-1] == f"bytes={kept}-"
        assert open(dest, "rb").read() == DATA

    def test_received_digest_survives_a_cut(self, server, tmp_path):
        server.cut_after = 200_000
        dest, got = str(tmp_path / "a.iso"), dl.ReceivedDigest()
        with pytest.raises(dl.DownloadInterrupted):
            dl.download_resumable(server.url, dest, chunk_size=8192, received=got)
        dl.download_resumable(server.url, dest, received=got)
        assert server.requests[-1].startswith("bytes=") and got.hexdigest() == sha(DATA)

    def test_received_digest_unknown_for_a_foreign_part(self, server, tmp_path):
        dest, got = str(tmp_path / "a.iso"), dl.ReceivedDigest()
        with open(dl.partial_path(dest), "wb") as f:
            f.write(DATA[:250_000])
        dl.download_resumable(server.url, dest, received=got)
        assert got.hexdigest() is None                 # never claims what it didn't see
        server.ranges = False                          # restarted from zero: all seen
        with open(dl.partial_path(dest), "wb") as f:
            f.write(b"garbage")
        got = dl.ReceivedDigest()
        dl.download_resumable(server.url, dest, received=got)
        assert got.hexdigest() == sha(DATA)

    def test_cancel_keeps_part(self, server, tmp_path):
        dest = str(tmp_path / "a.iso")
        ev = threading.Event()

        def progress(done, _total):
            if done > 100_000:
                ev.set()
        with pytest.raises(dl.DownloadCancelled):
            dl.download_resumable(server.url, dest, on_progress=progress, cancel_event=ev,
                                  chunk_size=16384)
        assert os.path.getsize(dl.partial_path(dest)) > 100_000
        assert not os.path.exists(dest)

    def test_bad_checksum_removes_part(self, server, tmp_path):
        dest = str(tmp_path / "a.iso")
        with pytest.raises(dl.DownloadError) as exc:
            dl.download_resumable(server.url, dest, checksum="0" * 64)
        assert not isinstance(exc.value, dl.DownloadInterrupted)
        assert not os.path.exists(dl.partial_path(dest)) and not os.path.exists(dest)

    def test_http_errors(self, server, tmp_path):
        server.status = 404
        with pytest.raises(dl.DownloadError) as exc:
            dl.download_resumable(server.url, str(tmp_path / "a.iso"))
        assert not isinstance(exc.value, dl.DownloadInterrupted)
        server.status = 503   # temporary: worth retrying
        with pytest.raises(dl.DownloadInterrupted):
            dl.download_resumable(server.url, str(tmp_path / "a.iso"))

    def test_unreachable_is_interrupted(self, tmp_path):
        with pytest.raises(dl.DownloadInterrupted):
            dl.download_resumable("http://127.0.0.1:9/x.iso", str(tmp_path / "a.iso"))

    def test_not_enough_space(self, server, tmp_path):
        usage = type("U", (), {"free": 1000, "total": 10_000, "used": 9000})()
        with patch.object(dl.shutil, "disk_usage", return_value=usage):
            with pytest.raises(dl.NotEnoughSpace) as exc:
                dl.download_resumable(server.url, str(tmp_path / "a.iso"))
        assert exc.value.needed == len(DATA) and exc.value.free == 1000

    def test_rate_limiter_is_used(self, server, tmp_path):
        calls = []

        class Spy(dl.RateLimiter):
            def consume(self, n, cancelled=None):
                calls.append(n)
        dl.download_resumable(server.url, str(tmp_path / "a.iso"), rate_limiter=Spy(0),
                              chunk_size=65536)
        assert sum(calls) == len(DATA)


class TestRateLimiter:
    def test_unlimited_never_waits(self):
        slept = []
        rl = dl.RateLimiter(0, clock=lambda: 0.0, sleep=slept.append)
        rl.consume(10 ** 9)
        assert slept == []

    def test_waits_for_tokens(self):
        now = [0.0]
        slept = []

        def sleep(s):
            slept.append(s)
            now[0] += s
        rl = dl.RateLimiter(1000, clock=lambda: now[0], sleep=sleep)
        rl.consume(1000)          # the initial burst
        rl.consume(1000)
        assert 0.9 <= sum(slept) <= 1.1

    def test_rate_change_and_cancel(self):
        now = [0.0]
        rl = dl.RateLimiter(10, clock=lambda: now[0], sleep=lambda s: None)
        rl.consume(10)
        rl.consume(10, cancelled=lambda: True)   # returns instead of blocking
        rl.set_rate(0)
        rl.consume(10 ** 6)
        assert rl.rate == 0


class TestSpaceSuggestions:
    ISOS = [
        IsoUsage("/k/win11.iso", 7_400, added_at=300),
        IsoUsage("/k/manjaro-25.iso", 3_900, outdated=True, added_at=200),
        IsoUsage("/k/kali.iso", 4_100, added_at=100),
        IsoUsage("/k/debian.iso", 800, added_at=400),
    ]

    def test_outdated_then_largest_then_oldest(self):
        got = suggest_space_to_free(self.ISOS, needed=2_100)
        assert [(c.path, c.reason) for c in got] == [
            ("/k/manjaro-25.iso", "outdated"), ("/k/win11.iso", "largest"), ("/k/kali.iso", "oldest")]

    def test_exclude_and_limit(self):
        got = suggest_space_to_free(self.ISOS, needed=100, exclude=["/k/win11.iso"], limit=2)
        assert [c.path for c in got] == ["/k/manjaro-25.iso", "/k/kali.iso"]

    def test_fills_up_to_needed(self):
        got = suggest_space_to_free(self.ISOS, needed=16_000, limit=4)
        assert len(got) == 4 and sum(c.size_bytes for c in got) == 16_200

    def test_empty(self):
        assert suggest_space_to_free([], needed=10) == []
