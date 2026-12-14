"""Synthetic notes API used only as an eval fixture."""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"ok" if self.path == "/health" else b"notes service"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("database host:", os.environ.get("DATABASE_HOST", "unset"))
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
