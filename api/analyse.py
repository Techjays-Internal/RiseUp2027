"""Vercel Python function: runs the Gap Finder engine on documents sent by the web app.

POST JSON: {"docs": [{"name", "text"}], "categories": {...}, "reality": {...}}
Returns the same result dict that `python3 -m gapfinder` builds.

Uses only the standard library and the gapfinder package in this repository.
Engine: "auto" uses Claude when ANTHROPIC_API_KEY is set on Vercel, otherwise the offline rules.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from gapfinder import pipeline  # noqa: E402

MAX_BODY = 2_000_000  # 2 MB of documents is far more than any deal needs


class handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            # Only the web app may call this: it sends the shared secret set in Vercel as ANALYSE_SECRET.
            expected = os.environ.get("ANALYSE_SECRET", "")
            if not expected or self.headers.get("x-analyse-secret", "") != expected:
                return self._send(401, {"error": "Not allowed"})
            length = int(self.headers.get("content-length", "0"))
            if length <= 0 or length > MAX_BODY:
                return self._send(400, {"error": "Request body missing or too large"})
            data = json.loads(self.rfile.read(length).decode("utf-8"))

            docs = data.get("docs") or []
            categories = data.get("categories")
            reality = data.get("reality")
            if not docs or not categories or not reality:
                return self._send(400, {"error": "docs, categories and reality are required"})
            for d in docs:
                if not isinstance(d.get("name"), str) or not isinstance(d.get("text"), str):
                    return self._send(400, {"error": "each document needs a name and text"})

            result = pipeline.run(docs, categories, reality, engine="auto")
            return self._send(200, result)
        except json.JSONDecodeError:
            return self._send(400, {"error": "Body is not valid JSON"})
        except Exception as exc:  # return the message, never a stack trace
            return self._send(500, {"error": f"Analysis failed: {type(exc).__name__}: {str(exc)[:300]}"})
