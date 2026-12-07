import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sdlc_pipeline import tools


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self._old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self._old)
        self.tmp.cleanup()

    def test_write_read_list(self):
        self.assertIn("wrote 5", tools.write_file("pkg/a.txt", "hello"))
        self.assertEqual(tools.read_file("pkg/a.txt"), "hello")
        self.assertIn("pkg/a.txt", tools.list_files("."))
        self.assertTrue(tools.read_file("missing").startswith("error"))

    def test_run_shell_reports_exit_code(self):
        self.assertTrue(tools.run_shell("echo hi").startswith("exit code: 0\nhi"))
        self.assertTrue(tools.run_shell("exit 3").startswith("exit code: 3"))

    def test_run_tests_is_stable(self):
        Path("tests").mkdir()
        Path("tests/__init__.py").write_text("")
        Path("tests/test_x.py").write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_ok(self):\n        self.assertTrue(True)\n"
            "    def test_bad(self):\n        self.assertEqual(1, 2)\n"
        )
        first = tools.run_tests("tests/test_x.py")
        self.assertEqual(first, tools.run_tests("tests/test_x.py"))
        self.assertIn("tests.test_x.T.test_bad ... FAIL: AssertionError: 1 != 2", first)
        self.assertIn("2 tests: 1 passed, 1 failed, 0 skipped", first)

    def test_http_tools(self):
        seen = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):
                self._ok(b"<p>issue</p>")

            def do_POST(self):
                seen.append(self.rfile.read(int(self.headers["Content-Length"])))
                self._ok(b"ok")

            def _ok(self, body):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}/x"
        try:
            self.assertEqual(tools.fetch_url(url), "<p>issue</p>")
            self.assertEqual(tools.http_post(url, "data"), "status 200: ok")
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(seen, [b"data"])

    def test_call_tool_enforces_allowed_list(self):
        self.assertIn("not available", tools.call_tool("run_shell", {"command": "x"}, ["read_file"]))
        self.assertIn("bad arguments", tools.call_tool("read_file", {"nope": 1}, ["read_file"]))

    def test_specs(self):
        s = tools.spec("run_tests")
        self.assertEqual(s["function"]["name"], "run_tests")
        self.assertEqual(s["function"]["parameters"]["required"], [])


if __name__ == "__main__":
    unittest.main()
