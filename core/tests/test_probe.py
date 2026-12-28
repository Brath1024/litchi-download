import http.server
import threading
import unittest
from typing import ClassVar

from litchi_download.probe import probe_url


class _Handler(http.server.BaseHTTPRequestHandler):
    hits: ClassVar[list[str]] = []

    def do_GET(self):
        type(self).hits.append(self.path)
        if self.path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /private\n"
            content_type = "text/plain"
        elif self.path == "/public/page":
            body = (
                b"<html><head><title>Public &amp; Open</title>"
                b'<meta property="og:title" content="OG Title"></head></html>'
            )
            content_type = "text/html"
        else:
            body = b"<html><title>Private page</title></html>"
            content_type = "text/html"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


class ProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _Handler.hits = []

    def test_robots_disallow_skips_page_fetch(self):
        result = probe_url(f"{self.base}/private/page")
        self.assertEqual(result["outcome"], "skipped_robots")
        self.assertFalse(result["robots"]["allowed"])
        self.assertEqual(_Handler.hits, ["/robots.txt"])

    def test_allowed_page_extracts_static_metadata(self):
        result = probe_url(f"{self.base}/public/page")
        self.assertEqual(result["outcome"], "metadata_found")
        self.assertEqual(result["httpStatus"], 200)
        self.assertEqual(result["pageTitle"], "Public & Open")
        self.assertEqual(result["staticMetadata"]["og:title"], "OG Title")
        self.assertEqual(_Handler.hits, ["/robots.txt", "/public/page"])


if __name__ == "__main__":
    unittest.main()
